"""Where the bridges on people's own devices connect to (see ../synapse-modules/own_bridges.py).

A phone has no address the homeserver could send events to, so its bridge keeps a websocket open here, and what Synapse
and the sign-in API have for it is passed on over that, as Beeper does it: this speaks the protocol mautrix-go has for it
(appservice/websocket.go). It keeps nothing and logs no content.

From outside, through the tunnel:
- GET /_matrix/client/unstable/fi.mau.as_sync: the websocket, with the bridge's as_token, which the homeserver checks.
From Synapse only:
- PUT /<bridge>/_matrix/app/v1/transactions/<id>, POST /<bridge>/_matrix/app/v1/ping: while a bridge isn't connected the
  answer is 503, upon which Synapse keeps the events; once it's back they're asked for right away.
- POST /<bridge>/proxy {"method", "path", "query", "headers", "body"}: a request to the bridge's provisioning API.

Environment: HOMESERVER, SECRET_PATH (shared with the module), PORT.
"""
import asyncio
import hashlib
import hmac
import itertools
import json
import logging
import os
import re

from aiohttp import ClientError, ClientSession, ClientTimeout, WSCloseCode, WSMsgType, web

HOMESERVER = os.environ.get("HOMESERVER", "http://synapse:8008").rstrip("/")
SECRET = open(os.environ.get("SECRET_PATH", "/run/own_bridges.secret")).read().strip()
PORT = int(os.environ.get("PORT", "29400"))

# A bridge that got events but doesn't say so has a dead connection.
TRANSACTION_SECONDS = 60
# Signing in waits for a code to be scanned.
PROXY_SECONDS = 300
MAX_MESSAGE_BYTES = 50 * 1024 * 1024
CONNECTION_REPLACED = 4001
# The app service's own user, whom its token is for.
OWN_USER = re.compile(r"@((?:own[0-9a-f]{10}_)?[a-z]{2,20})as:")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("own-bridges")


class NotConnected(Exception):
    pass


class Bridge:
    """The connection of one bridge."""

    def __init__(self, name: str, ws: web.WebSocketResponse):
        self.name = name
        self.ws = ws
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future] = {}

    async def request(self, command: str, message: dict, seconds: float) -> dict:
        request_id = next(self._ids)
        answer = self._waiting[request_id] = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send_str(json.dumps({**message, "id": request_id, "command": command}))
            return await asyncio.wait_for(answer, seconds)
        except (ConnectionError, RuntimeError) as e:
            raise NotConnected from e
        finally:
            del self._waiting[request_id]

    async def listen(self) -> None:
        async for message in self.ws:
            if message.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(message.data)
            except ValueError:
                continue
            command, request_id = data.get("command"), data.get("id")
            waiting = self._waiting.get(request_id)
            if command in ("response", "error"):
                if waiting and not waiting.done():
                    waiting.set_result({"ok": command == "response", "data": data.get("data")})
            elif request_id:
                # A ping, or the state of the connection to the messenger, which the apps ask the bridge for themselves.
                await self.ws.send_str(json.dumps({"id": request_id, "command": "response", "data": data.get("data") or {}}))

    def close(self) -> None:
        for waiting in self._waiting.values():
            if not waiting.done():
                waiting.set_exception(NotConnected())


