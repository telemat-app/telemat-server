"""The first step of signing up: the invite code, checked before the account with Google etc. is asked for.

Served at auth.telemat.app/register, in place of MAS's own page (see ../../web/cloudflared-config.yml). A valid code is
kept in a cookie, which MAS's token step fills in by itself (../image/pages). MAS still checks the code: this only
spares people going through Google to learn that they need one.

An invite link is this page with ?code=...: the code is filled in. The sign-up is then started from the web app (APP_URL),
so that people end up in it, signed in; it comes back here with the code in the cookie, and goes straight on.

Instead of Google etc. one can choose a username and a password, on MAS's own page for that: it has this page's address,
so it's passed on from here (?by=password), once there's a valid code.
"""
import base64
import html
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# MAS itself, for its page to choose a username and a password.
MAS = os.environ.get("MAS", "mas:8080")
MAS_ADMIN = os.environ.get("MAS_ADMIN", "http://mas:8082")
CLIENT_ID = os.environ["ADMIN_CLIENT_ID"]
CLIENT_SECRET = open(os.environ.get("ADMIN_SECRET_FILE", "/run/admin-client-secret")).read().strip()
# Where a sign-up that no app started is started from.
APP_URL = os.environ.get("APP_URL", "https://telemat.app/#/register?invited=1")
APP_LOGIN_URL = os.environ.get("APP_LOGIN_URL", "https://telemat.app/#/login")
# "<MAS provider id>=<name>", comma-separated.
PROVIDERS = [p.split("=", 1) for p in os.environ["PROVIDERS"].split(",")]

COOKIE_SECONDS = 3600
PASSWORD = "password"
# What's between two servers only, or made anew.
HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "content-length", "accept-encoding"}
ULID = re.compile(r"[0-9A-Z]{26}")
CODE = re.compile(r"[A-Za-z0-9._~-]{1,128}")
# Browsers inside other apps, where Google refuses to sign people in.
IN_APP = re.compile(r"FBAN|FBAV|FB_IAB|Instagram|; wv\)")

