#!/usr/bin/env bash
# An invite code for a new account on sevahul.com (MAS registration token), e.g. for "Continue with Google".
#   ./invite.sh            one use, valid 14 days
#   ./invite.sh 5 30       5 uses, valid 30 days
set -euo pipefail
cd "$(dirname "$0")"
USES=${1:-1}; DAYS=${2:-14}
SECRET=$(cat admin-client-secret)
curl_() { docker run --rm --network matrix-stack_default curlimages/curl:latest -s "$@"; }
TOKEN=$(curl_ -u "01JTE1EMATADM0000000000000:$SECRET" -d 'grant_type=client_credentials&scope=urn:mas:admin' http://mas:8082/oauth2/token | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
EXPIRES=$(date -u -d "+$DAYS days" +%Y-%m-%dT%H:%M:%SZ)
curl_ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -X POST http://mas:8082/api/admin/v1/user-registration-tokens \
  -d "{\"usage_limit\": $USES, \"expires_at\": \"$EXPIRES\"}" | python3 -c '
import sys,json
a=json.load(sys.stdin)["data"]["attributes"]
print("Invite code:", a["token"])
print("Uses:", a.get("usage_limit"), " valid until:", a.get("expires_at"))
print("Link: https://auth.telemat.app/register?code=" + a["token"])
print("Or sign up at https://telemat.app -> Open Telemat -> Create Account and enter the code.")'
