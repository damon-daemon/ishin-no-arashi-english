#!/bin/bash
# tonari.sh [out.png] : cold boot the English build to the first map turn as Shimazu Nariakira (scenario 1,
# 公議, lord of Satsuma: Info > Domain shows the title plaques, Orders > Troops; ~10 min) and save the
# state to sstates/en_nari_map.sav (valid for this build only). Ends with the command menu up
# (Move Persuade Special Orders Info System Help; Info submenu: Figures Map Trust Domain Troops Powers).
D=$(cd "$(dirname "$0")" && pwd)
WAIT=25 "$D/restart.sh" >/dev/null 2>&1
"$D/hpress.sh" /dev/null Return w w w Return w w w w w w w w      # movie, PRESS START -> title menu
python3 "$D/drive.py" X X Right:50 X:50 Down:50 Down:50 X Left:20 X
for i in $(seq 1 30); do python3 "$D/drive.py" X >/dev/null 2>&1; done   # intro, chronicle
"$D/hsave.sh" "$D/../../sstates/en_nari_map.sav"
if [ -n "$1" ]; then "$D/hshot.sh" "$1"; fi
