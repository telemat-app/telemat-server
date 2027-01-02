"""The bridges' login API (bridgev2 provisioning), reached through the homeserver's own address.

The Telemat apps connect accounts (Telegram, WhatsApp, Instagram, Messenger, Signal) from their Accounts screen instead
of a chat with each bridge's bot. The bridges aren't reachable from outside, so this module forwards the app's requests
to them, with the user's own token, which the bridges check with the homeserver (provisioning.allow_matrix_auth).

- GET or POST /_synapse/client/telemat/bridge?bridge=<name>&path=/v3/...: the bridge's /_matrix/provision/v3/... for
  the logged-in user, e.g. path=/v3/login/flows, /v3/login/start/<flow>, /v3/login/step/<process>/<step>/<type>,
  /v3/logins, /v3/logout/<login>; or with parameters, /v3/seva/profile-photos?user=... Only /v3/ paths are forwarded.
- GET /_synapse/client/telemat/bridges: the bridges there are, and who runs the server, which the apps tell people
  before they connect a messenger: {"bridges": ["telegram", ...], "server": {"owner": "...", "privacy": "https://..."}}.

homeserver.yaml:
  modules:
    - module: bridge_login.BridgeLogin
      config:
        bridges:
          telegram: http://mautrix-telegram:29317
          whatsapp: http://mautrix-whatsapp:29318
        # Who could read the connected chats, as the apps say it, and the privacy policy.
        owner: Vera Example
        privacy: https://example.org/privacy.html
        # Bridges on people's own devices (own_bridges.py), as bridge=own-telegram: where the hub is, and its secret.
        own_bridges_hub: http://own-bridges:29400
        own_bridges_secret_path: /data/own_bridges.secret
"""
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi

from own_bridges import REGISTERED, hub_token
from own_threads import run_apart


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 1024 * 1024
# A step that waits for the phone (a QR code to scan, a code to enter) holds the request until something happens.
TIMEOUT_SECONDS = 300


class BridgeLogin:
    def __init__(self, config: dict, api: ModuleApi):
        bridges = {name: url.rstrip("/") for name, url in (config.get("bridges") or {}).items()}
        server = {key: config[key] for key in ("owner", "privacy") if config.get(key)}
        own = None
        if config.get("own_bridges_hub"):
            own = (config["own_bridges_hub"].rstrip("/"), open(config["own_bridges_secret_path"]).read().strip())
        api.register_web_resource("/_synapse/client/telemat/bridge", BridgeResource(api, bridges, own))
        api.register_web_resource("/_synapse/client/telemat/bridges", BridgesResource(api, bridges, server))

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}


class BridgesResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: dict[str, str], server: dict[str, str]):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges
        self._server = server

    async def _async_render_GET(self, request):
        await self._api.get_user_by_req(request)
        # Without those that are on a person's device by now.
        return 200, {"bridges": sorted(set(self._bridges) - set(REGISTERED.values())), "server": self._server}


class BridgeResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: dict[str, str], own: tuple[str, str] | None):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges
        self._own = own

    async def _async_render_GET(self, request):
        return await self._handle(request, None)

    async def _async_render_POST(self, request):
        return await self._handle(request, request.content.read(MAX_BODY_BYTES) or b"{}")

    async def _handle(self, request, body: bytes | None):
        requester = await self._api.get_user_by_req(request)
        bridge = _arg(request, "bridge")
        path, _, params = _arg(request, "path").partition("?")
        # One that was the server's is still asked for by its name, for its chats.
        is_own = self._own is not None and (bridge.startswith("own-") or REGISTERED.get((requester.user.to_string(), bridge)) == bridge)
        base = self._bridges.get(bridge)
        if base is None and not is_own:
            raise SynapseError(404, f"No bridge called {bridge!r}", "M_NOT_FOUND")
        if not path.startswith("/v3/") or ".." in path:
            raise SynapseError(400, "Only the bridge's /v3/ API can be reached", "M_INVALID_PARAM")
        # Whose bridge logins are used is the token's to say, not the app's.
        query = urllib.parse.urlencode(
            [("user_id", requester.user.to_string())]
            + [(key, value) for key, value in urllib.parse.parse_qsl(params) if key.lower() != "user_id"]
        )
        url = f"{base}/_matrix/provision{urllib.parse.quote(path)}?{query}"
        auth = request.getHeader("Authorization") or ""
        if is_own:
            return await self._ask_own(requester.user.to_string(), bridge.removeprefix("own-"), path, query, body, auth)
        return await run_apart(self._api, "bridges", _forward, url, body, auth)

    async def _ask_own(self, user_id: str, network: str, path: str, query: str, body: bytes | None, auth: str):
        """The same request, to the bridge on the person's own device: the hub passes it on over its connection."""
        hub, secret = self._own
        name = REGISTERED.get((user_id, network))
        if name is None:
            raise SynapseError(404, "You have no such bridge on a device of yours", "M_NOT_FOUND")
        try:
            content = json.loads(body) if body else None
        except ValueError:
            raise SynapseError(400, "The body isn't JSON", "M_NOT_JSON")
        message = json.dumps({
            "method": "GET" if body is None else "POST",
            "path": f"/_matrix/provision{path}",
            "query": query,
            "headers": {"Authorization": [auth], "Content-Type": ["application/json"]},
            "body": content,
        }).encode()
        return await run_apart(self._api, "bridges", _forward, f"{hub}/{name}/proxy", message, f"Bearer {hub_token(secret, name)}")


def _arg(request, name: str) -> str:
    return (request.args.get(name.encode()) or [b""])[0].decode()


def _forward(url: str, body: bytes | None, auth: str):
    headers = {"Authorization": auth}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"errcode": "M_UNKNOWN", "error": f"Bridge error ({e.code})"}
    except OSError as e:
        return 502, {"errcode": "M_UNKNOWN", "error": f"Bridge unreachable: {e}"}
