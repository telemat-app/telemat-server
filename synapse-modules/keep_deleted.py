"""
Synapse module: keeps deleted messages for the people who want it.

Synapse erases the content of a deleted message after `redaction_retention_period` (7 days). For the users who turned
on "Keep deleted messages" (`keep_deleted` in their `app.telemat.settings` account data), a copy is kept of messages
deleted in their chats, which only they can read, and delete for good. In the chat it still shows as deleted. Messages
that disappear by a chat's timer aren't kept.

- GET /_synapse/client/telemat/deleted: {"on": true, "has_copies": true}: whether deleted messages are kept for the user,
  and whether there are any, which may be from before it was turned off
- GET /_synapse/client/telemat/deleted?event_id=$…: {"event", "edit", "deleted_by", "deleted_at", "reason"}: the message
  as it was sent, and its last edit, if any, both as events, encrypted if they were. 404 if there's no copy.
- POST /_synapse/client/telemat/deleted_erase {"event_id": "$…"} or {"all": true}: deletes the user's copies.

homeserver.yaml:

    modules:
      - module: keep_deleted.KeepDeleted
        config:
          store_path: /data/telemat-deleted.sqlite
          default_users: ["@me:example.org"]  # on for them until they turn it off
"""

import json
import logging
import os
import sqlite3
import time

from synapse.api.errors import Codes, NotFoundError, SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.http.servlet import parse_json_object_from_request
from synapse.module_api import ModuleApi
from synapse.storage.databases.main.events_worker import EventRedactBehaviour
from synapse.visibility import filter_and_transform_events_for_client

logger = logging.getLogger("synapse.modules.keep_deleted")

SETTINGS = "app.telemat.settings"
TYPES = ("m.room.message", "m.room.encrypted", "m.sticker")
# What the bridges give as the reason when a chat's timer deletes a message.
DISAPPEARED = "Message disappeared"
SETTINGS_SECONDS = 30
CATCH_UP_BATCH = 200


