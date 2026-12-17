#!/bin/sh
# Double-click to run MCDungeon in interactive mode.
cd "$(dirname "$0")" || exit 1
./mcdungeon interactive
printf 'Press Enter to exit...'
read -r _
