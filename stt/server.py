"""Speech-to-text for voice messages: faster-whisper on the GPU, for users of this Matrix server only. While others
use up the GPU's memory it runs on the CPU instead: slower (about 15 s a sentence), but it works.

POST /transcribe with the audio file as the body and the user's Matrix access token as a Bearer token. Optional
headers X-Stt-Languages and X-Stt-Exclude, comma-separated ISO 639-1 codes, limit the languages it's taken to be in.
Returns {"text": ..., "language": ...}.
"""
import asyncio, hmac, os, subprocess, tempfile, time
import aiohttp
import numpy as np
from aiohttp import web
from faster_whisper import WhisperModel

HOMESERVER = os.environ.get("HOMESERVER", "http://synapse:8008")
SERVER_NAME = os.environ["SERVER_NAME"]
MODEL = os.environ.get("MODEL", "large-v3")
MAX_BYTES = 25 * 1024 * 1024
TOKEN_TTL = 600
# The homeserver's stt_proxy module transcribes new voice messages without a user's token, with this secret.
STT_SECRET = os.environ.get("STT_SECRET", "")

CPU_THREADS = int(os.environ.get("CPU_THREADS", "8"))

models: dict[str, WhisperModel] = {}
lock = asyncio.Lock()
valid_tokens: dict[str, float] = {}


async def user_of(request: web.Request) -> str | None:
    if STT_SECRET and hmac.compare_digest(request.headers.get("X-Stt-Secret", ""), STT_SECRET):
        return "homeserver"
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth.removeprefix("Bearer ")
    if valid_tokens.get(token, 0) > time.time():
        return "cached"
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{HOMESERVER}/_matrix/client/v3/account/whoami",
                               headers={"Authorization": auth}) as resp:
            if resp.status != 200:
                return None
            user_id = (await resp.json()).get("user_id", "")
    if not user_id.endswith(":" + SERVER_NAME):
        return None
    valid_tokens[token] = time.time() + TOKEN_TTL
    return user_id


def load(device: str) -> WhisperModel:
    if device not in models:
        models[device] = WhisperModel(MODEL, device=device, compute_type="int8_float16" if device == "cuda" else "int8",
                                      cpu_threads=CPU_THREADS)
    return models[device]


def decode(path: str) -> np.ndarray:
    # ffmpeg rather than faster-whisper's PyAV decoding, which breaks with new PyAV releases.
    pcm = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(pcm, dtype=np.float32)


def pick_language(model: WhisperModel, audio: np.ndarray, languages: set[str], excluded: set[str]) -> str | None:
    """The likeliest language the user allows: one of [languages] if they listed any, never one [excluded]. So
    Ukrainian isn't written as Russian, a close language Whisper takes it for at times."""
    if not languages and not excluded:
        return None
    _, _, probabilities = model.detect_language(audio, vad_filter=True, language_detection_segments=3)
    for language, _ in sorted(probabilities, key=lambda lp: -lp[1]):
        if language not in excluded and (not languages or language in languages):
            return language
    return None


def codes(header: str) -> set[str]:
    return {c.strip().lower() for c in header.split(",") if c.strip()}


def transcribe_file(path: str, languages: set[str], excluded: set[str]) -> dict:
    audio = decode(path)
    try:
        result = transcribe_on("cuda", audio, languages, excluded)
        models.pop("cpu", None)  # its memory is only needed while the GPU is full
        return result
    except RuntimeError as e:
        if "cuda" not in str(e).lower():
            raise
        print(f"the GPU can't do it, using the CPU: {e}", flush=True)
        return transcribe_on("cpu", audio, languages, excluded)


def transcribe_on(device: str, audio: np.ndarray, languages: set[str], excluded: set[str]) -> dict:
    model = load(device)
    language = pick_language(model, audio, languages, excluded)
    segments, info = model.transcribe(audio, beam_size=5, vad_filter=True, language=language)
    return {"text": " ".join(s.text.strip() for s in segments).strip(), "language": info.language}


async def transcribe(request: web.Request) -> web.Response:
    if await user_of(request) is None:
        return web.json_response({"error": "unauthorized"}, status=401)
    data = await request.read()
    if not data:
        return web.json_response({"error": "empty body"}, status=400)
    with tempfile.NamedTemporaryFile(suffix=".audio") as f:
        f.write(data)
        f.flush()
        started = time.time()
        async with lock:  # one transcription at a time on the GPU
            result = await asyncio.to_thread(transcribe_file, f.name,
                                             codes(request.headers.get("X-Stt-Languages", "")),
                                             codes(request.headers.get("X-Stt-Exclude", "")))
    print(f"transcribed {len(data)} bytes in {time.time() - started:.1f}s ({result['language']})")
    return web.json_response(result)


async def health(_: web.Request) -> web.Response:
    return web.json_response({"ok": True, "model": MODEL})


try:
    load("cuda")
except RuntimeError as e:
    print(f"the GPU can't take the model yet: {e}", flush=True)
app = web.Application(client_max_size=MAX_BYTES)
app.add_routes([web.post("/transcribe", transcribe), web.get("/health", health)])
web.run_app(app, port=8000)
