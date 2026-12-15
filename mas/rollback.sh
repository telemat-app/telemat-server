#!/usr/bin/env bash
# Back to Synapse's own sign-in, from the backup switch.sh made. Sign-ins made through MAS since are lost.
set -euo pipefail
cd "$(dirname "$0")"
BK=$(cat last-switch-backup)
docker stop synapse
docker cp "$BK/homeserver.yaml" synapse:/data/homeserver.yaml
docker run --rm --volumes-from synapse alpine sh -c 'chown 991:991 /data/homeserver.yaml'
docker compose stop mas
docker start synapse
cp /mnt/data/seva/backups/telemat-cloudflared-config.yml.bak-20261215-premas ~/matrix-work/telemat/cloudflared/config.yml
docker restart telemat-tunnel
echo "Synapse is back on its own sign-in. Point matrix.sevahul.com at http://synapse:8008 again in the dashboard, if it was changed."
