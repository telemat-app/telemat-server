#!/bin/bash
# Gets a bridge of the server's ready to go on on a person's device: move-to-device.sh <network> <@user:server> [--back]
#
# The bridge is stopped here, for good: a messenger doesn't let two use one sign-in. Its database, with the sign-ins and
# which chat is which, is put where synapse-modules/own_bridges.py gives it to the person, whose app then offers to go on
# with it. Until the app has taken it, --back has it run here again as before. Its own database here isn't changed.
set -euo pipefail
NETWORK=$1 OWNER=$2
CONTAINER=${CONTAINER:-mautrix-$NETWORK} SYNAPSE=${SYNAPSE:-synapse} NET=${NET:-matrix-stack_default}
MOVING=/data/own_bridges_moving/$NETWORK
HERE=$(dirname "$(realpath "$0")")

if [ "${3:-}" = --back ]; then
    docker exec "$SYNAPSE" test -e "$MOVING/about.json" || { echo "A device has it already, or it wasn't moving"; exit 1; }
    docker exec -u 0 "$SYNAPSE" rm -f "$MOVING/about.json" "$MOVING/bridge.db.gz"
    docker update >/dev/null --restart=unless-stopped "$CONTAINER"
    docker start "$CONTAINER"
    exit
fi

IMAGE=$(docker inspect -f '{{.Config.Image}}' "$CONTAINER")
CONFIG=$(docker cp "$CONTAINER:/data/config.yaml" - | tar -xO)
yq_config() { docker run --rm -i --network none --entrypoint yq "$IMAGE" "$@" <<<"$CONFIG"; }
URI=$(yq_config .database.uri)
URI=$URI docker run --rm -e URI -e OWNER="$OWNER" --network "$NET" --entrypoint python3 "$(docker inspect -f '{{.Config.Image}}' "$SYNAPSE")" -c '
import os, psycopg2
cursor = psycopg2.connect(os.environ["URI"]).cursor()
cursor.execute("SELECT DISTINCT user_mxid FROM user_login")
people = {person for person, in cursor}
assert people == {os.environ["OWNER"]}, f"The bridge has to be used by this person and nobody else, and {len(people)} use it"'

WORK=$(mktemp -d -p "${WORK_IN:-/var/tmp}")
trap 'docker run --rm -v "$WORK:/work" --entrypoint sh "$IMAGE" -c "rm -rf /work/*"; rmdir "$WORK"' EXIT
printf 'FROM %s\nUSER root\nRUN apk add --no-cache -q python3 py3-psycopg2\n' "$IMAGE" | docker build -q -t "to-device-$NETWORK" - >/dev/null
COMMAND=$(docker run --rm --entrypoint sh "$IMAGE" -c 'ls /usr/bin/mautrix-* | head -1')
docker run --rm --network none -v "$WORK:/work" -v "$HERE:/tools:ro" --entrypoint python3 "to-device-$NETWORK" /tools/make_schema.py "$NETWORK" /work "$COMMAND"

failed() { echo "It didn't work out: starting $CONTAINER again"; docker update >/dev/null --restart=unless-stopped "$CONTAINER"; docker start "$CONTAINER"; }
trap failed ERR
echo "Stopping $CONTAINER"
docker update >/dev/null --restart=no "$CONTAINER"
docker stop -t 30 "$CONTAINER"
URI=$URI docker run --rm --network "$NET" -e URI -v "$WORK:/work" -v "$HERE:/tools:ro" --entrypoint sh "to-device-$NETWORK" \
    -c 'python3 /tools/to_sqlite.py "$URI" /work/bridge.db && gzip /work/bridge.db'
yq_config -o=json -I0 .network | OWNER=$OWNER docker run --rm -i -e OWNER -v "$WORK:/work" --entrypoint python3 "to-device-$NETWORK" -c '
import json, os, sys
json.dump({"user_id": os.environ["OWNER"], "network_config": json.load(sys.stdin)}, open("/work/about.json", "w"))'
OWNED=$(docker exec "$SYNAPSE" stat -c %u:%g /data/own_bridges.db)
docker exec -u 0 "$SYNAPSE" mkdir -p "$MOVING"
# about.json last: it's ready once that's there.
for file in bridge.db.gz about.json; do docker run --rm -v "$WORK:/work" --entrypoint cat "$IMAGE" "/work/$file" | docker exec -i -u 0 "$SYNAPSE" sh -c "cat > $MOVING/$file"; done
docker exec -u 0 "$SYNAPSE" sh -c "chown -R $OWNED $MOVING && chmod 700 $MOVING && chmod 600 $MOVING/*"
echo "Ready: $OWNER's app offers to go on with it under Messengers"
