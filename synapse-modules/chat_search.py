"""Search in one chat for the apps, like Telegram's: by category (photos and videos, files, links, music, voice
messages), by words, from a date back.

Synapse's own search finds English words only and no media, and its message filters can't tell a voice message from a
file, nor see the photos inside a gallery or the links in a text.

- GET /_synapse/client/telemat/search: {"supported": true}, for the apps to find out.
- GET /_synapse/client/telemat/search?room_id=...: the chat's messages, newest first, for someone who's in it.
  - kind: text (the default: any message), media (photos and videos), video, file, link, music or voice (voice
    messages and round videos).
  - q: words the message has to have, all of them, in any order and as any part of a word.
  - before: only messages sent before this time, in ms since the epoch.
  - from: the "end" of the previous response, for the ones after it.
  - limit: 50 by default, 100 at most.
  Response: {"events": [...], "end": "...", "senders": {"@id": {"displayname", "avatar_url"}}}, without "end" when
  there are no more. An edited message comes with its latest content.

What was sent encrypted isn't searched: the apps do that themselves, with the same rules.

homeserver.yaml:
  modules:
    - module: chat_search.ChatSearch
      config: {}
"""
import json
import logging
import re

from synapse.api.errors import AuthError, SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi
from synapse.visibility import filter_and_transform_events_for_client


logger = logging.getLogger(__name__)

KINDS = ("text", "media", "video", "file", "link", "music", "voice")
MAX_LIMIT = 100
# How many messages are read from the database at once.
BATCH = 3000
GALLERY_TYPES = ("dm.filament.gallery", "m.gallery")
LINK = re.compile(r"(?:https?://|\bwww\.)[^\s<>\"']+", re.IGNORECASE)
HREF = re.compile(r"<a\s[^>]*href=[\"'](https?://[^\"']+)", re.IGNORECASE)
# Mentions of people and chats, not links someone sent.
MENTION = re.compile(r"https?://matrix\.to/#/", re.IGNORECASE)


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _body(content: dict) -> str:
    """The message's text, without the quote older clients put before a reply."""
    body = _text(content.get("body"))
    if body.startswith("> ") and _dict(content.get("m.relates_to")).get("m.in_reply_to"):
        lines = body.split("\n")
        while lines and lines[0].startswith("> "):
            lines.pop(0)
        body = "\n".join(lines).lstrip("\n")
    return body


def has_link(content: dict) -> bool:
    html = re.sub(r"<mx-reply>.*?</mx-reply>", "", _text(content.get("formatted_body")), flags=re.DOTALL)
    links = LINK.findall(_body(content)) + HREF.findall(html)
    return any(not MENTION.match(link) for link in links)


def item_kinds(content: dict) -> set[str]:
    """The categories of a message, or of one item of a gallery, by its attachment."""
    msgtype = content.get("msgtype") or content.get("itemtype")
    info = _dict(content.get("info"))
    if msgtype == "m.image":
        return {"media"}
    if msgtype == "m.video":
        if content.get("org.interferolog.circle") is True or info.get("fi.mau.telegram.round_message") is True:
            return {"voice"}
        if info.get("fi.mau.gif") or info.get("fi.mau.loop") or content.get("fi.mau.gif"):
            return {"media"}
        return {"media", "video"}
    if msgtype == "m.audio":
        voice = "org.matrix.msc3245.voice" in content or "org.matrix.msc3245.voice.v2" in content
        return {"voice"} if voice or "m.voice" in content else {"music"}
    if msgtype == "m.file":
        return {"file"}
    return set()


def kinds(content: dict) -> set[str]:
    msgtype = content.get("msgtype")
    if not isinstance(msgtype, str):
        return set()
    found = {"text"}
    if msgtype in GALLERY_TYPES:
        items = content.get("itemtypes")
        for item in items if isinstance(items, list) else []:
            found |= item_kinds(_dict(item))
    else:
        found |= item_kinds(content)
    if has_link(content):
        found.add("link")
    return found


def searched_text(content: dict) -> str:
    parts = [_body(content), _text(content.get("filename"))]
    if content.get("msgtype") in GALLERY_TYPES and isinstance(content.get("itemtypes"), list):
        for item in content["itemtypes"]:
            parts += [_text(_dict(item).get("body")), _text(_dict(item).get("filename"))]
    # A link written as a word of the text is found by its address too.
    parts += HREF.findall(_text(content.get("formatted_body")))
    return "\n".join(parts).casefold()


def matches(content: dict, kind: str, words: list[str]) -> bool:
    if kind not in kinds(content):
        return False
    if not words:
        return True
    text = searched_text(content)
    return all(word in text for word in words)


class ChatSearch:
    def __init__(self, config: dict, api: ModuleApi):
        api.register_web_resource("/_synapse/client/telemat/search", ChatSearchResource(api))

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}


class ChatSearchResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        hs = api._hs
        self._store = hs.get_datastores().main
        self._storage = hs.get_storage_controllers()

    async def _async_render_GET(self, request):
        def arg(name: str) -> str:
            return (request.args.get(name.encode()) or [b""])[0].decode("utf-8", "replace")

        room_id = arg("room_id")
        if not room_id:
            return 200, {"supported": True}
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        membership, _ = await self._store.get_local_current_membership_for_user_in_room(user_id, room_id)
        if membership != "join":
            raise AuthError(403, "You aren't in this room")
        kind = arg("kind") or "text"
        if kind not in KINDS:
            raise SynapseError(400, "Unknown kind", "M_INVALID_PARAM")
        words = arg("q").casefold().split()
        try:
            limit = max(1, min(int(arg("limit") or 50), MAX_LIMIT))
            # The place in the chat to go on from: a message's time, and its ID, for those sent at the same time.
            if arg("from"):
                ts, _, event_id = arg("from").partition("_")
                position = (int(ts), event_id)
            else:
                position = (int(arg("before") or 2**62), "")
        except ValueError:
            raise SynapseError(400, "Not a number", "M_INVALID_PARAM")

        events: list[dict] = []
        end: tuple[int, str] | None = position
        while end is not None and len(events) < limit:
            found, end = await self._store.db_pool.runInteraction(
                "telemat_chat_search", self._scan, room_id, kind, words, end, limit - len(events)
            )
            events += await self._visible(user_id, found)

        response = {"events": events, "senders": await self._senders(room_id, {e["sender"] for e in events})}
        if end is not None:
            response["end"] = f"{end[0]}_{end[1]}"
        return 200, response

    @staticmethod
    def _scan(txn, room_id: str, kind: str, words: list[str], position: tuple[int, str], limit: int):
        """The next matching messages, as (event ID, the content it was edited to), and where to go on from; None at
        the chat's start."""
        conditions, args = "", [room_id, position[0], position[0], position[1]]
        if kind in ("media", "video", "file", "music", "voice"):
            # Edits don't change what is attached, so the others needn't be read.
            conditions = "AND (e.contains_url OR ej.json LIKE ? OR ej.json LIKE ?)"
            args += [f"%{gallery}%" for gallery in GALLERY_TYPES]
        txn.execute(
            f"""
            SELECT e.event_id, e.origin_server_ts, e.sender, ej.json
            FROM events AS e INNER JOIN event_json AS ej USING (event_id)
            WHERE e.room_id = ? AND e.origin_server_ts <= ? AND (e.origin_server_ts < ? OR e.event_id < ?)
                AND e.type = 'm.room.message' AND NOT e.outlier AND e.rejection_reason IS NULL {conditions}
            ORDER BY e.origin_server_ts DESC, e.event_id DESC
            LIMIT {BATCH}
            """,
            args,
        )
        rows = txn.fetchall()
        # The latest edit of each message, by its sender: the only one who can edit it.
        edits: dict[str, dict] = {}
        ids = [row[0] for row in rows]
        senders = {row[0]: row[2] for row in rows}
        for i in range(0, len(ids), 500):
            some = ids[i : i + 500]
            txn.execute(
                f"""
                SELECT r.relates_to_id, e.sender, ej.json
                FROM event_relations AS r
                INNER JOIN events AS e USING (event_id) INNER JOIN event_json AS ej USING (event_id)
                LEFT JOIN redactions AS red ON red.redacts = r.event_id
                WHERE r.relation_type = 'm.replace' AND red.redacts IS NULL
                    AND r.relates_to_id IN ({",".join("?" * len(some))})
                ORDER BY e.origin_server_ts, e.event_id
                """,
                some,
            )
            for target, sender, raw in txn.fetchall():
                if sender == senders[target]:
                    new_content = _dict(json.loads(raw).get("content")).get("m.new_content")
                    if isinstance(new_content, dict):
                        edits[target] = new_content
        found: list[tuple[str, dict | None]] = []
        for event_id, ts, _, raw in rows:
            content = _dict(json.loads(raw).get("content"))
            if _dict(content.get("m.relates_to")).get("rel_type") == "m.replace":
                continue
            if matches(edits.get(event_id, content), kind, words):
                found.append((event_id, edits.get(event_id)))
                if len(found) == limit:
                    return found, (ts, event_id)
        if len(rows) < BATCH:
            return found, None
        return found, (rows[-1][1], rows[-1][0])

    async def _visible(self, user_id: str, found: list[tuple[str, dict | None]]) -> list[dict]:
        """The events the user may see: not from before they joined, where the chat keeps that from them, nor deleted."""
        stored = await self._store.get_events_as_list([event_id for event_id, _ in found])
        filtered = await filter_and_transform_events_for_client(self._storage, user_id, stored)
        visible = {item.event.event_id: item.event for item in filtered}
        result = []
        for event_id, edited in found:
            event = visible.get(event_id)
            if event is None or event.internal_metadata.is_redacted():
                continue
            content = dict(event.content)
            if edited is not None:
                relates_to = content.get("m.relates_to")
                content = {**edited, **({"m.relates_to": relates_to} if relates_to else {})}
            result.append({
                "event_id": event.event_id,
                "room_id": event.room_id,
                "type": event.type,
                "sender": event.sender,
                "origin_server_ts": event.origin_server_ts,
                "content": content,
            })
        return result

    async def _senders(self, room_id: str, user_ids: set[str]) -> dict[str, dict]:
        if not user_ids:
            return {}
        state = await self._api.get_room_state(room_id, [("m.room.member", user_id) for user_id in user_ids])
        return {
            user_id: {key: event.content[key] for key in ("displayname", "avatar_url") if event.content.get(key)}
            for (_, user_id), event in state.items()
        }
