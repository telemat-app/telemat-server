"""App services next to Synapse, reached through the homeserver's own address.

- /_synapse/client/stt/transcribe: speech-to-text for voice and video messages (whisper-stt). Needs a logged-in user.
  With an X-Event-Id header, or ?event_id= from browsers (Synapse's CORS doesn't allow them the header), the text is cached for the event, and a cached text is returned without transcribing;
  not for encrypted events: the server keeps no text of what was sent encrypted (the audio is only held while
  Whisper works on it).
- /_synapse/client/stt/transcript?event_id=...: the cached text of a voice message, 404 when there is none (yet), for
  users in the event's room.
  Voice and video messages in unencrypted rooms are transcribed as they arrive, newest first, so clients find the text
  ready; encrypted ones only when a client sends them to /transcribe.
- /_synapse/client/seva/whatsapp/missing-media (GET) and /local-media (POST): the WhatsApp bridge's list of media it
  couldn't bridge, and the replacement of one with the copy the user's phone still has (provisioning API of the bridge,
  called with the user's own token).
- /_synapse/client/rageshake/submit: bug reports from the app (rageshake server). Open, like any rageshake server:
  the app sends reports before or without a login too.

homeserver.yaml:
  modules:
    - module: stt_proxy.SttProxy
      config:
        url: http://whisper-stt:8000/transcribe
        rageshake_url: http://rageshake:9110/api/submit
        whatsapp_provisioning_url: http://mautrix-whatsapp:29318/_matrix/provision/v3/seva
        # For transcribing without a user's token: the same as STT_SECRET of whisper-stt.
        secret: ...
        cache_path: /data/stt_cache.sqlite
        media_store_path: /data/media_store
"""
import heapq
import json
import logging
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from synapse.http.server import DirectServeJsonResource
from synapse.module_api import ModuleApi

from own_threads import run_apart


logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 25 * 1024 * 1024


class TranscriptCache:
    """The texts of voice messages by event ID, in a SQLite file next to the homeserver's data."""

    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS transcript (event_id TEXT PRIMARY KEY, text TEXT NOT NULL,"
                             " language TEXT, created INTEGER NOT NULL)")
            self._db.commit()

    def get(self, event_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT text, language FROM transcript WHERE event_id=?", (event_id,)).fetchone()
        return {"text": row[0], "language": row[1]} if row else None

    def delete(self, event_ids: list[str]) -> None:
        with self._lock:
            self._db.executemany("DELETE FROM transcript WHERE event_id=?", [(e,) for e in event_ids])
            self._db.commit()

    def event_ids(self) -> list[str]:
        with self._lock:
            return [row[0] for row in self._db.execute("SELECT event_id FROM transcript")]

    def put(self, event_id: str, result: dict) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO transcript VALUES (?, ?, ?, ?)",
                             (event_id, result.get("text", ""), result.get("language"), int(time.time())))
            self._db.commit()


# Telemat's settings, which follow the account: the languages its voice messages are in, e.g.
# {"transcription_languages": ["uk", "en"], "transcription_excluded": ["ru"]}.
SETTINGS_TYPE = "app.telemat.settings"


async def _language_headers(api: ModuleApi, user_ids) -> dict:
    """The languages to transcribe in for these users: those of the first with a choice. The bridges' users have none."""
    for user_id in user_ids:
        try:
            content = await api.account_data_manager.get_global(user_id, SETTINGS_TYPE)
        except Exception:
            continue
        if not content:
            continue
        def joined(key):
            value = content.get(key)
            return ",".join(c for c in value if isinstance(c, str)) if isinstance(value, list) else ""
        headers = {"X-Stt-Languages": joined("transcription_languages"), "X-Stt-Exclude": joined("transcription_excluded")}
        if any(headers.values()):
            return {k: v for k, v in headers.items() if v}
    return {}


