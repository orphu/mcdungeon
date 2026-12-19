#!/usr/bin/env bash
# Regenerate src/mcworld/data/ for a new recommended Minecraft version.
#
# Downloads every server in VERSIONS, builds the game, wall, block entity,
# map style, vine, heightmap and ground tables from the newest one, and since.json
# from all of them. Needs a JDK (for tools/gen_block_traits.py).
# See src/mcworld/version.py for the rest of the steps (updating the version
# constants there, and checking for renamed or removed names).
#
# Usage:
#     tools/update_game_data.sh
#
# Set PYTHON to choose the interpreter (default: python3).

set -euo pipefail

# Every version from the minimum up to the recommended one, oldest first.
# The last one is the recommended version.
VERSIONS=(
    26.3
    26.4
    26.4.1
)

PYTHON=${PYTHON:-python3}
CACHE="$HOME/.cache/mcdungeon-dev"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

jars=()
for version in "${VERSIONS[@]}"; do
    echo "== Fetching Minecraft $version"
    "$PYTHON" tools/fetch_server.py "$version"
    jars+=("$CACHE/server-$version/server.jar")
done

latest="${jars[${#jars[@]}-1]}"
echo "== Generating tables from Minecraft ${VERSIONS[${#VERSIONS[@]}-1]}"
echo "== Game data"
"$PYTHON" tools/gen_game_data.py "$latest"
echo "== Wall data"
"$PYTHON" tools/gen_wall_data.py "$latest"
echo "== Block entity data"
"$PYTHON" tools/gen_block_entity_data.py "$latest"
echo "== Map styles, vine faces and heightmaps"
"$PYTHON" tools/gen_block_traits.py "$latest"
echo "== Natural ground"
"$PYTHON" tools/gen_ground_data.py "$latest"

echo "== Generating since.json"
"$PYTHON" tools/gen_since_data.py "${jars[@]}"

echo "== Done. Now run the tests, and check for names Mojang renamed or removed (see src/mcworld/version.py)."
