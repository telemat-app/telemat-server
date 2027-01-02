"""Bridges that belong to one person and run on a device of theirs, e.g. in the app on their phone.

The server's own bridges hold people's sign-ins to other messengers and read their chats to pass them on. A bridge of
one's own does that on the person's device: the sign-in and the messages stay there, and what it puts on this server, for
the person's other devices, is end-to-end encrypted. The server sees that there are chats, who (by an opaque ID) writes
in them and when, and not what.

Such a bridge is an app service like the others, but registered while Synapse runs, for one person: it can act for its
own users, @own<person>_<network>_..., and for the person themselves, to put what they write on the messenger in the
chats as theirs, and for nobody else. It has no address; it connects to ../own-bridges/hub.py, which Synapse and the
sign-in API reach it through.

- POST /_synapse/client/telemat/own_bridges {"network": "telegram"}: registers one, or gives the one there is. With
  {"network": ..., "reset": true} its tokens are new, so that a device that had it before doesn't any more. Returns
  what its configuration needs: {"id", "as_token", "hs_token", "puppet_token", "prefix", "bot", "user_id", "server_name"}.
- GET /_synapse/client/telemat/own_bridges: {"bridges": [{"network", "id"}], "networks": [...]}.
- POST /_synapse/client/telemat/own_bridges_remove {"network": ...}: unregisters it. Its chats stay as they are.

homeserver.yaml:
  modules:
    - module: own_bridges.OwnBridges
      config:
        # Where Synapse finds the hub.
        hub_url: http://own-bridges:29400
        # Shared with the hub, which knows by it who is Synapse.
        secret_path: /data/own_bridges.secret
        store_path: /data/own_bridges.db
        networks: [telegram, whatsapp]
"""
import hashlib
import hmac
import json
import logging
import re
import secrets
import sqlite3
import time

from synapse.api.errors import Codes, SynapseError
from synapse.appservice import ApplicationService
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi
from synapse.storage.databases.main.appservice import _make_exclusive_regex
from synapse.types import UserID


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 10_000


def person_key(user_id: str) -> str:
    """Names a person in the IDs of their bridges, without saying who it is."""
    return hashlib.sha256(user_id.encode()).hexdigest()[:10]


def bridge_id(user_id: str, network: str) -> str:
    return f"own{person_key(user_id)}_{network}"


def hub_token(secret: str, name: str) -> str:
    """What the hub knows a bridge's transactions by, without a list of bridges."""
    return hmac.new(secret.encode(), name.encode(), hashlib.sha256).hexdigest()