class Hub:
    def __init__(self):
        self._bridges: dict[str, Bridge] = {}
        self._http: ClientSession | None = None

    async def start(self, _app) -> None:
        self._http = ClientSession(timeout=ClientTimeout(total=30))

    async def stop(self, _app) -> None:
        for bridge in list(self._bridges.values()):
            await bridge.ws.close(code=WSCloseCode.SERVICE_RESTART)
        await self._http.close()

    async def _name_of(self, token: str) -> str | None:
        async with self._http.get(f"{HOMESERVER}/_matrix/client/v3/account/whoami", headers={"Authorization": f"Bearer {token}"}) as response:
            if response.status != 200:
                return None
            answer = await response.json()
            # People have a device, app services don't.
            match = OWN_USER.match(answer.get("user_id", "")) if "device_id" not in answer else None
            return match and match.group(1)

    async def connect(self, request: web.Request) -> web.StreamResponse:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        try:
            name = token and await self._name_of(token)
        except (ClientError, asyncio.TimeoutError):
            return web.json_response({"errcode": "M_UNKNOWN", "error": "The homeserver doesn't answer"}, status=502)
        if not name:
            return web.json_response({"errcode": "M_UNKNOWN_TOKEN", "error": "Not a bridge of this server"}, status=401)
        ws = web.WebSocketResponse(heartbeat=30, max_msg_size=MAX_MESSAGE_BYTES)
        await ws.prepare(request)
        bridge = Bridge(name, ws)
        before, self._bridges[name] = self._bridges.get(name), bridge
        if before:
            reason = json.dumps({"command": "disconnect", "status": "conn_replaced"}).encode()
            await before.ws.close(code=CONNECTION_REPLACED, message=reason)
        logger.info("%s connected", name)
        await ws.send_str(json.dumps({"command": "connect", "data": {}}))
        caught_up = asyncio.create_task(self._ask_for_events(name, token))
        try:
            await bridge.listen()
        finally:
            caught_up.cancel()
            bridge.close()
            if self._bridges.get(name) is bridge:
                del self._bridges[name]
            logger.info("%s disconnected", name)
        return ws

    async def _ask_for_events(self, name: str, token: str) -> None:
        """Synapse tries again ever more seldom while a bridge isn't there: a ping tells it that it is."""
        url = f"{HOMESERVER}/_matrix/client/v1/appservice/{name}/ping"
        try:
            async with self._http.post(url, json={}, headers={"Authorization": f"Bearer {token}"}) as response:
                if response.status != 200:
                    logger.warning("%s: Synapse answered the ping with %s", name, response.status)
        except (ClientError, asyncio.TimeoutError) as e:
            logger.warning("%s: couldn't ask for its events: %s", name, e)

    def _from_synapse(self, request: web.Request) -> str:
        name = request.match_info["bridge"]
        expected = hmac.new(SECRET.encode(), name.encode(), hashlib.sha256).hexdigest()
        given = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(given.encode(), expected.encode()):
            raise web.HTTPForbidden(text='{"errcode": "M_FORBIDDEN"}', content_type="application/json")
        return name

    def _bridge(self, name: str) -> Bridge:
        bridge = self._bridges.get(name)
        if not bridge:
            raise web.HTTPServiceUnavailable(
                text=json.dumps({"errcode": "M_NOT_CONNECTED", "error": "The device this messenger is connected on is offline"}),
                content_type="application/json",
            )
        return bridge

    async def transaction(self, request: web.Request) -> web.Response:
        name = self._from_synapse(request)
        bridge = self._bridge(name)
        message = {**await request.json(), "status": "ok", "txn_id": request.match_info["id"]}
        try:
            answer = await bridge.request("transaction", message, TRANSACTION_SECONDS)
        except (NotConnected, asyncio.TimeoutError):
            await bridge.ws.close()
            return web.json_response({"errcode": "M_NOT_CONNECTED"}, status=503)
        return web.json_response({}, status=200 if answer["ok"] else 500)

    async def ping(self, request: web.Request) -> web.Response:
        self._bridge(self._from_synapse(request))
        return web.json_response({})

    async def nothing(self, request: web.Request) -> web.Response:
        self._from_synapse(request)
        return web.json_response({"errcode": "M_NOT_FOUND"}, status=404)

    async def proxy(self, request: web.Request) -> web.Response:
        bridge = self._bridge(self._from_synapse(request))
        try:
            answer = await bridge.request("http_proxy", {"data": await request.json()}, PROXY_SECONDS)
        except (NotConnected, asyncio.TimeoutError):
            return web.json_response({"errcode": "M_NOT_CONNECTED", "error": "The device this messenger is connected on doesn't answer"}, status=503)
        data = answer["data"] or {}
        if not answer["ok"]:
            return web.json_response({"errcode": "M_UNKNOWN", "error": data.get("message", "The bridge failed")}, status=502)
        return web.json_response(data.get("body"), status=data.get("status") or 200)


def make_app() -> web.Application:
    hub = Hub()
    app = web.Application(client_max_size=MAX_MESSAGE_BYTES)
    app.on_startup.append(hub.start)
    app.on_shutdown.append(hub.stop)
    app.add_routes([
        web.get("/_matrix/client/unstable/fi.mau.as_sync", hub.connect),
        web.put("/{bridge}/_matrix/app/v1/transactions/{id}", hub.transaction),
        web.post("/{bridge}/_matrix/app/v1/ping", hub.ping),
        web.get("/{bridge}/_matrix/app/v1/{query:.*}", hub.nothing),
        web.post("/{bridge}/proxy", hub.proxy),
    ])
    return app


if __name__ == "__main__":
    web.run_app(make_app(), port=PORT, access_log=None)
