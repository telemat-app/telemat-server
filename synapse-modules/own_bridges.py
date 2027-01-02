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
- GET /_synapse/client/telemat/own_bridges: {"bridges": [{"network", "id", "token_id", "backup", "is_encrypted"}],
  "networks": [...], "moving": [...]},
  where token_id tells a device whether it's the one that has the bridge, as the start of the SHA-256 of the as_token,
  and backup is when it was made, in seconds, or null.
- PUT /_synapse/client/telemat/own_bridges_backup, with the bridge's as_token: keeps the body, which its device has
  encrypted with a key the server doesn't have: which chat is which, for the next device to go on with the same ones.
- GET /_synapse/client/telemat/own_bridges_backup?network=telegram: the person's own gets it back; with &raw=1 as it is,
  else as base64 in JSON.
- GET /_synapse/client/telemat/own_bridges_moving?network=telegram: a bridge of the server's that is to go on on the
  person's device, with its sign-ins and its chats as they are: its database, gzipped, as
  ../own-bridges/move-to-device.sh has put it in moving_path. Then POST .../own_bridges {"network": ..., "take": true}
  gives its configuration, and it's the device's from then on: it keeps its ID and its users, and the server's is locked
  out. Once it runs there, {"network": ..., "taken": true} has what was put there deleted; until then it can be taken
  again. Such networks are in "moving" of the list. What's in those chats isn't encrypted until
- POST /_synapse/client/telemat/own_bridges_encrypt {"network": ...}: has them encrypted from now on, which can't be
  undone. Returns {"left": n}, and is asked again until that's 0.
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
        moving_path: /data/own_bridges_moving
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
from synapse.media._base import respond_with_file
from synapse.module_api import ModuleApi
from synapse.storage.databases.main.appservice import _make_exclusive_regex
from synapse.types import UserID

