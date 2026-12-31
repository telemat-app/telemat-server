"""New tabs of Telemat web, signed in by a running tab of the account, on a homeserver whose sign-in is MAS.

Each tab of the web app is a device of its own (its encryption can't be shared). Without MAS a running tab asks for a
login token (login_via_existing_session); MAS has none, and its sign-in asks "Continue to Telemat?" every time. So the
running tab asks here: the device is made through MAS's admin API, as a personal session of the user, and is signed
out here when the tab is closed.

- POST /_synapse/client/telemat/tab_login: a new device of the caller's account,
  {"user_id", "device_id", "access_token"}.
- POST /_synapse/client/telemat/tab_logout: signs out the caller's device, if it's one made here.
- POST /_synapse/client/telemat/device_logout: signs out other devices of the caller's account,
  {"device_ids": ["ABC", ...]}. Without MAS an app does it itself (/delete_devices), with MAS only on the account page.
  GET answers whether it can be asked.

homeserver.yaml:
  modules:
    - module: tab_login.TabLogin
      config:
        mas_url: http://mas:8080
        client_id: 01JTE1EMATADM0000000000000
        client_secret_path: /data/mas-admin-secret

MAS config.yaml: the client, with client_auth_method client_secret_basic, in clients and in
policy.data.admin_clients.
"""
import base64
import json
import logging
import secrets
import string
import time
import urllib.error
import urllib.parse
import urllib.request

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi

from own_threads import run_apart


logger = logging.getLogger(__name__)

DEVICE_SCOPE = "urn:matrix:client:device:"
# Apps that sign in with OAuth may ask for the device by its older name.
DEVICE_SCOPES = (DEVICE_SCOPE, "urn:matrix:org.matrix.msc2967.client:device:")
MAX_DEVICES = 200
TIMEOUT_SECONDS = 10


class TabLogin:
    def __init__(self, config: dict, api: ModuleApi):
        mas = Mas(config["mas_url"].rstrip("/"), config["client_id"], _secret(config))
        api.register_web_resource("/_synapse/client/telemat/tab_login", TabLoginResource(api, mas))
        api.register_web_resource("/_synapse/client/telemat/tab_logout", TabLogoutResource(api, mas))
        device_mas = Mas(
            config["mas_url"].rstrip("/"), config["client_id"], _secret(config), failed="Couldn't remove the device"
        )
        api.register_web_resource("/_synapse/client/telemat/device_logout", DeviceLogoutResource(api, device_mas))

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("mas_url", "client_id"):
            if not config.get(key):
                raise Exception(f"tab_login: {key} is missing")
        if not config.get("client_secret") and not config.get("client_secret_path"):
            raise Exception("tab_login: client_secret or client_secret_path is missing")
        return config


def _secret(config: dict) -> str:
    if config.get("client_secret"):
        return config["client_secret"]
    with open(config["client_secret_path"]) as f:
        return f.read().strip()


class TabLoginResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, mas: "Mas"):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._mas = mas

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        if requester.app_service_id is not None or requester.device_id is None:
            raise SynapseError(403, "Only a signed-in device can sign in a tab", "M_FORBIDDEN")
        user_id = requester.user.to_string()
        # Like the device IDs Synapse makes.
        device_id = "".join(secrets.choice(string.ascii_uppercase) for _ in range(10))
        token = await run_apart(self._api, "sessions", self._mas.new_device, requester.user.localpart, device_id)
        logger.info("Signed in a tab of %s as %s, for %s", user_id, device_id, requester.device_id)
        return 200, {"user_id": user_id, "device_id": device_id, "access_token": token}


class TabLogoutResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, mas: "Mas"):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._mas = mas

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        if requester.device_id is None:
            raise SynapseError(400, "No device to sign out", "M_INVALID_PARAM")
        revoked = await run_apart(self._api, "sessions",
            self._mas.revoke_device, requester.user.localpart, requester.device_id
        )
        return 200, {"signed_out": revoked}


class DeviceLogoutResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, mas: "Mas"):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._mas = mas

    async def _async_render_GET(self, request):
        await self._requester(request)
        return 200, {}

    async def _async_render_POST(self, request):
        requester = await self._requester(request)
        try:
            body = json.loads(request.content.read())
        except ValueError:
            raise SynapseError(400, "Not JSON", "M_NOT_JSON")
        device_ids = body.get("device_ids") if isinstance(body, dict) else None
        if (
            not isinstance(device_ids, list)
            or not 0 < len(device_ids) <= MAX_DEVICES
            or not all(isinstance(device_id, str) and device_id for device_id in device_ids)
        ):
            raise SynapseError(400, f"device_ids must list 1 to {MAX_DEVICES} devices", "M_INVALID_PARAM")
        if requester.device_id in device_ids:
            raise SynapseError(400, "This device signs out by itself", "M_INVALID_PARAM")
        user_id = requester.user.to_string()
        await run_apart(self._api, "sessions", self._mas.end_devices, requester.user.localpart, device_ids)
        # MAS tells Synapse a little later: gone from the list of devices right away, also those MAS doesn't know.
        await self._api._hs.get_device_handler().delete_devices(user_id, device_ids)
        logger.info("Signed out %s of %s, for %s", ", ".join(map(repr, device_ids)), user_id, requester.device_id)
        return 200, {}

    async def _requester(self, request):
        requester = await self._api.get_user_by_req(request)
        if requester.app_service_id is not None or requester.device_id is None:
            raise SynapseError(403, "Only a signed-in device can sign out others", "M_FORBIDDEN")
        return requester


