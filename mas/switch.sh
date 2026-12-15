#!/usr/bin/env bash
# Moves the sevahul.com homeserver's sign-in to MAS. Run once; see rollback.sh to go back.
set -euo pipefail
cd "$(dirname "$0")"
STAMP=$(date +%Y%m%d-%H%M)
BK=/mnt/data/seva/backups/mas-switch-$STAMP
mkdir -p "$BK"
echo "== Stopping Synapse"
docker stop synapse
echo "== Backing up the Synapse database and config to $BK"
docker exec synapse-db pg_dump -U synapse -Fc synapse > "$BK/synapse.dump"
docker cp synapse:/data/homeserver.yaml "$BK/homeserver.yaml"
echo "== Migrating accounts, passwords and sessions to MAS"
docker compose run --rm -T --no-deps -v "$PWD/homeserver.yaml.for-syn2mas:/synapse/homeserver.yaml:ro" \
  mas syn2mas migrate --config /config/config.yaml --synapse-config /synapse/homeserver.yaml > "$BK/syn2mas.log" 2>&1 \
  || { echo "syn2mas failed, see $BK/syn2mas.log; starting Synapse as it was"; docker start synapse; exit 1; }
echo "== Synapse config for MAS"
docker cp homeserver.yaml.mas synapse:/data/homeserver.yaml
docker cp admin-client-secret synapse:/data/mas-admin-secret
docker cp tab_login.py synapse:/data/modules/tab_login.py
docker run --rm --volumes-from synapse alpine sh -c 'chown 991:991 /data/homeserver.yaml /data/mas-admin-secret /data/modules/tab_login.py && chmod 644 /data/homeserver.yaml && chmod 600 /data/mas-admin-secret'
echo "== Starting MAS, the proxy and Synapse"
docker compose up -d
docker start synapse
echo "== telemat tunnel: auth.telemat.app, and matrix.telemat.app through the proxy"
cp ~/matrix-work/telemat/cloudflared/config.yml.mas ~/matrix-work/telemat/cloudflared/config.yml
docker restart telemat-tunnel
echo "$BK" > last-switch-backup
echo "== Done; backup in $BK"