# Wrong codes per address, within the window.
MAX_WRONG, WRONG_WINDOW = 10, 600
wrong: dict[str, list[float]] = {}
wrong_lock = threading.Lock()

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="color-scheme" content="light dark" />
<title>%(title)s</title>
<style>
:root { --bg: #fff; --text: #14181f; --muted: #5c6370; --line: #8d96a3; --accent: #14181f; --accent-text: #fff; --error: #c5221f; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #0f1216; --text: #eef1f4; --muted: #9aa3ad; --line: #6b7480; --accent: #eef1f4; --accent-text: #0f1216; --error: #ff8a80; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.5 Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 392px; margin: 0 auto; padding: 64px 16px 32px; }
header { text-align: center; margin-bottom: 28px; }
img { width: 56px; height: 56px; }
h1 { font-size: 26px; margin: 12px 0 6px; }
p { margin: 0; color: var(--muted); }
label { display: block; font-weight: 500; margin-bottom: 4px; }
input { width: 100%%; font: inherit; padding: 12px 14px; border: 1px solid var(--line); border-radius: 10px; background: var(--bg); color: var(--text); }
.error { color: var(--error); margin-top: 6px; }
button { width: 100%%; margin-top: 16px; padding: 13px 16px; font: inherit; font-weight: 600; border: 0; border-radius: 999px; background: var(--accent); color: var(--accent-text); cursor: pointer; }
button.other { margin-top: 12px; background: none; color: var(--text); border: 1px solid var(--line); }
footer { text-align: center; margin-top: 24px; }
a { color: var(--text); }
</style>
</head>
<body>
<main>
<header>
<img src="https://telemat.app/telemat/logo.svg" alt="" />
<h1>%(title)s</h1>
<p>%(intro)s</p>
</header>
<form method="POST">
<label for="code">Invite code</label>
<input id="code" name="code" value="%(code)s" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" required%(attributes)s />
%(error)s
%(buttons)s
</form>
<footer><p>Already have an account? <a href="%(login)s">Sign in</a></p></footer>
</main>
</body>
</html>
"""


def request_json(req: urllib.request.Request) -> dict:
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.load(res)


def is_valid(code: str) -> bool:
    basic = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
    access_token = request_json(urllib.request.Request(
        f"{MAS_ADMIN}/oauth2/token",
        data=b"grant_type=client_credentials&scope=urn:mas:admin",
        headers={"Authorization": f"Basic {basic}"},
    ))["access_token"]
    after = None
    while True:
        query = {"filter[valid]": "true", "page[first]": "100", **({"page[after]": after} if after else {})}
        tokens = request_json(urllib.request.Request(
            f"{MAS_ADMIN}/api/admin/v1/user-registration-tokens?{urllib.parse.urlencode(query)}",
            headers={"Authorization": f"Bearer {access_token}"},
        ))["data"]
        if any(t["attributes"]["token"] == code for t in tokens):
            return True
        if len(tokens) < 100:
            return False
        after = tokens[-1]["id"]


def too_many_wrong(address: str) -> bool:
    now = time.monotonic()
    with wrong_lock:
        for key in [k for k, times in wrong.items() if times[-1] < now - WRONG_WINDOW]:
            del wrong[key]
        return sum(t > now - WRONG_WINDOW for t in wrong.get(address, [])) >= MAX_WRONG


def note_wrong(address: str) -> None:
    with wrong_lock:
        wrong.setdefault(address, []).append(time.monotonic())


class Handler(BaseHTTPRequestHandler):
    def params(self) -> tuple[str | None, str]:
        """The sign-up to go back to (MAS's upstream link), and what MAS should do after it, as a query string."""
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        link = query.get("link", "")
        after = {}
        if re.fullmatch(r"[a-z_]{1,40}", query.get("kind", "")):
            after["kind"] = query["kind"]
            if ULID.fullmatch(query.get("id", "")):
                after["id"] = query["id"]
        return (link if ULID.fullmatch(link) else None), ("?" + urllib.parse.urlencode(after) if after else "")

    def query(self, key: str) -> str:
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query)).get(key, "").strip()

    def cookie(self, name: str) -> str:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(name)
        except CookieError:
            return ""
        return cookie.value if cookie else ""

    def check(self, code: str, typed: bool = True) -> tuple[int, str] | None:
        """What's wrong with a code, as a status and in words: None for a valid one."""
        address = self.headers.get("Cf-Connecting-Ip") or self.client_address[0]
        if too_many_wrong(address):
            return 429, "Too many wrong codes. Try again in 10 minutes."
        try:
            valid = bool(CODE.fullmatch(code)) and is_valid(code)
        except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
            self.log_error("Couldn't check a code: %r", e)
            return 503, "Couldn't check the code right now. Try again in a minute."
        if valid:
            return None
        if typed:
            note_wrong(address)
        return 422, "This invite code isn't valid: it's mistyped, expired or already used."

    def redirect(self, location: str, code: str | None = None, way: str = "") -> None:
        self.send_response(303)
        if code:
            # Not HttpOnly: MAS's token page reads it.
            self.send_header("Set-Cookie", f"telemat_invite={code}; Path=/; Max-Age={COOKIE_SECONDS}; Secure; SameSite=Lax")
            # How they chose to sign up, for when they're back from the app.
            self.send_header("Set-Cookie", f"telemat_invite_way={way}; Path=/register; Max-Age={COOKIE_SECONDS if way else 0}; Secure; HttpOnly; SameSite=Lax")
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_request(self, code="-", size="-") -> None:
        # Without the query: an invite link has its code there.
        self.log_message('"%s %s" %s', self.command, urllib.parse.urlsplit(self.path).path, code)

    def page(self, status: int = 200, code: str = "", error: str = "", invited: bool = False) -> None:
        link, after = self.params()
        intro = "Telemat is invite-only for now. Enter your invite code first."
        if invited:
            intro = "Your Telegram, WhatsApp, Instagram, Messenger and Signal chats in one app. Your invite code is filled in."
        if IN_APP.search(self.headers.get("User-Agent", "")):
            intro += " To continue with Google, first open this page in your browser, from this app's menu."
        choices = [("", "Continue")] if link else [(id_, f"Continue with {name}") for id_, name in PROVIDERS] + [(PASSWORD, "Choose a username and password")]
        body = (PAGE % {
            "title": "You're invited to Telemat" if invited else "Create an account",
            "intro": html.escape(intro),
            "code": html.escape(code),
            "attributes": ' autofocus aria-invalid="true" aria-describedby="error"' if error else "" if invited else " autofocus",
            "error": f'<p class="error" id="error" role="alert">{html.escape(error)}</p>' if error else "",
            "buttons": "\n".join(
                f'<button name="provider" value="{html.escape(id_)}"{" class=other" if id_ == PASSWORD else ""}>{html.escape(label)}</button>'
                for id_, label in choices
            ),
            "login": html.escape("/login" + after if link or after else APP_LOGIN_URL),
        }).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def pass_on(self, after: str, body: bytes | None = None) -> None:
        """MAS's answer for its own page at this address."""
        connection = http.client.HTTPConnection(MAS, timeout=30)
        try:
            headers = {name: value for name, value in self.headers.items() if name.lower() not in HOP_BY_HOP}
            connection.request(self.command, f"/register{after}", body, headers)
            answer = connection.getresponse()
            content = answer.read()
        except OSError as e:
            self.log_error("MAS doesn't answer: %r", e)
            return self.page(503, error="Signing up doesn't work right now. Try again in a minute.")
        finally:
            connection.close()
        self.send_response(answer.status)
        for name, value in answer.getheaders():
            if name.lower() not in HOP_BY_HOP | {"date", "server"}:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def has_code(self) -> bool:
        code = self.cookie("telemat_invite")
        return bool(code) and self.check(code, typed=False) is None

    def do_GET(self) -> None:
        link, after = self.params()
        if self.query("by") == PASSWORD and after and self.has_code():
            return self.pass_on(after)
        invite = self.query("code")
        if invite:
            wrong_code = self.check(invite)
            return self.page(wrong_code[0], invite, wrong_code[1]) if wrong_code else self.page(code=invite, invited=True)
        # Back from the app with a code entered a moment ago: on to what was chosen.
        code = self.cookie("telemat_invite")
        if after and not link and self.has_code():
            if self.cookie("telemat_invite_way") == PASSWORD:
                return self.redirect(f"/register{after}&by={PASSWORD}", code)
            if len(PROVIDERS) == 1:
                return self.redirect(f"/upstream/authorize/{PROVIDERS[0][0]}{after}", code)
        self.page()

    do_HEAD = do_GET

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 <= length <= 16384:
            self.close_connection = True
            return self.page(413, error="That's too long for an invite code.")
        link, after = self.params()
        body = self.rfile.read(length)
        form = dict(urllib.parse.parse_qsl(body.decode("utf-8", "replace")))
        if self.query("by") == PASSWORD and after and "code" not in form:
            # MAS asks for the code itself, after this.
            return self.pass_on(after, body)
        code = form.get("code", "").strip()
        wrong_code = self.check(code)
        if wrong_code:
            return self.page(wrong_code[0], code, wrong_code[1])

        if link:
            return self.redirect(f"/upstream/link/{link}", code)
        way = PASSWORD if form.get("provider") == PASSWORD else ""
        if not after:
            return self.redirect(APP_URL, code, way)
        if way:
            return self.redirect(f"/register{after}&by={PASSWORD}", code, way)
        ids = [id_ for id_, _ in PROVIDERS]
        provider = form.get("provider") if form.get("provider") in ids else ids[0]
        self.redirect(f"/upstream/authorize/{provider}{after}", code)


if __name__ == "__main__":
    ThreadingHTTPServer(("", 8080), Handler).serve_forever()