from own_threads import run_apart


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 10_000
MAX_BACKUP_BYTES = 100 * 1024 * 1024
ENCRYPTED_AT_ONCE = 50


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
        # By network: bridge.db.gz, and about.json with {"user_id", "network_config"}.
        self._moving_path = pathlib.Path(config.get("moving_path", "/data/own_bridges_moving"))
        self._moving_path.mkdir(mode=0o700, exist_ok=True)
        # The server's bridges that are on devices now, as they were.
        self._servers_own: dict[str, ApplicationService] = {}
        self._store = api._hs.get_datastores().main
        self._db = sqlite3.connect(config.get("store_path", "/data/own_bridges.db"), check_same_thread=False, isolation_level=None)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS own_bridges (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, network TEXT NOT NULL,"
            " as_token TEXT NOT NULL, puppet_token TEXT NOT NULL, created_at INTEGER NOT NULL)"
        )
        if "network_config" not in {row[1] for row in self._db.execute("PRAGMA table_info(own_bridges)")}:
            self._db.execute("ALTER TABLE own_bridges ADD COLUMN network_config TEXT")
            self._db.execute("ALTER TABLE own_bridges ADD COLUMN is_encrypted INTEGER NOT NULL DEFAULT 1")
        for name, user_id, network, *tokens in self._db.execute("SELECT id, user_id, network, as_token, puppet_token FROM own_bridges").fetchall():
            self._register(name, user_id, network, *tokens)
        api.register_web_resource("/_synapse/client/telemat/own_bridges", OwnBridgesResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_backup", BackupResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_remove", RemoveResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_moving", MovingResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/own_bridges_encrypt", EncryptResource(api, self))

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("hub_url", "secret_path"):
            if not config.get(key):
                raise ValueError(f"own_bridges needs {key}")
        return config

    def bridges_of(self, user_id: str) -> list[dict]:
        rows = self._db.execute("SELECT network, id, as_token, is_encrypted FROM own_bridges WHERE user_id = ? ORDER BY network", (user_id,))
        return [
            {
                "network": network,
                "id": name,
                "token_id": hashlib.sha256(token.encode()).hexdigest()[:16],
                "backup": self._backed_up_at(name),
                # One that was the server's has chats from then that aren't.
                "is_encrypted": bool(is_encrypted),
            }
            for network, name, token, is_encrypted in rows
        ]

    def _about_moving(self, network: str) -> dict | None:
        try:
            return json.loads((self._moving_path / network / "about.json").read_text())
        except FileNotFoundError:
            return None

    def moving_of(self, user_id: str) -> list[str]:
        """The server's bridges that are ready to go on on a device of this person."""
        return [network for network in self.networks if (about := self._about_moving(network)) and about["user_id"] == user_id]

    def moving_database(self, user_id: str, network: str) -> pathlib.Path:
        if network not in self.moving_of(user_id):
            raise SynapseError(404, "There's no such bridge to move", Codes.NOT_FOUND)
        return self._moving_path / network / "bridge.db.gz"

    def taken(self, user_id: str, network: str) -> dict:
        """The device runs it: what it got has the sign-ins, which aren't the server's to have any more."""
        database = self.moving_database(user_id, network)
        if REGISTERED.get((user_id, network)) != network:
            raise SynapseError(400, "It isn't on a device yet", Codes.INVALID_PARAM)
        (database.parent / "about.json").unlink()
        database.unlink(missing_ok=True)
        return {}

    def take(self, user_id: str, network: str) -> dict:
        self.moving_database(user_id, network)
        config = self._about_moving(network)["network_config"]
        self.remove(user_id, network)
        row = (network, secrets.token_urlsafe(48), secrets.token_urlsafe(48))
        self._db.execute(
            "INSERT INTO own_bridges (id, as_token, puppet_token, user_id, network, created_at, network_config, is_encrypted) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (*row, user_id, network, int(time.time()), json.dumps(config)),
        )
        self._register(network, user_id, network, *row[1:])
        return self.create(user_id, network, reset=False, move=False)

    async def encrypt(self, user_id: str, network: str) -> int:
        """Turns encryption on in the next chats of a bridge that was the server's. Returns how many are left."""
        if REGISTERED.get((user_id, network)) != network:
            raise SynapseError(404, "You have no such bridge that was the server's", Codes.NOT_FOUND)
        bot = f"@{network}bot:{self._server_name}"
        rooms = []
        for room_id in sorted(await self._store.get_rooms_for_user(bot)):
            state = await self._api.get_room_state(room_id, [("m.room.encryption", ""), ("m.room.create", ""), ("m.room.member", user_id)])
            create, member = state.get(("m.room.create", "")), state.get(("m.room.member", user_id))
            if ("m.room.encryption", "") in state or not create or create.content.get("type") == "m.space":
                continue
            # Its own rooms, which the other person's user can have made.
            if create.sender.startswith((bot, f"@{network}_")) and member and member.membership in ("join", "invite"):
                rooms.append(room_id)
        for room_id in rooms[:ENCRYPTED_AT_ONCE]:
            await self._api.create_and_send_event_into_room({
                "type": "m.room.encryption",
                "room_id": room_id,
                "sender": bot,
                "state_key": "",
                "content": {"algorithm": "m.megolm.v1.aes-sha2"},
            })
        left = max(0, len(rooms) - ENCRYPTED_AT_ONCE)
        if not left:
            self._db.execute("UPDATE own_bridges SET is_encrypted = 1 WHERE id = ?", (network,))
        return left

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
        kept, is_encrypted = self._db.execute("SELECT network_config, is_encrypted FROM own_bridges WHERE id = ?", (name,)).fetchone()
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
            "require_encryption": bool(is_encrypted),
            "network_config": json.loads(kept) if kept else {**NETWORK_CONFIG.get(network, {}), **self._network_config.get(network, {})},
        }

    def remove(self, user_id: str, network: str) -> None:
        name = REGISTERED.pop((user_id, network), None)
        if name:
            self._db.execute("DELETE FROM own_bridges WHERE id = ?", (name,))
            self.backup_file(name).unlink(missing_ok=True)
            # The server's own is let in again, if it was that.
            servers = self._servers_own.pop(name, None)
            self._replace(name, [servers] if servers else [])

    def _register(self, name: str, user_id: str, network: str, token: str, puppet_token: str) -> None:
        REGISTERED[user_id, network] = name
        if name == network and name not in self._servers_own:
            self._servers_own[name] = next(service for service in self._store.services_cache if service.id == name)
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
        return 200, {"bridges": self._bridges.bridges_of(user_id), "networks": self._bridges.networks, "moving": self._bridges.moving_of(user_id)}

    async def _async_render_POST(self, request):
        user_id = await _person(self._api, request)
        body = _body(request)
        if body.get("take") is True:
            return 200, self._bridges.take(user_id, _network(body))
        if body.get("taken") is True:
            return 200, self._bridges.taken(user_id, _network(body))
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
        if request.args.get(b"raw"):
            file = self._bridges.backup_file(name)
            await respond_with_file(self._api._hs, request, "application/octet-stream", str(file), file.stat().st_size)
            return None
        return 200, {"backup": base64.b64encode(content).decode()}


class MovingResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: OwnBridges):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges

    async def _async_render_GET(self, request):
        user_id = await _person(self._api, request)
        network = (request.args.get(b"network") or [b""])[0].decode()
        database = self._bridges.moving_database(user_id, network)
        await respond_with_file(self._api._hs, request, "application/gzip", str(database), database.stat().st_size)


class EncryptResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, bridges: OwnBridges):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._bridges = bridges

    async def _async_render_POST(self, request):
        user_id = await _person(self._api, request)
        return 200, {"left": await self._bridges.encrypt(user_id, _network(_body(request)))}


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