class Mas:
    """MAS's admin API, as the client given (client credentials, scope urn:mas:admin)."""

    def __init__(self, url: str, client_id: str, client_secret: str, failed: str = "Couldn't sign in the tab"):
        self._url = url
        # What the caller is told when MAS can't be asked.
        self._failed = failed
        self._basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self._token = ""
        self._token_expires = 0.0

    def new_device(self, localpart: str, device_id: str) -> str:
        user = self._request("GET", f"/api/admin/v1/users/by-username/{urllib.parse.quote(localpart)}")
        session = self._request(
            "POST",
            "/api/admin/v1/personal-sessions",
            {
                "actor_user_id": user["data"]["id"],
                "human_name": "Telemat Web (tab)",
                "scope": f"urn:matrix:client:api:* {DEVICE_SCOPE}{device_id}",
            },
        )
        return session["data"]["attributes"]["access_token"]

    def revoke_device(self, localpart: str, device_id: str) -> bool:
        user = self._request("GET", f"/api/admin/v1/users/by-username/{urllib.parse.quote(localpart)}")
        query = urllib.parse.urlencode(
            {"filter[actor_user]": user["data"]["id"], "filter[scope]": DEVICE_SCOPE + device_id, "filter[status]": "active"}
        )
        sessions = self._request("GET", f"/api/admin/v1/personal-sessions?{query}")["data"]
        for session in sessions:
            self._request("POST", f"/api/admin/v1/personal-sessions/{session['id']}/revoke")
        return bool(sessions)

    def end_devices(self, localpart: str, device_ids: list[str]) -> None:
        """Ends every session of the user's devices, whichever way they signed in."""
        user = self._request("GET", f"/api/admin/v1/users/by-username/{urllib.parse.quote(localpart)}")["data"]["id"]
        for device_id in device_ids:
            for scope in DEVICE_SCOPES:
                filters = {"filter[user]": user, "filter[scope]": scope + device_id, "filter[status]": "active"}
                for session in self._list("/api/admin/v1/oauth2-sessions", filters):
                    self._request("POST", f"/api/admin/v1/oauth2-sessions/{session['id']}/finish")
            self.revoke_device(localpart, device_id)
        # Sessions of the password sign-in can't be asked for by device.
        filters = {"filter[user]": user, "filter[status]": "active"}
        for session in self._list("/api/admin/v1/compat-sessions", filters):
            if session["attributes"]["device_id"] in device_ids:
                self._request("POST", f"/api/admin/v1/compat-sessions/{session['id']}/finish")

    def _list(self, path: str, filters: dict) -> list[dict]:
        found: list[dict] = []
        page: dict = {"page[first]": 100}
        while True:
            data = self._request("GET", f"{path}?{urllib.parse.urlencode({**filters, **page})}")["data"]
            found += data
            if len(data) < 100:
                return found
            page["page[after]"] = data[-1]["id"]

    def new_registration_token(self, uses: int, expires_at: str) -> str:
        """A code to sign up with, see invites.py."""
        token = self._request(
            "POST", "/api/admin/v1/user-registration-tokens", {"usage_limit": uses, "expires_at": expires_at}
        )
        return token["data"]["attributes"]["token"]

    def _admin_token(self) -> str:
        if time.time() < self._token_expires - 30:
            return self._token
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": "urn:mas:admin"}).encode()
        req = urllib.request.Request(
            f"{self._url}/oauth2/token",
            data=body,
            headers={"Authorization": f"Basic {self._basic}", "Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            token = json.loads(resp.read())
        self._token = token["access_token"]
        self._token_expires = time.time() + token.get("expires_in", 300)
        return self._token

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self._admin_token()}"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = urllib.request.Request(f"{self._url}{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            logger.warning("MAS admin API %s %s: %s %s", method, path, e.code, e.read()[:300])
            raise SynapseError(502, self._failed, "M_UNKNOWN")
        except OSError as e:
            logger.warning("MAS admin API unreachable: %s", e)
            raise SynapseError(502, self._failed, "M_UNKNOWN")
