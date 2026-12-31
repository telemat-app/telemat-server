"""Feature requests and bug reports from Telemat's "Send feedback", kept on the server and told to its admins.

- POST /_synapse/client/telemat/feedback {"kind": "bug" | "idea", "text", "app", "version"}: kept as a line of
  store_path (JSON lines), and posted by the sender user into the reports room, which is made on first use.
- POST /_synapse/client/telemat/feedback/app?app=<name> {"kind", "text", "page"}: the same from another web app of the
  organisation (e.g. a wiki), reached at the app's own address so the browser sends the app's login cookie with it;
  the reporter is whoever that cookie belongs to, as the app itself says (see `apps`).

homeserver.yaml:
  modules:
    - module: feedback.Feedback
      config:
        sender: "@telemat:sevahul.com"      # a local user, e.g. made with MAS's admin API; it needs no password
        admins: ["@seva:sevahul.com"]       # local users, joined to the room
        store_path: /data/telemat-feedback.jsonl
        # Optional:
        room_name: Telemat reports
        everyone: false                     # true: every local user is in the room, also the ones added later
        apps:                               # other web apps whose users can report, by name
          wiki:
            kind: bookstack                 # bookstack or plane: how to ask the app who's logged in
            url: http://front               # where the module reaches the app
            host: wiki.example.com          # the app's public address, sent as Host
"""
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from html import unescape

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.http.servlet import parse_json_object_from_request
from synapse.module_api import ModuleApi

from own_threads import run_apart


logger = logging.getLogger(__name__)

KINDS = {"bug": "🐞 Bug", "idea": "💡 Idea"}
MAX_TEXT = 5000
# Per user: at most this many reports an hour.
HOURLY_LIMIT = 10
TIMEOUT_SECONDS = 10


class Feedback:
    def __init__(self, config: dict, api: ModuleApi):
        reports = Reports(api, config)
        api.register_web_resource("/_synapse/client/telemat/feedback", FeedbackResource(api, reports))
        api.register_web_resource(
            "/_synapse/client/telemat/feedback/app", AppFeedbackResource(api, reports, config.get("apps") or {})
        )

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("sender", "admins", "store_path"):
            if not config.get(key):
                raise Exception(f"feedback: {key} is missing")
        for name, app in (config.get("apps") or {}).items():
            if app.get("kind") not in VERIFIERS or not app.get("url") or not app.get("host"):
                raise Exception(f"feedback: app {name} needs kind (bookstack or plane), url and host")
        return config


class Reports:
    """Keeps the reports and posts them to the room."""

    def __init__(self, api: ModuleApi, config: dict):
        self._api = api
        self._sender = config["sender"]
        self._admins = list(config["admins"])
        self._store_path = config["store_path"]
        self._room_name = config.get("room_name", "Telemat reports")
        self._everyone = bool(config.get("everyone", False))
        # The room's ID, kept next to the reports so it outlives restarts.
        self._room_path = self._store_path + ".room"
        self._recent: dict[str, deque] = defaultdict(deque)

    def ratelimit(self, who: str) -> None:
        now = time.time()
        recent = self._recent[who]
        while recent and recent[0] < now - 3600:
            recent.popleft()
        if len(recent) >= HOURLY_LIMIT:
            raise SynapseError(429, "Too many reports for now, try again later", "M_LIMIT_EXCEEDED")
        recent.append(now)

    async def add(self, report: dict) -> None:
        with open(self._store_path, "a") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")
        # Kept either way: the room is only where people hear of it.
        try:
            await self._post(report)
        except Exception:
            logger.exception("Couldn't post feedback from %s to the reports room", report["user"])

    async def _room(self) -> str:
        if os.path.exists(self._room_path):
            with open(self._room_path) as f:
                room_id = f.read().strip()
            if room_id:
                return room_id
        room_id, _ = await self._api.create_room(
            self._sender,
            {
                "preset": "private_chat",
                "name": self._room_name,
                "topic": "Bug reports and ideas, sent with Feedback / Report a bug or suggest a feature",
                # Room version 12 makes the creator all-powerful and doesn't allow it in the list.
                "power_level_content_override": {
                    "users": {a: 100 for a in self._admins}
                    | ({} if await self._creator_is_implicit() else {self._sender: 100})
                },
            },
            ratelimit=False,
            creator_join_profile={"displayname": self._room_name},
        )
        with open(self._room_path, "w") as f:
            f.write(room_id)
        return room_id

    async def _creator_is_implicit(self) -> bool:
        version = self._api._hs.config.server.default_room_version
        return bool(getattr(version, "msc4289_creator_power_enabled", False))

    async def _members(self) -> list[str]:
        if not self._everyone:
            return self._admins
        users, _ = await self._api._store.get_users_paginate(0, 1000, deactivated=False)
        return sorted({u.name for u in users if u.name != self._sender} | set(self._admins))

    async def _join_members(self, room_id: str) -> None:
        """The admins, or with `everyone` all local users, joined to the room: also the ones added since."""
        joined = await self._joined(room_id)
        for user_id in await self._members():
            if user_id not in joined:
                await self._api.update_room_membership(self._sender, user_id, room_id, "invite")
                await self._api.update_room_membership(user_id, user_id, room_id, "join")

    async def _joined(self, room_id: str) -> set[str]:
        state = await self._api.get_room_state(room_id, [("m.room.member", None)])
        return {key[1] for key, event in state.items() if event.content.get("membership") == "join"}

    async def _post(self, report: dict) -> None:
        room_id = await self._room()
        await self._join_members(room_id)
        app = " ".join(part for part in (report["app"], report["version"]) if part)
        title = f"{KINDS[report['kind']]} from {report['user']}" + (f" ({app})" if app else "")
        body, html = f"{title}\n\n{report['text']}", f"<b>{_escape(title)}</b><br><br>{_escape(report['text']).replace(chr(10), '<br>')}"
        if report.get("page"):
            body += f"\n\n{report['page']}"
            html += f'<br><br><a href="{_escape(report["page"])}">{_escape(report["page"])}</a>'
        await self._api.create_and_send_event_into_room(
            {
                "type": "m.room.message",
                "room_id": room_id,
                "sender": self._sender,
                "content": {"msgtype": "m.text", "body": body, "format": "org.matrix.custom.html", "formatted_body": html},
            }
        )


