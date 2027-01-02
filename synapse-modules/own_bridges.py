"""Bridges that belong to one person and run on a device of theirs, e.g. in the app on their phone.

The server's own bridges hold people's sign-ins to other messengers and read their chats to pass them on. A bridge of
one's own does that on the person's device: the sign-in and the messages stay there, and what it puts on this server, for
the person's other devices, is end-to-end encrypted. The server sees that there are chats, who (by an opaque ID) writes
in them and when, and not what.

Such a bridge is an app service like the others, but registered while Synapse runs, for one person: it can act for its
own users, @own<random>_<network>_..., and for the person themselves, to put what they write on the messenger in the
chats as theirs, and for nobody else. It has no address; it connects to ../own-bridges/hub.py, which Synapse and the
sign-in API reach it through.

- POST /_synapse/client/telemat/own_bridges {"network": "telegram"}: registers one, or gives the one there is. With
  {"network": ..., "reset": true} it's a new one in any case, for another device, and the one before is no more. Returns
  what its configuration needs: {"id", "as_token", "hs_token", "puppet_token", "prefix", "bot", "user_id", "server_name",
  "homeserver_url", "network_config"}.
  With {"network": ..., "move": true} it stays the same one, for another device that has its backup, and the device
  before is locked out.
- GET /_synapse/client/telemat/own_bridges: {"bridges": [{"network", "id", "token_id", "backup"}], "networks": [...]},
  where token_id tells a device whether it's the one that has the bridge, as the start of the SHA-256 of the as_token,
  and backup is when it was made, in seconds, or null.
- PUT /_synapse/client/telemat/own_bridges_backup, with the bridge's as_token: keeps the body, which its device has
  encrypted with a key the server doesn't have: which chat is which, for the next device to go on with the same ones.
- GET /_synapse/client/telemat/own_bridges_backup?network=telegram: the person's own gets it back.
- POST /_synapse/client/telemat/own_bridges_remove {"network": ...}: unregisters it. Its chats stay as they are.

homeserver.yaml:
  modules:
    - module: own_bridges.OwnBridges
      config:
        # Where Synapse finds the hub.
        hub_url: http://own-bridges:29400
        # The homeserver's address for the bridges, when the one the apps use doesn't lead to the hub.
        public_url: https://matrix.example.org
        # Shared with the hub, which knows by it who is Synapse.
        secret_path: /data/own_bridges.secret
        store_path: /data/own_bridges.db
        backup_path: /data/own_bridges_backups
        networks: [telegram, whatsapp, instagram, messenger, signal]
        # A JSON file with what the network part of a bridge's configuration needs, by network: Telegram's api_id and
        # api_hash, which are the app's and not a person's.
        network_config_path: /data/own_bridges_networks.json
"""
import base64
import hashlib
import hmac
import json
import logging
import pathlib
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

from own_threads import run_apart


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 10_000
MAX_BACKUP_BYTES = 100 * 1024 * 1024


# The network part of a bridge's configuration, where it's not the bridge's own default: as on the server's bridges.
NETWORK_CONFIG: dict[str, dict] = {
    "telegram": {
        "albums_as_galleries": True,
        "contact_avatars": True,
        "sync": {"create_limit": -1, "update_limit": -1},
    },
    "instagram": {"cache_connection_state": False, "thread_backfill": {"batch_count": -1}},
    "messenger": {"cache_connection_state": False, "send_presence_on_typing": True, "thread_backfill": {"batch_count": -1}},
    "signal": {"device_name": "Telemat", "number_in_topic": True},
    "whatsapp": {
        "archive_tag": "m.lowpriority",
        "displayname_template": "{{if .FullName}}{{.FullName}}{{else if .BusinessName}}{{.BusinessName}}{{else if .PushName}}~{{.PushName}}{{else}}{{or .Phone .RedactedPhone \"Unknown user\"}}{{end}}",
        "enable_status_broadcast": False,
        "history_sync": {"backwards_on_demand": True, "request_full_sync": True},
        "send_presence_on_typing": True,
    },
}

# The bridges there are, by person and network, for bridge_login.
REGISTERED: dict[tuple[str, str], str] = {}


def new_bridge_id(network: str) -> str:
    """Says nothing about whose it is, and is another each time: a bridge that starts anew doesn't know the chats, nor
    has the keys, of the one before."""
    return f"own{secrets.token_hex(5)}_{network}"


def hub_token(secret: str, name: str) -> str:
    """What the hub knows a bridge's transactions by, without a list of bridges."""
    return hmac.new(secret.encode(), name.encode(), hashlib.sha256).hexdigest()


