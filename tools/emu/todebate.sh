#!/bin/bash
# todebate.sh [out.png] : from sstates/en_ryoma_map.sav (first map turn, 1858/6/19 Eve, cursor on 移動;
# this build's state) walk Ryōma to Kondō Chōjirō (0xa8, tile (0,4)) and open an ideology debate with him
# (~3 min). In the debate: X plays / discards the selected card, Square passes ("no card to play"),
# Triangle shows the Result window (estimate). Check positions with
# `ram.py read 0x800cb13c 2` (byte 1 = x << 4 | y) if the route drifts.
D=$(cd "$(dirname "$0")" && pwd); R=$(cd "$D/../.." && pwd)
"$D/restart.sh" "$R/sstates/en_ryoma_map.sav" >/dev/null 2>&1
python3 "$D/drive.py" X >/dev/null                                  # move mode
for k in Left Left Left Left; do HOLD=60 "$D/hpress.sh" /dev/null $k w w; done
python3 "$D/drive.py" X >/dev/null                                  # (0,1), Night; menu open
python3 "$D/drive.py" X >/dev/null                                  # move mode again
for k in Down Down Down; do HOLD=60 "$D/hpress.sh" /dev/null $k w w; done
python3 "$D/drive.py" X >/dev/null                                  # (0,4), 6/20 Morn; no menu
python3 "$D/drive.py" Z >/dev/null                                  # menu
HOLD=60 "$D/hpress.sh" /dev/null Down w Down w                      # 説得
python3 "$D/drive.py" X X X X X X X X >/dev/null                    # 説得, 思想, list, Whom?, dialogue
if [ -n "$1" ]; then "$D/hshot.sh" "$1"; fi
