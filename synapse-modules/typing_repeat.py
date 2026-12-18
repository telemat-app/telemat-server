"""Typing that keeps repeating while someone types, as on Telegram.

Clients and the bridges send "typing" again every few seconds while someone keeps typing, but Synapse passes on only the
first one: a client hears nothing more until "stopped typing", and when it misses that, e.g. while it was in the
background, it shows "typing…" for good. This makes Synapse pass the repeats on too, at most every REPEAT_INTERVAL_MS
per person and room, to this server's clients and to the other servers in the room, so the apps can put out "typing…"
a few seconds after the repeats stop, like Telegram does. Typing from other servers already reaches clients every time.

Replaces TypingWriterHandler.started_typing, so check it against Synapse's on upgrades.

homeserver.yaml:
  modules:
    - module: typing_repeat.TypingRepeat
"""
import logging

from synapse.handlers.typing import RoomMember, TypingWriterHandler
from synapse.module_api import ModuleApi


logger = logging.getLogger(__name__)

REPEAT_INTERVAL_MS = 4000
# Beyond this many people typing, the record of the last repeats is started over.
MAX_TRACKED = 10000


class TypingRepeat:
    def __init__(self, config: dict, api: ModuleApi):
        if getattr(TypingWriterHandler.started_typing, "_telemat_repeat", False):
            return
        started_typing = TypingWriterHandler.started_typing
        last_repeat: dict[RoomMember, int] = {}

        async def started_typing_repeated(self, target_user, requester, room_id: str, timeout: int) -> None:
            member = RoomMember(room_id=room_id, user_id=target_user.to_string())
            was_present = member.user_id in self._room_typing.get(room_id, set())
            await started_typing(self, target_user, requester, room_id, timeout)
            # The first "typing" was passed on by Synapse itself.
            if not was_present or member.user_id not in self._room_typing.get(room_id, set()):
                last_repeat.pop(member, None)
                return
            now = self.clock.time_msec()
            if now - last_repeat.get(member, 0) < REPEAT_INTERVAL_MS:
                return
            if len(last_repeat) > MAX_TRACKED:
                last_repeat.clear()
            last_repeat[member] = now
            self._push_update(member=member, typing=True)

        started_typing_repeated._telemat_repeat = True
        TypingWriterHandler.started_typing = started_typing_repeated
        logger.info("Typing repeats are passed on, at most every %d ms", REPEAT_INTERVAL_MS)
