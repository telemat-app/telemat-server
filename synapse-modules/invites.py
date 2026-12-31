"""Invite links to the homeserver, made by its admins from Telemat, on a homeserver whose sign-in is MAS.

A code is a registration token of MAS's; the link opens the sign-up with it filled in (mas/invite).

- GET /_synapse/client/telemat/invites: 200 when the caller may invite, 403 when not, so the apps know to offer it.
- POST /_synapse/client/telemat/invites {"uses", "days"}: a new code, {"code", "link", "uses", "expires_at"}
  (expires_at in ms). One use and 14 days when not said.

homeserver.yaml:
  modules:
    - module: invites.Invites
      config:
        mas_url: http://mas:8082
        client_id: 01JTE1EMATADM0000000000000
        client_secret_path: /data/mas-admin-secret
        link: https://auth.telemat.app/register?code=    # the code is put after it
"""
import logging
import time
import urllib.parse

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.http.servlet import parse_json_object_from_request
from synapse.module_api import ModuleApi

from own_threads import run_apart

from tab_login import Mas, TabLogin, _secret


logger = logging.getLogger(__name__)

MAX_USES, MAX_DAYS = 100, 90


class Invites:
    def __init__(self, config: dict, api: ModuleApi):
        mas = Mas(config["mas_url"].rstrip("/"), config["client_id"], _secret(config), "Couldn't make the invite")
        api.register_web_resource("/_synapse/client/telemat/invites", InvitesResource(api, mas, config["link"]))

    @staticmethod
    def parse_config(config: dict) -> dict:
        if not config.get("link"):
            raise Exception("invites: link is missing")
        return TabLogin.parse_config(config)


class InvitesResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi, mas: Mas, link: str):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._mas = mas
        self._link = link

    async def _admin(self, request) -> str:
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        if requester.app_service_id is not None or not await self._api.is_user_admin(user_id):
            raise SynapseError(403, "Only the server's admins can invite people to it", "M_FORBIDDEN")
        return user_id

    async def _async_render_GET(self, request):
        await self._admin(request)
        return 200, {}

    async def _async_render_POST(self, request):
        user_id = await self._admin(request)
        body = parse_json_object_from_request(request, allow_empty_body=True)
        uses, days = _number(body, "uses", 1, MAX_USES), _number(body, "days", 14, MAX_DAYS)
        expires = int(time.time()) + days * 86400
        token = await run_apart(self._api, "sessions",
            self._mas.new_registration_token, uses, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(expires))
        )
        # Not the code itself: whoever has it can sign up.
        logger.info("%s made an invite for %d, valid %d days", user_id, uses, days)
        return 200, {
            "code": token,
            "link": self._link + urllib.parse.quote(token, safe=""),
            "uses": uses,
            "expires_at": expires * 1000,
        }


def _number(body: dict, key: str, default: int, maximum: int) -> int:
    value = body.get(key, default)
    if type(value) is not int or not 1 <= value <= maximum:
        raise SynapseError(400, f"{key} must be a whole number from 1 to {maximum}", "M_INVALID_PARAM")
    return value
