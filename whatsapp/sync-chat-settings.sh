#!/bin/sh
# Applies the WhatsApp chat settings the bridge has stored (from WhatsApp's app state) to the user's Matrix rooms:
# archived -> m.lowpriority (the app's Archived chats), pinned -> m.favourite, muted -> a room push rule with no actions.
# The bridge drops these when they arrive before the room exists, e.g. right after linking. Safe to run again.
set -eu
TOK=$(docker exec synapse sh -c "grep '^as_token' /data/doublepuppet.yaml" | awk '{print $2}' | tr -d "\"'")
U=@seva:sevahul.com
NOW=$(date +%s)
api() { docker exec synapse curl -sf -o /dev/null -X "$1" -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' "http://localhost:8008/_matrix/client/v3$2?user_id=$U" -d "$3"; }
docker exec synapse-db psql -U synapse -d mautrix_whatsapp -Atc "
  select p.mxid, s.archived, s.pinned, (s.muted_until = -1 or s.muted_until > $NOW)
  from whatsmeow_chat_settings s join portal p on p.id = s.chat_jid where p.mxid is not null" |
while IFS='|' read -r room archived pinned muted; do
  if [ "$archived" = t ]; then api PUT "/user/$U/rooms/$room/tags/m.lowpriority" '{}' && echo "archived $room"; fi
  if [ "$pinned" = t ]; then api PUT "/user/$U/rooms/$room/tags/m.favourite" '{}' && echo "pinned $room"; fi
  if [ "$muted" = t ]; then api PUT "/pushrules/global/room/$room" '{"actions":[]}' && echo "muted $room"; fi
done
