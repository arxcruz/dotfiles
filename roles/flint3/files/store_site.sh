#!/bin/bash
# Stores the flint3 site data in your personal Bitwarden account as a secure note, then reads it back
# to check it. Creates the item the first time and updates it after that. Prints no secret.
#
#   store_site.sh [site.json] [item name]
#
# It asks for your Bitwarden master password (unless BW_SESSION is already set). Uses the personal
# account's data directory, the same one the bwp shell function uses.
set -euo pipefail

SITE="${1:-$HOME/.config/flint3/site.json}"
ITEM="${2:-Flint3}"
export BITWARDENCLI_APPDATA_DIR="${BITWARDENCLI_APPDATA_DIR:-$HOME/.config/bitwarden-personal}"

command -v bw >/dev/null || { echo "The Bitwarden CLI (bw) is not installed" >&2; exit 1; }
command -v jq >/dev/null || { echo "jq is not installed" >&2; exit 1; }
[ -f "$SITE" ] || { echo "No site file at $SITE (build it with capture_site.py)" >&2; exit 1; }
jq -e . "$SITE" >/dev/null || { echo "$SITE is not valid JSON" >&2; exit 1; }

if [ -z "${BW_SESSION:-}" ]; then
  BW_SESSION="$(bw unlock --raw)"
  export BW_SESSION
fi
bw sync >/dev/null

id="$(bw list items --search "$ITEM" | jq -r --arg n "$ITEM" '[.[] | select(.name == $n and .type == 2)][0].id // empty')"
if [ -n "$id" ]; then
  bw get item "$id" | jq --rawfile notes "$SITE" '.notes = $notes' | bw encode | bw edit item "$id" >/dev/null
  echo "Updated the existing '$ITEM' secure note."
else
  jq -Rs --arg n "$ITEM" '{type: 2, name: $n, notes: ., secureNote: {type: 0}}' "$SITE" | bw encode | bw create item >/dev/null
  echo "Created the '$ITEM' secure note."
fi
bw sync >/dev/null

# Read it back and compare with the file, without printing any of it.
if [ "$(bw get notes "$ITEM" | jq -cS .)" = "$(jq -cS . "$SITE")" ]; then
  echo "Checked: Bitwarden holds exactly what is in $SITE."
else
  echo "MISMATCH: what Bitwarden returns is different from $SITE" >&2
  exit 1
fi
