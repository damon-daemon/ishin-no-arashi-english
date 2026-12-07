#!/bin/bash
# tomap.sh [out.png] : cold boot the English build to the first map turn of scenario 1 (Ryōma in Kōchi,
# status panel shown; ~12 min) and save the state to sstates/en_ryoma_map.sav (valid for this build only).
# One more X opens the command menu (cursor on 移動; Down skips the empty 攻撃: Down Down = 情報).
D=$(cd "$(dirname "$0")" && pwd)
"$D/newgame.sh"
for i in $(seq 1 30); do python3 "$D/drive.py" X >/dev/null 2>&1; done   # intro dialogue, chronicle
"$D/hsave.sh" "$D/../../sstates/en_ryoma_map.sav"
if [ -n "$1" ]; then "$D/hshot.sh" "$1"; fi
