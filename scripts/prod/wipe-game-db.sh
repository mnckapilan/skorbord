#!/usr/bin/env bash
# Wipe production's game DB (games, teams, players, answers, photos) for a fresh start.
# Leaves the IKEA catalogue alone. Shows what's there and asks before deleting anything.
# Needs the Railway CLI, logged in, and a checkout linked to the project (`railway link`),
# or RAILWAY_PROJECT set to the project id.
set -euo pipefail
cd "$(dirname "$0")"

# The script travels base64-encoded inside the remote command: no quoting to get wrong.
payload=$(base64 < game_db.py | tr -d '\n')
# One string (the remote shell runs it); stdin from /dev/null so ssh can't eat the answer below.
remote() {
  railway ssh ${RAILWAY_PROJECT:+--project "$RAILWAY_PROJECT"} --environment production \
    --service skorbord -- \
    "python3 -c \"import base64,sys; sys.argv=['game_db','$1']; exec(base64.b64decode('$payload'))\"" \
    < /dev/null
}

echo "Production game DB:"
remote list
echo
echo "Never while a real game is on. This deletes every game above and all its photos."
read -r -p "Type 'wipe' to go ahead: " answer
[ "$answer" = "wipe" ] || { echo "Nothing deleted."; exit 0; }
remote wipe
