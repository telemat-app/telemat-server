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
"""
import json
import logging
from typing import Any

from synapse.api.errors import AuthError, SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi
from synapse.types import UserID, create_requester


logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 50 * 1024 * 1024
# Keys of an event the bridge sets that Synapse fills in itself.
EVENT_KEYS = ("type", "content", "sender", "state_key")
# The bridges ignore the events which have their name here, as their own.
DOUBLE_PUPPET_KEY = "fi.mau.double_puppet_source"
BRIDGE_NAMES = {"messenger": "mautrix-facebook"}


class BatchSend:
    def __init__(self, config: dict, api: ModuleApi):
        api.register_web_resource(
            "/_synapse/client/telemat/batch_send",
            BatchSendResource(
                api,
                config.get("double_puppet_app_service", "doublepuppet"),
                {**BRIDGE_NAMES, **(config.get("bridge_names") or {})},
            ),
        )

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}


class BatchSendResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, double_puppet_id: str, bridge_names: dict[str, str]):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._double_puppet_id = double_puppet_id
        self._bridge_names = bridge_names
        hs = api._hs
        self._store = hs.get_datastores().main
        self._storage = hs.get_storage_controllers()
        self._creation = hs.get_event_creation_handler()
        self._event_auth = hs.get_event_auth_handler()
        self._receipts = hs.get_receipts_handler()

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

        forward = bool(body.get("forward")) or (
            bool(body.get("forward_if_no_messages")) and not await self._has_messages(room_id)
        )
        if forward:
            event_ids = await self._send_forward(room_id, senders, events)
        else:
            event_ids = await self._send_backward(room_id, senders, events)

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

    async def _send_forward(self, room_id: str, senders: dict, events: list[dict]) -> list[str]:
        ids: dict[str, str] = {}
        event_ids = []
        for raw in events:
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
            event_ids.append(event.event_id)
        return event_ids

    async def _send_backward(self, room_id: str, senders: dict, events: list[dict]) -> list[str]:
        state_ids = await self._storage.state.get_current_state_ids(room_id)
        create_id = state_ids.get(("m.room.create", ""))
        if create_id is None:
            raise SynapseError(404, "Unknown room", "M_NOT_FOUND")
        ids: dict[str, str] = {}
        event_ids = [""] * len(events)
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
                built.append((event, unpersisted))
                event_ids[i] = event.event_id
            # Stored newest first: each event stored as history goes before the ones stored earlier, so the oldest
            # ends first, and a later, older batch before this one.
            for event, unpersisted in reversed(built):
                context = await unpersisted.persist(event)
                await self._storage.persistence.persist_events([(event, context)], backfilled=True)
        return event_ids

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
