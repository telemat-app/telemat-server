#!/bin/sh
# Adds every WhatsApp portal room that isn't in the user's WhatsApp space to it, as the bot (the space's admin),
# so the app files it under the WhatsApp tab. The bridge sometimes leaves rooms out, e.g. when restarted mid-sync.
set -eu
TOK=$(docker exec mautrix-whatsapp sh -c "grep '^as_token' /data/registration.yaml" | awk '{print $2}' | tr -d "\"'")
BOT=@whatsappbot:sevahul.com
q() { docker exec synapse-db psql -U synapse -d "$1" -Atc "$2"; }
q mautrix_whatsapp "select distinct ul.space_room, p.mxid from user_login ul join user_portal up on up.login_id=ul.id join portal p on p.id=up.portal_id and p.receiver=up.portal_receiver where p.mxid is not null and ul.space_room is not null" |
while IFS='|' read -r space room; do
  has=$(q synapse "select count(*) from current_state_events c join event_json j using(event_id) where c.room_id='$space' and c.type='m.space.child' and c.state_key='$room' and j.json::json->'content'->'via' is not null")
  [ "$has" = 0 ] || continue
  docker exec synapse curl -sf -o /dev/null -X PUT -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
    "http://localhost:8008/_matrix/client/v3/rooms/$space/state/m.space.child/$room?user_id=$BOT" -d '{"via":["sevahul.com"]}' && echo "added $room"
  q mautrix_whatsapp "update user_portal set in_space=true where portal_id=(select id from portal where mxid='$room')" >/dev/null
done