class AutoTranscriber:
    """Transcribes voice and video messages as they arrive, one at a time and the newest first, from the media store."""

    def __init__(self, api: ModuleApi, cache: TranscriptCache, url: str, secret: str, media_store_path: str):
        self._api = api
        self._cache = cache
        self._url = url
        self._secret = secret
        self._media_store_path = media_store_path.rstrip("/")
        self._queue: list[tuple[int, str, str, str, dict]] = []
        self._queued: set[str] = set()
        self._wakeup = threading.Condition()
        threading.Thread(target=self._run, name="stt-auto-transcriber", daemon=True).start()

    async def on_new_event(self, event, *_args) -> None:
        if event.type != "m.room.message" or event.event_id in self._queued:
            return
        content = event.content
        msgtype = content.get("msgtype")
        is_round_video = msgtype == "m.video" and (
            content.get("org.interferolog.circle") is True
            or content.get("info", {}).get("fi.mau.telegram.round_message") is True)
        if msgtype != "m.audio" and not is_round_video:
            return
        url = content.get("url")
        size = content.get("info", {}).get("size") or 0
        if not isinstance(url, str) or size > MAX_AUDIO_BYTES:
            return
        mimetype = content.get("info", {}).get("mimetype") or "application/octet-stream"
        try:
            local_users = await self._api._store.get_local_users_in_room(event.room_id)
        except Exception:
            local_users = []
        languages = await _language_headers(self._api, local_users)
        with self._wakeup:
            self._queued.add(event.event_id)
            heapq.heappush(self._queue, (-event.origin_server_ts, event.event_id, url, mimetype, languages))
            self._wakeup.notify()

    def _media_path(self, url: str) -> str | None:
        # Local media only: the bridges upload what they bridge to this server.
        parsed = urllib.parse.urlparse(url)
        media_id = parsed.path.lstrip("/")
        if parsed.scheme != "mxc" or parsed.netloc != self._api.server_name or len(media_id) < 5 or "/" in media_id:
            return None
        return f"{self._media_store_path}/local_content/{media_id[0:2]}/{media_id[2:4]}/{media_id[4:]}"

    def _run(self) -> None:
        while True:
            with self._wakeup:
                while not self._queue:
                    self._wakeup.wait()
                _, event_id, url, mimetype, languages = heapq.heappop(self._queue)
            try:
                if self._cache.get(event_id) is not None:
                    continue
                path = self._media_path(url)
                if path is None:
                    continue
                with open(path, "rb") as f:
                    body = f.read(MAX_AUDIO_BYTES + 1)
                if len(body) > MAX_AUDIO_BYTES:
                    continue
                req = urllib.request.Request(self._url, data=body, method="POST", headers={
                    "Content-Type": mimetype, "X-Stt-Secret": self._secret, **languages})
                with urllib.request.urlopen(req, timeout=300) as resp:
                    self._cache.put(event_id, json.loads(resp.read()))
            except FileNotFoundError:
                pass
            except Exception:
                logger.warning("Failed to transcribe %s", event_id, exc_info=True)
            finally:
                with self._wakeup:
                    self._queued.discard(event_id)


class SttProxy:
    def __init__(self, config: dict, api: ModuleApi):
        cache = TranscriptCache(config.get("cache_path", "/data/stt_cache.sqlite"))
        api.register_web_resource(
            "/_synapse/client/stt/transcribe",
            ProxyResource(api, config["url"], require_auth=True, max_bytes=MAX_AUDIO_BYTES, cache=cache),
        )
        api.register_web_resource("/_synapse/client/stt/transcript", TranscriptResource(api, cache))
        if config.get("secret"):
            transcriber = AutoTranscriber(api, cache, config["url"], config["secret"],
                                          config.get("media_store_path", "/data/media_store"))
            api.register_third_party_rules_callbacks(on_new_event=transcriber.on_new_event)
        # Texts of encrypted messages cached before the server stopped keeping them.
        api.looping_background_call(_forget_encrypted, 24 * 3600 * 1000, api, cache, run_on_all_instances=False)
        api.delayed_background_call(1000, _forget_encrypted, api, cache)
        if "whatsapp_provisioning_url" in config:
            base = config["whatsapp_provisioning_url"].rstrip("/")
            for path in ("missing-media", "local-media"):
                api.register_web_resource(f"/_synapse/client/seva/whatsapp/{path}", BridgeResource(api, f"{base}/{path}"))
        if "rageshake_url" in config:
            api.register_web_resource(
                "/_synapse/client/rageshake/submit",
                ProxyResource(api, config["rageshake_url"], require_auth=False, max_bytes=50 * 1024 * 1024),
            )

    @staticmethod
    def parse_config(config: dict) -> dict:
        if "url" not in config:
            raise ValueError("stt_proxy needs a url")
        return config


