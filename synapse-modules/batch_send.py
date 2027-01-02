"""Batch sending for the bridges: older messages put before a chat's history, like Beeper's homeserver does.

The bridges (mautrix bridgev2) can backfill a chat backwards, with messages older than the ones they already bridged,
only through Beeper's batch send API, which Synapse doesn't have. This module serves the same API at a path a module
can have, and the bridges' mautrix-go (telemat-app forks) use it when it answers:

- GET /_synapse/client/telemat/batch_send: {"supported": true}, for the bridge to find out.
- POST /_synapse/client/telemat/batch_send?room_id=...: the body and response of
  /_matrix/client/unstable/com.beeper.backfill/rooms/{roomId}/batch_send. Only for an app service, as its users.

A forward batch is sent as the bridge would send the messages one by one. A backward batch is stored as history, the
way Synapse stores what it backfills over federation: right after the room's creation, so before the chat's existing
events when paginating back, authorised by the chat's current state (the senders are members now), not sent down /sync
and without notifications.

The bridge names the events of a batch itself (deterministic event IDs), and replies and reactions within the batch
point to those names; Synapse's event IDs are hashes it can't choose, so the names are translated to the real IDs,
which the response gives back for the bridge to keep.

Your own messages come through double puppeting: a sender the app service doesn't have is allowed when the double
puppeting app service has it (every bridge holds its token anyway), and the event is sent as that app service's.
These events get the bridge's double puppeting mark, as the ones it sends one by one have: without it, the bridge
takes them for messages just written in a Matrix app and sends the whole history to the other person again.

A bridge that doesn't get an answer in time asks again for the same batch. So a batch whose bridge is gone is stopped,
and the names of the events already sent are kept, so they aren't sent twice; and only a few batches are sent at once,
for the server to have time for people.

homeserver.yaml:
  modules:
    - module: batch_send.BatchSend
      config:
        # The ID of the double puppeting app service's registration, "doublepuppet" by default.
        double_puppet_app_service: doublepuppet
        # The bridges' own names, which they mark their events with, by the ID of their registration; mautrix-<ID> for
        # those not listed.
        bridge_names:
          messenger: mautrix-facebook
        # Where the names of the events sent are kept, next to Synapse's own data by default.
        store_path: /data/batch_send.db
        # How many batches are sent at once.
        concurrency: 2
"""
import json
import logging
import sqlite3
import time
from typing import Any

from synapse.api.errors import AuthError, SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi
from synapse.types import UserID, create_requester
from synapse.util.async_helpers import Linearizer


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 50 * 1024 * 1024
# Keys of an event the bridge sets that Synapse fills in itself.
EVENT_KEYS = ("type", "content", "sender", "state_key")
# The bridges ignore the events which have their name here, as their own.
DOUBLE_PUPPET_KEY = "fi.mau.double_puppet_source"
BRIDGE_NAMES = {"messenger": "mautrix-facebook"}
# Older messages than this don't notify.
QUIET_AFTER_SECONDS = 24 * 3600
# A batch is asked for again within minutes, or when the bridge starts again.
KEEP_NAMES_SECONDS = 30 * 24 * 3600


class SentNames:
    """The events sent for each name the bridges gave them."""

    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.executescript(
            """
            PRAGMA journal_mode = WAL;
            PRAGMA synchronous = NORMAL;
            CREATE TABLE IF NOT EXISTS sent (
                room_id TEXT NOT NULL, name TEXT NOT NULL, event_id TEXT NOT NULL, sent_at INTEGER NOT NULL,
                PRIMARY KEY (room_id, name)
            ) WITHOUT ROWID;
            """
        )
        self._db.execute("DELETE FROM sent WHERE sent_at < ?", (int(time.time()) - KEEP_NAMES_SECONDS,))

    def get(self, room_id: str, names: list[str]) -> dict[str, str]:
        found = {}
        for i in range(0, len(names), 500):
            some = names[i : i + 500]
            marks = ",".join("?" * len(some))
            found.update(
                self._db.execute(f"SELECT name, event_id FROM sent WHERE room_id = ? AND name IN ({marks})", (room_id, *some))
            )
        return found

    def add(self, room_id: str, name: str, event_id: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO sent VALUES (?, ?, ?, ?)", (room_id, name, event_id, int(time.time())))


class BridgeGone(Exception):
    """Nobody waits for the batch's answer anymore."""


class BatchSend:
    def __init__(self, config: dict, api: ModuleApi):
        self._keep_old_messages_quiet(api)
        api.register_web_resource(
            "/_synapse/client/telemat/batch_send",
            BatchSendResource(
                api,
                config.get("double_puppet_app_service", "doublepuppet"),
                {**BRIDGE_NAMES, **(config.get("bridge_names") or {})},
                SentNames(config.get("store_path", "/data/batch_send.db")),
                int(config.get("concurrency", 2)),
            ),
        )

    @staticmethod
    def _keep_old_messages_quiet(api: ModuleApi) -> None:
        """Nobody is notified about messages from days ago, which a bridge brings in by the thousand, nor are they unread."""
        evaluator = api._hs.get_bulk_push_rule_evaluator()
        evaluate = evaluator.action_for_events_by_user

        async def evaluate_recent(events_and_context):
            since = (time.time() - QUIET_AFTER_SECONDS) * 1000
            recent = [pair for pair in events_and_context if pair[0].is_state() or pair[0].origin_server_ts > since]
            if recent:
                await evaluate(recent)

        evaluator.action_for_events_by_user = evaluate_recent

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}


