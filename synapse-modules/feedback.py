"""Feature requests and bug reports from Telemat's "Send feedback", kept on the server and told to its admins.

- POST /_synapse/client/telemat/feedback {"kind": "bug" | "idea", "text", "app", "version"}: kept as a line of
  store_path (JSON lines), and posted by the sender user into the "Telemat reports" room, which is made on first use
  with the admins in it.

homeserver.yaml:
  modules:
    - module: feedback.Feedback
      config:
        sender: "@telemat:sevahul.com"      # a local user, e.g. made with MAS's admin API; it needs no password
        admins: ["@seva:sevahul.com"]       # local users, joined to the room
        store_path: /data/telemat-feedback.jsonl
"""
import json
import logging
import os
import time
from collections import defaultdict, deque

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.http.servlet import parse_json_object_from_request
from synapse.module_api import ModuleApi


logger = logging.getLogger(__name__)

KINDS = {"bug": "🐞 Bug", "idea": "💡 Idea"}
MAX_TEXT = 5000
# Per user: at most this many reports an hour.
HOURLY_LIMIT = 10


class Feedback:
    def __init__(self, config: dict, api: ModuleApi):
        api.register_web_resource("/_synapse/client/telemat/feedback", FeedbackResource(api, config))

    @staticmethod
    def parse_config(config: dict) -> dict:
        for key in ("sender", "admins", "store_path"):
            if not config.get(key):
                raise Exception(f"feedback: {key} is missing")
        return config


class FeedbackResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, config: dict):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._sender = config["sender"]
        self._admins = list(config["admins"])
        self._store_path = config["store_path"]
        # The room's ID, kept next to the reports so it outlives restarts.
        self._room_path = self._store_path + ".room"
        self._recent: dict[str, deque] = defaultdict(deque)

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        body = parse_json_object_from_request(request)
        kind = body.get("kind")
        text = body.get("text")
        if kind not in KINDS or not isinstance(text, str) or not text.strip():
            raise SynapseError(400, "kind (bug or idea) and text are needed", "M_INVALID_PARAM")
        if len(text) > MAX_TEXT:
            raise SynapseError(400, f"The text can be at most {MAX_TEXT} characters", "M_TOO_LARGE")
        self._ratelimit(user_id)

        report = {
            "ts": int(time.time() * 1000),
            "user_id": user_id,
            "kind": kind,
            "text": text.strip(),
            "app": str(body.get("app", ""))[:40],
            "version": str(body.get("version", ""))[:80],
            "user_agent": (request.getHeader("User-Agent") or "")[:300],
        }
        with open(self._store_path, "a") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")

        # Kept either way: the room is only where the admins hear of it.
        try:
            await self._post(report)
        except Exception:
            logger.exception("Couldn't post feedback from %s to the reports room", user_id)
        return 200, {}

    def _ratelimit(self, user_id: str) -> None:
        now = time.time()
        recent = self._recent[user_id]
        while recent and recent[0] < now - 3600:
            recent.popleft()
        if len(recent) >= HOURLY_LIMIT:
            raise SynapseError(429, "Too many reports for now, try again later", "M_LIMIT_EXCEEDED")
        recent.append(now)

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
                "name": "Telemat reports",
                "topic": "Bug reports and ideas sent from Telemat",
                "invite": self._admins,
                "power_level_content_override": {"users": {self._sender: 100, **{a: 100 for a in self._admins}}},
            },
            ratelimit=False,
            creator_join_profile={"displayname": "Telemat"},
        )
        for admin in self._admins:
            await self._api.update_room_membership(admin, admin, room_id, "join")
        with open(self._room_path, "w") as f:
            f.write(room_id)
        return room_id

    async def _post(self, report: dict) -> None:
        room_id = await self._room()
        app = " ".join(part for part in (report["app"], report["version"]) if part)
        title = f"{KINDS[report['kind']]} from {report['user_id']}" + (f" ({app})" if app else "")
        await self._api.create_and_send_event_into_room(
            {
                "type": "m.room.message",
                "room_id": room_id,
                "sender": self._sender,
                "content": {
                    "msgtype": "m.text",
                    "body": f"{title}\n\n{report['text']}",
                    "format": "org.matrix.custom.html",
                    "formatted_body": f"<b>{_escape(title)}</b><br><br>{_escape(report['text']).replace(chr(10), '<br>')}",
                },
            }
        )


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