class OwnBridges:
    def __init__(self, config: dict, api: ModuleApi):
        self._api = api
        self._server_name = api.server_name
        self._hub_url = config["hub_url"].rstrip("/")
        self._public_url = config.get("public_url")
        self._secret = open(config["secret_path"]).read().strip()
        self.networks: list[str] = config.get("networks") or ["telegram", "whatsapp", "instagram", "messenger", "signal"]
        path = config.get("network_config_path")
        self._network_config: dict[str, dict] = json.load(open(path)) if path else {}
        self._backup_path = pathlib.Path(config.get("backup_path", "/data/own_bridges_backups"))
        self._backup_path.mkdir(mode=0o700, exist_ok=True)
        self._store = api._hs.get_datastores().main
        self._db = sqlite3.connect(config.get("store_path", "/data/own_bridges.db"), check_same_thread=False, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS own_bridges (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, network TEXT NOT NULL,"
            " as_token TEXT NOT NULL, puppet_token TEXT NOT NULL, created_at INTEGER NOT NULL)"
        )
        for name, user_id, network, *tokens in self._db.execute("SELECT id, user_id, network, as_token, puppet_token FROM own_bridges").fetchall():
            self._register(name, user_id, network, *tokens)
        api.register_web_resource("/_synapse/client/telemat/own_bridges", OwnBridgesResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_backup", BackupResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_remove", RemoveResource(api, self))

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("hub_url", "secret_path"):
            if not config.get(key):
                raise ValueError(f"own_bridges needs {key}")
        return config

    def bridges_of(self, user_id: str) -> list[dict]:
        rows = self._db.execute("SELECT network, id, as_token FROM own_bridges WHERE user_id = ? ORDER BY network", (user_id,))
        return [
            {
                "network": network,
                "id": name,
                "token_id": hashlib.sha256(token.encode()).hexdigest()[:16],
                "backup": self._backed_up_at(name),
            }
            for network, name, token in rows
        ]

    def _backed_up_at(self, name: str) -> int | None:
        try:
            return int(self.backup_file(name).stat().st_mtime)
        except FileNotFoundError:
            return None

    def backup_file(self, name: str) -> pathlib.Path:
        return self._backup_path / name

    def create(self, user_id: str, network: str, reset: bool, move: bool) -> dict:
        if network not in self.networks:
            raise SynapseError(400, f"There's no own bridge for {network!r}", Codes.INVALID_PARAM)
        row = self._db.execute(
            "SELECT id, as_token, puppet_token FROM own_bridges WHERE user_id = ? AND network = ?", (user_id, network)
        ).fetchone()
        if not row or reset:
            self.remove(user_id, network)
            row = (new_bridge_id(network), secrets.token_urlsafe(48), secrets.token_urlsafe(48))
            self._db.execute(
                "INSERT INTO own_bridges (id, as_token, puppet_token, user_id, network, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (*row, user_id, network, int(time.time())),
            )
            self._register(row[0], user_id, network, *row[1:])
        elif move:
            row = (row[0], secrets.token_urlsafe(48), secrets.token_urlsafe(48))
            self._db.execute("UPDATE own_bridges SET as_token = ?, puppet_token = ? WHERE id = ?", (*row[1:], row[0]))
            self._register(row[0], user_id, network, *row[1:])
        name, token, puppet_token = row
        return {
            "id": name,
            "as_token": token,
            "hs_token": hub_token(self._secret, name),
            "puppet_token": puppet_token,
            "prefix": f"{name}_",
            "bot": f"{name}bot",
            "user_id": user_id,
            "server_name": self._server_name,
            "homeserver_url": self._public_url,
            "network_config": {**NETWORK_CONFIG.get(network, {}), **self._network_config.get(network, {})},
        }

    def remove(self, user_id: str, network: str) -> None:
        name = REGISTERED.pop((user_id, network), None)
        if name:
            self._db.execute("DELETE FROM own_bridges WHERE id = ?", (name,))
            self.backup_file(name).unlink(missing_ok=True)
            self._replace(name, [])

    def _register(self, name: str, user_id: str, network: str, token: str, puppet_token: str) -> None:
        REGISTERED[user_id, network] = name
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
        return 200, self._bridges.create(user_id, _network(body), body.get("reset") is True, body.get("move") is True)


class BackupResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: OwnBridges):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges

    async def _async_render_PUT(self, request):
        requester = await self._api.get_user_by_req(request)
        name = requester.app_service_id
        if name not in REGISTERED.values():
            raise SynapseError(403, "Only for bridges on people's own devices", Codes.FORBIDDEN)
        await run_apart(self._api, "own_bridges", self._keep, name, request.content)
        return 200, {}

    def _keep(self, name: str, content) -> None:
        file = self._bridges.backup_file(name)
        unfinished = file.with_suffix(".new")
        size = 0
        with open(unfinished, "wb") as out:
            while part := content.read(1024 * 1024):
                size += len(part)
                if size > MAX_BACKUP_BYTES:
                    unfinished.unlink()
                    raise SynapseError(413, "The backup is too large", Codes.TOO_LARGE)
                out.write(part)
        unfinished.chmod(0o600)
        unfinished.replace(file)

    async def _async_render_GET(self, request):
        user_id = await _person(self._api, request)
        network = (request.args.get(b"network") or [b""])[0].decode()
        name = REGISTERED.get((user_id, network))
        try:
            content = await run_apart(self._api, "own_bridges", self._bridges.backup_file(name).read_bytes) if name else None
        except FileNotFoundError:
            content = None
        if content is None:
            raise SynapseError(404, "There's no backup", Codes.NOT_FOUND)
        return 200, {"backup": base64.b64encode(content).decode()}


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