def _read(body: dict) -> tuple[str, str]:
    kind = body.get("kind")
    text = body.get("text")
    if kind not in KINDS or not isinstance(text, str) or not text.strip():
        raise SynapseError(400, "kind (bug or idea) and text are needed", "M_INVALID_PARAM")
    if len(text) > MAX_TEXT:
        raise SynapseError(400, f"The text can be at most {MAX_TEXT} characters", "M_TOO_LARGE")
    return kind, text.strip()


class FeedbackResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, reports: Reports):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._reports = reports

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        body = parse_json_object_from_request(request)
        kind, text = _read(body)
        self._reports.ratelimit(user_id)
        await self._reports.add(
            {
                "ts": int(time.time() * 1000),
                "user": user_id,
                "user_id": user_id,
                "kind": kind,
                "text": text,
                "app": str(body.get("app", ""))[:40],
                "version": str(body.get("version", ""))[:80],
                "user_agent": (request.getHeader("User-Agent") or "")[:300],
            }
        )
        return 200, {}


class AppFeedbackResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, reports: Reports, apps: dict):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._reports = reports
        self._apps = apps

    async def _async_render_POST(self, request):
        name = (request.args.get(b"app") or [b""])[0].decode()
        app = self._apps.get(name)
        if app is None:
            raise SynapseError(404, "Unknown app", "M_NOT_FOUND")
        cookie = request.getHeader("Cookie") or ""
        who = await run_apart(self._api, "feedback", VERIFIERS[app["kind"]], app, cookie) if cookie else None
        if not who:
            raise SynapseError(401, f"Log in to {app['host']} first", "M_UNAUTHORIZED")
        body = parse_json_object_from_request(request)
        kind, text = _read(body)
        self._reports.ratelimit(who)
        page = body.get("page")
        await self._reports.add(
            {
                "ts": int(time.time() * 1000),
                "user": who,
                "kind": kind,
                "text": text,
                "app": name,
                "version": "",
                "page": page[:500] if isinstance(page, str) and page.startswith("https://" + app["host"]) else "",
                "user_agent": (request.getHeader("User-Agent") or "")[:300],
            }
        )
        return 200, {}


def _get(app: dict, path: str, cookie: str) -> tuple[int, str]:
    req = urllib.request.Request(
        app["url"].rstrip("/") + path,
        headers={"Host": app["host"], "Cookie": cookie, "X-Forwarded-Proto": "https", "Accept": "*/*"},
    )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.status, resp.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except OSError as e:
        logger.warning("feedback: %s unreachable: %s", app["host"], e)
        return 0, ""


def _who_bookstack(app: dict, cookie: str) -> str | None:
    """The logged-in user's name and email, from their BookStack profile page."""
    status, html = _get(app, "/my-account/profile", cookie)
    if status != 200:
        return None
    email = re.search(r'<input[^>]*name="email"[^>]*value="([^"]*)"|<input[^>]*value="([^"]*)"[^>]*name="email"', html)
    name = re.search(r'<input[^>]*name="name"[^>]*value="([^"]*)"|<input[^>]*value="([^"]*)"[^>]*name="name"', html)
    if not email:
        return None
    email_value = unescape(email.group(1) or email.group(2))
    name_value = unescape((name.group(1) or name.group(2)) if name else "")
    return f"{name_value} <{email_value}>" if name_value else email_value


def _who_plane(app: dict, cookie: str) -> str | None:
    """The logged-in user's name and email, from Plane's API."""
    status, body = _get(app, "/api/users/me/", cookie)
    if status != 200:
        return None
    me = json.loads(body)
    name = me.get("display_name") or " ".join(p for p in (me.get("first_name"), me.get("last_name")) if p)
    return f"{name} <{me['email']}>" if name else me.get("email")


VERIFIERS = {"bookstack": _who_bookstack, "plane": _who_plane}


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