class OwnBridges:
    def __init__(self, config: dict, api: ModuleApi):
        self._api = api
        self._server_name = api.server_name
        self._hub_url = config["hub_url"].rstrip("/")
        self._secret = open(config["secret_path"]).read().strip()
        self.networks: list[str] = config.get("networks") or ["telegram", "whatsapp"]
        self._store = api._hs.get_datastores().main
        self._db = sqlite3.connect(config.get("store_path", "/data/own_bridges.db"), check_same_thread=False, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS own_bridges (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, network TEXT NOT NULL,"
            " as_token TEXT NOT NULL, puppet_token TEXT NOT NULL, created_at INTEGER NOT NULL)"
        )
        for name, user_id, *tokens in self._db.execute("SELECT id, user_id, as_token, puppet_token FROM own_bridges").fetchall():
            self._register(name, user_id, *tokens)
        api.register_web_resource("/_synapse/client/telemat/own_bridges", OwnBridgesResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_remove", RemoveResource(api, self))

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("hub_url", "secret_path"):
            if not config.get(key):
                raise ValueError(f"own_bridges needs {key}")
        return config

    def bridges_of(self, user_id: str) -> list[dict]:
        rows = self._db.execute("SELECT network, id FROM own_bridges WHERE user_id = ? ORDER BY network", (user_id,))
        return [{"network": network, "id": name} for network, name in rows]

    def create(self, user_id: str, network: str, reset: bool) -> dict:
        if network not in self.networks:
            raise SynapseError(400, f"There's no own bridge for {network!r}", Codes.INVALID_PARAM)
        name = bridge_id(user_id, network)
        row = self._db.execute("SELECT as_token, puppet_token FROM own_bridges WHERE id = ?", (name,)).fetchone()
        if not row or reset:
            row = (secrets.token_urlsafe(48), secrets.token_urlsafe(48))
            self._db.execute(
                "INSERT OR REPLACE INTO own_bridges (id, user_id, network, as_token, puppet_token, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (name, user_id, network, *row, int(time.time())),
            )
            self._register(name, user_id, *row)
        token, puppet_token = row
        return {
            "id": name,
            "as_token": token,
            "hs_token": hub_token(self._secret, name),
            "puppet_token": puppet_token,
            "prefix": f"{name}_",
            "bot": f"{name}bot",
            "user_id": user_id,
            "server_name": self._server_name,
        }

    def remove(self, user_id: str, network: str) -> None:
        name = bridge_id(user_id, network)
        self._db.execute("DELETE FROM own_bridges WHERE id = ?", (name,))
        self._replace(name, [])

    def _register(self, name: str, user_id: str, token: str, puppet_token: str) -> None:
        server = re.escape(self._server_name)
        bridge = ApplicationService(
            token=token,
            id=name,
            # Not the bot: Synapse doesn't let an app service's own user /sync, as the bot does for its keys.
            sender=UserID(f"{name}as", self._server_name),
            url=f"{self._hub_url}/{name}",
            hs_token=hub_token(self._secret, name),
            namespaces={"users": [
                {"regex": f"@{name}_.+:{server}", "exclusive": True},
                {"regex": f"@{name}bot:{server}", "exclusive": True},
            ]},
            rate_limited=False,
            supports_ephemeral=True,
            msc4190_device_management=True,
        )
        # As whom the person writes on the messenger itself. One of its own, without an address: an app service that's
        # interested in a user is sent everything from all their chats.
        puppet = ApplicationService(
            token=puppet_token,
            id=f"{name}_me",
            sender=UserID(f"{name}me", self._server_name),
            url=None,
            hs_token=secrets.token_urlsafe(48),
            namespaces={"users": [{"regex": f"{re.escape(user_id)}$", "exclusive": False}]},
            rate_limited=False,
            msc4190_device_management=True,
        )
        self._replace(name, [bridge, puppet])

    def _replace(self, name: str, registered: list[ApplicationService]) -> None:
        """Synapse reads its app services once, when it starts: this changes the list it has."""
        services = self._store.services_cache
        services[:] = [other for other in services if other.id not in (name, f"{name}_me")] + registered
        self._store.exclusive_user_regex = _make_exclusive_regex(services)


class OwnBridgesResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: OwnBridges):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges

    async def _async_render_GET(self, request):
        user_id = await _person(self._api, request)
        return 200, {"bridges": self._bridges.bridges_of(user_id), "networks": self._bridges.networks}

    async def _async_render_POST(self, request):
        user_id = await _person(self._api, request)
        body = _body(request)
        return 200, self._bridges.create(user_id, _network(body), body.get("reset") is True)


class RemoveResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: OwnBridges):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges

    async def _async_render_POST(self, request):
        user_id = await _person(self._api, request)
        self._bridges.remove(user_id, _network(_body(request)))
        return 200, {}


async def _person(api: ModuleApi, request) -> str:
    """Who asks: a person with an account, not a guest, nor an app service acting as one."""
    requester = await api.get_user_by_req(request)
    if requester.app_service_id:
        raise SynapseError(403, "Only for people", Codes.FORBIDDEN)
    return requester.user.to_string()


def _body(request) -> dict:
    try:
        body = json.loads(request.content.read(MAX_BODY_BYTES))
    except ValueError:
        raise SynapseError(400, "The body isn't JSON", Codes.NOT_JSON)
    if not isinstance(body, dict):
        raise SynapseError(400, "The body isn't an object", Codes.BAD_JSON)
    return body


def _network(body: dict) -> str:
    network = body.get("network")
    if not isinstance(network, str) or not re.fullmatch(r"[a-z]{2,20}", network):
        raise SynapseError(400, "network is missing", Codes.INVALID_PARAM)
    return network