class ProxyResource(DirectServeJsonResource):
    """Passes POST requests on to a service on the Docker network, body and content type as they are."""

    def __init__(self, api: ModuleApi, url: str, require_auth: bool, max_bytes: int, cache: TranscriptCache | None = None):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._url = url
        self._require_auth = require_auth
        self._max_bytes = max_bytes
        self._cache = cache

    async def _async_render_POST(self, request):
        languages = {}
        if self._require_auth:
            requester = await self._api.get_user_by_req(request)
            if self._cache:
                languages = await _language_headers(self._api, [requester.user.to_string()])
        asked = request.args.get(b"event_id", [b""])[0].decode(errors="replace")
        event_id = (request.getHeader("X-Event-Id") or asked) if self._cache else None
        if event_id and not await _is_plain(self._api, event_id):
            event_id = None
        if event_id and (cached := self._cache.get(event_id)) is not None:
            return 200, cached
        body = request.content.read(self._max_bytes + 1)
        if not body or len(body) > self._max_bytes:
            return 400, {"errcode": "M_TOO_LARGE", "error": f"Send a body of up to {self._max_bytes} bytes"}
        # Synapse refuses multipart bodies, so the app sends them as plain bytes with the real type in this header.
        content_type = (request.getHeader("X-Rageshake-Content-Type") or request.getHeader("Content-Type")
                        or "application/octet-stream")
        auth = request.getHeader("Authorization") or ""
        code, result = await run_apart(self._api, "speech", self._forward, body, content_type, auth, languages)
        if event_id and code == 200 and "text" in result:
            self._cache.put(event_id, result)
        return code, result

    def _forward(self, body: bytes, content_type: str, auth: str, languages: dict):
        headers = {"Content-Type": content_type, **languages}
        if auth:
            headers["Authorization"] = auth
        req = urllib.request.Request(self._url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {"errcode": "M_UNKNOWN", "error": f"Upstream error ({e.code}): {e.read()[:200].decode(errors='replace')}"}
        except OSError as e:
            return 502, {"errcode": "M_UNKNOWN", "error": f"Service unreachable: {e}"}


class BridgeResource(DirectServeJsonResource):
    """GET or POST (JSON) to a bridge's provisioning API, as the logged-in user with their own token."""

    def __init__(self, api: ModuleApi, url: str):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._url = url

    async def _async_render_GET(self, request):
        return await self._handle(request, None)

    async def _async_render_POST(self, request):
        return await self._handle(request, request.content.read(64 * 1024))

    async def _handle(self, request, body: bytes | None):
        requester = await self._api.get_user_by_req(request)
        url = f"{self._url}?{urllib.parse.urlencode({'user_id': requester.user.to_string()})}"
        auth = request.getHeader("Authorization") or ""
        return await run_apart(self._api, "speech", self._forward, url, body, auth)

    @staticmethod
    def _forward(url: str, body: bytes | None, auth: str):
        headers = {"Authorization": auth}
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {"errcode": "M_UNKNOWN", "error": f"Bridge error ({e.code})"}
        except OSError as e:
            return 502, {"errcode": "M_UNKNOWN", "error": f"Bridge unreachable: {e}"}


class TranscriptResource(DirectServeJsonResource):
    """GET ?event_id=...: the cached text of a voice message, for a logged-in user."""

    def __init__(self, api: ModuleApi, cache: TranscriptCache):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._cache = cache

    async def _async_render_GET(self, request):
        requester = await self._api.get_user_by_req(request)
        event_id = (request.args.get(b"event_id") or [b""])[0].decode()
        cached = self._cache.get(event_id) if event_id else None
        if cached is not None and not await _in_room_of(self._api, requester.user.to_string(), event_id):
            cached = None
        if cached is None:
            return 404, {"errcode": "M_NOT_FOUND", "error": "No transcript"}
        return 200, cached


async def _is_plain(api: ModuleApi, event_id: str) -> bool:
    """Whether an event of this server was sent unencrypted, so its transcript may be kept."""
    event = await api._store.get_event(event_id, allow_none=True)
    return event is not None and event.type == "m.room.message"


async def _in_room_of(api: ModuleApi, user_id: str, event_id: str) -> bool:
    event = await api._store.get_event(event_id, allow_none=True)
    if event is None:
        return False
    return event.room_id in await api._store.get_rooms_for_user(user_id)


async def _forget_encrypted(api: ModuleApi, cache: TranscriptCache) -> None:
    stale = [e for e in await api.defer_to_thread(cache.event_ids) if not await _is_plain(api, e)]
    if stale:
        await api.defer_to_thread(cache.delete, stale)
        logger.info("Forgot %d transcripts of encrypted or deleted messages", len(stale))