class KeepDeleted:
    def __init__(self, config: dict, api: ModuleApi):
        self._api = api
        self._hs = api._hs
        self._store = api._hs.get_datastores().main
        self._storage = api._hs.get_storage_controllers()
        self._default_users = set(config.get("default_users") or [])
        self._wanting: set[str] = set()
        self._wanting_until = 0.0
        os.close(os.open(config["store_path"], os.O_CREAT | os.O_RDWR, 0o600))
        self._db = sqlite3.connect(config["store_path"], check_same_thread=False, isolation_level=None)
        self._db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS deleted (
                event_id TEXT PRIMARY KEY, room_id TEXT NOT NULL, event TEXT NOT NULL, edit TEXT,
                deleted_by TEXT NOT NULL, deleted_at INTEGER NOT NULL, reason TEXT
            );
            CREATE TABLE IF NOT EXISTS kept_for (
                user_id TEXT NOT NULL, event_id TEXT NOT NULL, PRIMARY KEY (user_id, event_id)
            );
            CREATE INDEX IF NOT EXISTS kept_for_event ON kept_for (event_id);
            -- Erased by the user, so not to be kept again while Synapse still has them.
            CREATE TABLE IF NOT EXISTS erased (
                user_id TEXT NOT NULL, event_id TEXT NOT NULL, PRIMARY KEY (user_id, event_id)
            );
            """
        )
        api.register_third_party_rules_callbacks(on_new_event=self._on_new_event)
        api.register_web_resource("/_synapse/client/telemat/deleted", DeletedResource(api, self))
        api.register_web_resource("/_synapse/client/telemat/deleted_erase", EraseResource(api, self))
        # What was deleted while the module wasn't there, and is still on the server.
        api.delayed_background_call(20_000, self._catch_up, desc="telemat_keep_deleted")

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}

    async def _on_new_event(self, event, _state) -> None:
        if event.type == "m.room.redaction":
            self._api.run_as_background_process("telemat_keep_deleted", self._keep_safely, event)

    async def _keep_safely(self, redaction) -> None:
        try:
            await self._keep(redaction)
        except Exception:
            logger.exception("Failed to keep what %s deleted", redaction.event_id)

    async def _keep(self, redaction) -> bool:
        event_id = redaction.redacts or redaction.content.get("redacts")
        reason = redaction.content.get("reason")
        if not event_id or reason == DISAPPEARED:
            return False
        users = await self._wanting_in(redaction.room_id)
        if not users:
            return False
        original = await self._store.get_event(
            event_id, redact_behaviour=EventRedactBehaviour.as_is, allow_none=True, check_room_id=redaction.room_id
        )
        # Without this the redaction isn't one the server applied: its sender may not delete the message.
        pruned = await self._store.get_event(event_id, allow_none=True)
        if not original or not pruned or not pruned.internal_metadata.is_redacted():
            return False
        if original.type not in TYPES or not original.content or _is_part_of_another(original):
            return False
        kept_for = []
        for user_id in users:
            if self._db.execute("SELECT 1 FROM erased WHERE user_id = ? AND event_id = ?", (user_id, event_id)).fetchone():
                continue
            # Only what they could read.
            if await filter_and_transform_events_for_client(self._storage, user_id, [pruned]):
                kept_for.append(user_id)
        if not kept_for:
            return False
        edit = await self._last_edit(original)
        self._db.execute("BEGIN")
        try:
            self._db.execute(
                "INSERT OR IGNORE INTO deleted VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    event_id,
                    original.room_id,
                    self._serialized(original),
                    edit and self._serialized(edit),
                    redaction.sender,
                    redaction.origin_server_ts,
                    reason if isinstance(reason, str) else None,
                ),
            )
            self._db.executemany("INSERT OR IGNORE INTO kept_for VALUES (?, ?)", [(u, event_id) for u in kept_for])
            self._db.execute("COMMIT")
        except Exception:
            self._db.execute("ROLLBACK")
            raise
        return True

    def _serialized(self, event) -> str:
        fields = ("type", "event_id", "room_id", "sender", "origin_server_ts", "content")
        full = event.get_dict()
        full["event_id"] = event.event_id
        full["room_id"] = event.room_id
        return json.dumps({field: full[field] for field in fields}, ensure_ascii=False)

    async def _last_edit(self, original):
        """Its last edit by its sender, the only one who can edit it."""

        def find(txn) -> list[str]:
            txn.execute(
                """
                SELECT r.event_id FROM event_relations AS r INNER JOIN events AS e USING (event_id)
                LEFT JOIN redactions AS red ON red.redacts = r.event_id
                WHERE r.relates_to_id = ? AND r.relation_type = 'm.replace' AND e.sender = ?
                    AND (red.redacts IS NULL OR NOT red.have_censored)
                ORDER BY e.origin_server_ts DESC, e.event_id DESC LIMIT 1
                """,
                (original.event_id, original.sender),
            )
            return [row[0] for row in txn]

        for event_id in await self._store.db_pool.runInteraction("telemat_last_edit", find):
            return await self._store.get_event(
                event_id, redact_behaviour=EventRedactBehaviour.as_is, allow_none=True
            )
        return None

    async def wanting(self) -> set[str]:
        """The users who want deleted messages kept."""
        if time.monotonic() > self._wanting_until:
            rows = await self._store.db_pool.simple_select_list(
                "account_data", {"account_data_type": SETTINGS}, ["user_id", "content"], desc="telemat_keep_deleted"
            )
            wanting = set(self._default_users)
            for user_id, content in rows:
                value = json.loads(content).get("keep_deleted")
                if value is True:
                    wanting.add(user_id)
                elif value is False:
                    wanting.discard(user_id)
            self._wanting, self._wanting_until = wanting, time.monotonic() + SETTINGS_SECONDS
        return self._wanting

    async def _wanting_in(self, room_id: str) -> list[str]:
        in_room = []
        for user_id in await self.wanting():
            membership, _ = await self._store.get_local_current_membership_for_user_in_room(user_id, room_id)
            if membership == "join":
                in_room.append(user_id)
        return in_room

    async def _catch_up(self) -> None:
        def find(txn) -> list[str]:
            txn.execute("SELECT event_id FROM redactions WHERE NOT have_censored ORDER BY received_ts")
            return [row[0] for row in txn]

        known = {row[0] for row in self._db.execute("SELECT event_id FROM deleted")}
        ids = await self._store.db_pool.runInteraction("telemat_deleted_catch_up", find)
        kept = 0
        for i in range(0, len(ids), CATCH_UP_BATCH):
            redactions = await self._store.get_events(ids[i : i + CATCH_UP_BATCH])
            for redaction in redactions.values():
                if (redaction.redacts or redaction.content.get("redacts")) in known:
                    continue
                try:
                    kept += await self._keep(redaction)
                except Exception:
                    logger.exception("Failed to keep what %s deleted", redaction.event_id)
        logger.info("Deleted messages kept that weren't yet: %d of %d", kept, len(ids))

    def get(self, user_id: str, event_id: str) -> dict:
        row = self._db.execute(
            """SELECT event, edit, deleted_by, deleted_at, reason FROM deleted INNER JOIN kept_for USING (event_id)
            WHERE user_id = ? AND event_id = ?""",
            (user_id, event_id),
        ).fetchone()
        if row is None:
            raise NotFoundError("No copy of this message was kept")
        event, edit, deleted_by, deleted_at, reason = row
        return {
            "event": json.loads(event),
            "edit": edit and json.loads(edit),
            "deleted_by": deleted_by,
            "deleted_at": deleted_at,
            "reason": reason,
        }

    def has_copies(self, user_id: str) -> bool:
        return self._db.execute("SELECT 1 FROM kept_for WHERE user_id = ? LIMIT 1", (user_id,)).fetchone() is not None

    def erase(self, user_id: str, event_id: str | None) -> int:
        """Deletes one of the user's copies, or all. Returns how many."""
        which, args = ("user_id = ?", [user_id]) if event_id is None else ("user_id = ? AND event_id = ?", [user_id, event_id])
        self._db.execute(f"INSERT OR IGNORE INTO erased SELECT user_id, event_id FROM kept_for WHERE {which}", args)
        cursor = self._db.execute(f"DELETE FROM kept_for WHERE {which}", args)
        self._db.execute("DELETE FROM deleted WHERE event_id NOT IN (SELECT event_id FROM kept_for)")
        return cursor.rowcount


def _is_part_of_another(event) -> bool:
    """Encrypted reactions and edits aren't messages of their own."""
    relation = event.content.get("m.relates_to")
    return isinstance(relation, dict) and relation.get("rel_type") in ("m.annotation", "m.replace")


class DeletedResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, kept: KeepDeleted):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._kept = kept

    async def _async_render_GET(self, request):
        event_id = (request.args.get(b"event_id") or [b""])[0].decode("utf-8", "replace")
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        if not event_id:
            return 200, {
                "on": user_id in await self._kept.wanting(),
                "has_copies": self._kept.has_copies(user_id),
            }
        return 200, self._kept.get(user_id, event_id)


class EraseResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, kept: KeepDeleted):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._kept = kept

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        body = parse_json_object_from_request(request)
        event_id = body.get("event_id")
        if body.get("all") is not True and not isinstance(event_id, str):
            raise SynapseError(400, "event_id or all is missing", Codes.MISSING_PARAM)
        erased = self._kept.erase(requester.user.to_string(), None if body.get("all") is True else event_id)
        return 200, {"erased": erased}
