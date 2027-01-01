"""
Synapse module: deletes files you uploaded yourself, which Matrix has no request for.

The apps upload the files of a scheduled message when it's scheduled. Deleted before it's sent, nobody saw them, and
they'd stay on the server forever.

- GET /_synapse/client/telemat/delete_media: {"supported": true}
- POST /_synapse/client/telemat/delete_media {"uris": ["mxc://…"]}: {"deleted": ["mxc://…"]}

Only this server's files are deleted, and only those of the user who asks. An app asks only for files of messages that
weren't sent: in encrypted chats the server can't tell whether a message uses a file.

homeserver.yaml:

    modules:
      - module: own_media.OwnMedia
        config: {}
"""

import logging

from synapse.api.errors import SynapseError
from synapse.http.server import DirectServeJsonResource
from synapse.http.servlet import parse_json_object_from_request
from synapse.module_api import ModuleApi

logger = logging.getLogger("synapse.modules.own_media")

MAX_FILES = 200


class OwnMedia:
    def __init__(self, config: dict, api: ModuleApi):
        api.register_web_resource("/_synapse/client/telemat/delete_media", DeleteMediaResource(api))

    @staticmethod
    def parse_config(config: dict) -> dict:
        return config or {}


class DeleteMediaResource(DirectServeJsonResource):
    def __init__(self, api: ModuleApi):
        super().__init__(clock=getattr(api, "_clock", None))
        self._api = api
        self._store = api._hs.get_datastores().main
        self._media = api._hs.get_media_repository()
        self._prefix = f"mxc://{api.server_name}/"

    async def _async_render_GET(self, request):
        return 200, {"supported": True}

    async def _async_render_POST(self, request):
        requester = await self._api.get_user_by_req(request)
        user_id = requester.user.to_string()
        uris = parse_json_object_from_request(request).get("uris")
        if not isinstance(uris, list) or len(uris) > MAX_FILES or not all(isinstance(uri, str) for uri in uris):
            raise SynapseError(400, f"uris must be a list of at most {MAX_FILES} strings", "M_INVALID_PARAM")
        owned = []
        for uri in dict.fromkeys(uris):
            if not uri.startswith(self._prefix):
                continue
            media_id = uri[len(self._prefix) :]
            # Its name is looked up in the database, so it's never a path.
            media = await self._store.get_local_media(media_id)
            if media and media.user_id == user_id and not media.quarantined_by:
                owned.append(media_id)
        deleted, _ = await self._media.delete_local_media_ids(owned)
        logger.info("Deleted %d of %d files for %s", len(deleted), len(uris), user_id)
        return 200, {"deleted": [self._prefix + media_id for media_id in deleted]}
