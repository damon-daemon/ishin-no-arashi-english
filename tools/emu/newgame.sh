#!/bin/bash
# newgame.sh [out.png] : cold boot the English build (CUE= for another image), skip the opening, start a
# new game in the first scenario as Sakamoto Ryōma (公議), up to the opening scene (Tosa, ~3 min).
# Each key after the opening is checked by drive.py (pressed again until the screen changes).
D=$(cd "$(dirname "$0")" && pwd)
WAIT=25 "$D/restart.sh" >/dev/null 2>&1
"$D/hpress.sh" /dev/null Return w w w Return w w w w w w w w      # movie, PRESS START -> title menu
# NEW GAME, scenario 1, ideology 公議 (Right), its first person (Ryōma), confirm, はい (Left)
python3 "$D/drive.py" ${1:+--shot "$1"} X X Right:50 X X Left:20 X