class BatchSendResource(DirectServeJsonResource):
    def __init__(
        self, api: ModuleApi, double_puppet_id: str, bridge_names: dict[str, str], sent: SentNames, concurrency: int
    ):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._double_puppet_id = double_puppet_id
        self._bridge_names = bridge_names
        self._sent = sent
        hs = api._hs
        self._queue = Linearizer(name="telemat_batch_send", clock=hs.get_clock(), max_count=concurrency)
        self._store = hs.get_datastores().main
        self._storage = hs.get_storage_controllers()
        self._creation = hs.get_event_creation_handler()
        self._event_auth = hs.get_event_auth_handler()
        self._receipts = hs.get_receipts_handler()
        self._members = hs.get_room_member_handler()

    async def _async_render_GET(self, request):
        return 200, {"supported": True}

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        app_service = (
            self._store.get_app_service_by_id(requester.app_service_id) if requester.app_service_id else None
        )
        if app_service is None:
            raise AuthError(403, "Only app services can batch send")
        room_id = (request.args.get(b"room_id") or [b""])[0].decode()
        if not room_id.startswith("!"):
            raise SynapseError(400, "room_id is missing", "M_MISSING_PARAM")
        try:
            body = json.loads(request.content.read(MAX_BODY_BYTES))
        except ValueError:
            raise SynapseError(400, "The body isn't JSON", "M_NOT_JSON")
        events = body.get("events") or []
        double_puppet = self._store.get_app_service_by_id(self._double_puppet_id)
        senders = {}
        for event in events:
            sender = event.get("sender", "")
            if app_service.is_interested_in_user(sender):
                senders[sender] = app_service
            elif double_puppet is not None and double_puppet.is_interested_in_user(sender):
                senders[sender] = double_puppet
                event["content"] = {
                    **(event.get("content") or {}),
                    DOUBLE_PUPPET_KEY: self._bridge_names.get(app_service.id, f"mautrix-{app_service.id}"),
                }
            else:
                raise AuthError(403, f"{sender} isn't a user of the app service")

        try:
            async with self._queue.queue("all"):
                # It may have waited for long.
                _check_there(request)
                names = [raw["event_id"] for raw in events if raw.get("event_id")]
                sent = self._sent.get(room_id, names)
                if names and not sent:
                    sent = await self._find_sent(room_id, events)
                forward = bool(body.get("forward")) or (
                    # Those sent for the same batch before don't count.
                    bool(body.get("forward_if_no_messages")) and (bool(sent) or not await self._has_messages(room_id))
                )
                send = self._send_forward if forward else self._send_backward
                guests = await self._let_in(room_id, app_service, [
                    raw["sender"] for raw in events
                    if raw.get("event_id") not in sent and senders[raw["sender"]] is app_service
                ])
                closed = await self._open(room_id, app_service, [raw for raw in events if raw.get("event_id") not in sent])
                try:
                    event_ids = await send(request, room_id, senders, events, sent)
                finally:
                    if closed is not None:
                        await self._set_power_levels(closed[0], app_service, room_id, closed[1])
                    for user_id in guests:
                        await self._set_membership(user_id, user_id, app_service, room_id, "leave")
        except BridgeGone:
            logger.info("Stopped a batch to %s, as its bridge is gone", room_id)
            return 499, {"errcode": "M_UNKNOWN", "error": "The client is gone"}

        mark_read_by = body.get("mark_read_by")
        last = next((event_id for event_id in reversed(event_ids) if event_id), None)
        if forward and mark_read_by and last:
            await self._receipts.received_client_receipt(
                room_id, "m.read", UserID.from_string(mark_read_by), last, None
            )
        logger.info("Batch sent %d of %d events to %s (%s)", sum(1 for e in event_ids if e), len(events), room_id,
                    "forward" if forward else "backward")
        return 200, {"event_ids": event_ids}

    async def _has_messages(self, room_id: str) -> bool:
        def has_messages(txn) -> bool:
            txn.execute(
                "SELECT 1 FROM events WHERE room_id = ? AND type IN ('m.room.message', 'm.room.encrypted') LIMIT 1",
                (room_id,),
            )
            return txn.fetchone() is not None

        return await self._store.db_pool.runInteraction("batch_send_has_messages", has_messages)

    async def _let_in(self, room_id: str, app_service, user_ids: list[str]) -> list[str]:
        """Joins those who wrote in the group and have left it since, for their messages to be taken."""
        members = await self._store.get_users_in_room(room_id)
        outside = [user_id for user_id in dict.fromkeys(user_ids) if user_id not in members]
        if not outside:
            return []
        # The bridge's bot, which made the room.
        create = await self._storage.state.get_current_state_event(room_id, "m.room.create", "")
        bot = create.sender if create else ""
        if not app_service.is_interested_in_user(bot):
            return []
        joined = []
        for user_id in outside:
            try:
                await self._set_membership(bot, user_id, app_service, room_id, "invite")
                await self._set_membership(user_id, user_id, app_service, room_id, "join")
                joined.append(user_id)
            except SynapseError as e:
                logger.warning("Couldn't let %s in to %s: %s", user_id, room_id, e)
        return joined

    async def _open(self, room_id: str, app_service, events: list[dict]) -> tuple[str, dict] | None:
        """Lets everybody write, where only admins may now, for what the others wrote before to be taken. Returns the
        bridge's bot and the power levels to go back to, or None when nothing had to change."""
        event = await self._storage.state.get_current_state_event(room_id, "m.room.power_levels", "")
        create = await self._storage.state.get_current_state_event(room_id, "m.room.create", "")
        if event is None or create is None or not app_service.is_interested_in_user(create.sender):
            return None
        levels = json.loads(json.dumps(dict(event.content), default=dict))
        users = levels.get("users") or {}
        per_type = levels.get("events") or {}
        lowest = min((users.get(raw["sender"], levels.get("users_default", 0)) for raw in events), default=0)
        needed = {
            raw["type"]: per_type.get(raw["type"], levels.get("events_default", 0)) for raw in events if "state_key" not in raw
        }
        too_high = [event_type for event_type, level in needed.items() if level > lowest]
        if not too_high or users.get(create.sender, 0) < per_type.get("m.room.power_levels", levels.get("state_default", 50)):
            return None
        opened = {**levels, "events": {**per_type, **{event_type: lowest for event_type in too_high}}}
        await self._set_power_levels(create.sender, app_service, room_id, opened)
        return create.sender, levels

    async def _set_power_levels(self, bot: str, app_service, room_id: str, content: dict) -> None:
        await self._creation.create_and_send_nonmember_event(
            create_requester(bot, app_service=app_service),
            {"type": "m.room.power_levels", "state_key": "", "room_id": room_id, "sender": bot, "content": content},
            ratelimit=False,
        )

    async def _set_membership(self, by: str, user_id: str, app_service, room_id: str, membership: str) -> None:
        await self._members.update_membership(
            create_requester(by, app_service=app_service), UserID.from_string(user_id), room_id, membership, ratelimit=False
        )

    async def _find_sent(self, room_id: str, events: list[dict]) -> dict[str, str]:
        """The messages of a batch that are in the room already, from before their names were kept, by who sent what when."""

        def key(sender: str, ts: Any, event_type: str, content: dict) -> tuple:
            return sender, ts, event_type, content.get("msgtype"), content.get("body"), content.get("filename")

        def find(txn) -> list[tuple]:
            txn.execute(
                "SELECT e.event_id, e.sender, e.origin_server_ts, e.type, j.json FROM events e"
                " JOIN event_json j USING (event_id)"
                " WHERE e.room_id = ? AND e.type IN ('m.room.message', 'm.sticker') ORDER BY e.stream_ordering",
                (room_id,),
            )
            return txn.fetchall()

        found: dict[tuple, list[str]] = {}
        for event_id, sender, ts, event_type, event_json in await self._store.db_pool.runInteraction("batch_send_find", find):
            found.setdefault(key(sender, ts, event_type, json.loads(event_json)["content"]), []).append(event_id)
        sent = {}
        for raw in events:
            same = found.get(key(raw["sender"], raw.get("origin_server_ts"), raw["type"], raw.get("content") or {}))
            if same and raw.get("event_id"):
                sent[raw["event_id"]] = same.pop(0)
                self._sent.add(room_id, raw["event_id"], sent[raw["event_id"]])
        if sent:
            logger.info("Found %d of %d events of a batch in %s already", len(sent), len(events), room_id)
        return sent

    async def _send_forward(
        self, request, room_id: str, senders: dict, events: list[dict], sent: dict[str, str]
    ) -> list[str]:
        ids = dict(sent)
        event_ids = []
        for raw in events:
            if raw.get("event_id") in sent:
                event_ids.append(sent[raw["event_id"]])
                continue
            _check_there(request)
            event_dict = self._event_dict(room_id, raw, ids)
            try:
                event, _ = await self._creation.create_and_send_nonmember_event(
                    create_requester(raw["sender"], app_service=senders[raw["sender"]]), event_dict, ratelimit=False
                )
            except SynapseError as e:
                logger.warning("Skipped a forward batch event of %s in %s: %s", raw.get("sender"), room_id, e)
                event_ids.append("")
                continue
            self._remember(ids, raw, event.event_id)
            self._keep(room_id, raw, event.event_id)
            event_ids.append(event.event_id)
        return event_ids

    async def _send_backward(
        self, request, room_id: str, senders: dict, events: list[dict], sent: dict[str, str]
    ) -> list[str]:
        state_ids = await self._storage.state.get_current_state_ids(room_id)
        create_id = state_ids.get(("m.room.create", ""))
        if create_id is None:
            raise SynapseError(404, "Unknown room", "M_NOT_FOUND")
        ids = dict(sent)
        event_ids = [sent.get(raw.get("event_id"), "") for raw in events]
        # Synapse only takes a reaction, an edit or a redaction once what it points to is stored: those pointing to an
        # event of the batch come in a second pass, after the rest is stored.
        names = {raw["event_id"] for raw in events if raw.get("event_id")}
        later = [i for i, raw in enumerate(events) if _target(raw) in names]
        first = [i for i in range(len(events)) if i not in set(later)]
        for indices in (first, later):
            built = []
            # Built oldest first, so replies and reactions find the real IDs of what they point to.
            for i in indices:
                raw = events[i]
                if event_ids[i]:
                    continue
                _check_there(request)
                if "state_key" in raw:
                    logger.info("Skipped a state event in a backward batch in %s", room_id)
                    continue
                try:
                    event, unpersisted = await self._creation.create_event(
                        create_requester(raw["sender"], app_service=senders[raw["sender"]]),
                        self._event_dict(room_id, raw, ids),
                        # Right after the room's creation, with its current state: before every event the room has.
                        prev_event_ids=[create_id],
                        state_event_ids=list(state_ids.values()),
                        require_consent=False,
                    )
                    await self._event_auth.check_auth_rules_from_context(event)
                except (SynapseError, AuthError) as e:
                    logger.warning("Skipped a backward batch event of %s in %s: %s", raw.get("sender"), room_id, e)
                    continue
                self._remember(ids, raw, event.event_id)
                built.append((raw, event, unpersisted))
                event_ids[i] = event.event_id
            # Stored newest first: each event stored as history goes before the ones stored earlier, so the oldest
            # ends first, and a later, older batch before this one.
            for raw, event, unpersisted in reversed(built):
                context = await unpersisted.persist(event)
                await self._storage.persistence.persist_events([(event, context)], backfilled=True)
                self._keep(room_id, raw, event.event_id)
        return event_ids

    def _keep(self, room_id: str, raw: dict, event_id: str) -> None:
        if raw.get("event_id"):
            self._sent.add(room_id, raw["event_id"], event_id)

    @staticmethod
    def _remember(ids: dict[str, str], raw: dict, event_id: str) -> None:
        if raw.get("event_id"):
            ids[raw["event_id"]] = event_id

    @staticmethod
    def _event_dict(room_id: str, raw: dict, ids: dict[str, str]) -> dict[str, Any]:
        event_dict = {key: raw[key] for key in EVENT_KEYS if key in raw}
        event_dict["room_id"] = room_id
        event_dict["content"] = _translate(event_dict.get("content") or {}, ids)
        if raw.get("origin_server_ts"):
            event_dict["origin_server_ts"] = int(raw["origin_server_ts"])
        if raw.get("redacts"):
            event_dict["redacts"] = ids.get(raw["redacts"], raw["redacts"])
        return event_dict


def _check_there(request) -> None:
    if getattr(request, "_disconnected", False):
        raise BridgeGone()


def _target(raw: dict) -> str | None:
    """The event a reaction, an edit, a thread reply or a redaction points to."""
    content = raw.get("content") or {}
    relates_to = content.get("m.relates_to") or {}
    return relates_to.get("event_id") or raw.get("redacts") or content.get("redacts")


def _translate(value: Any, ids: dict[str, str]) -> Any:
    """The content with the bridge's names of the batch's events replaced by their real IDs, wherever they appear."""
    if isinstance(value, dict):
        return {key: _translate(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        return [_translate(item, ids) for item in value]
    if isinstance(value, str):
        return ids.get(value, value)
    return value
