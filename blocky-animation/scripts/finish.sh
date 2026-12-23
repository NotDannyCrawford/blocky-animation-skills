#!/bin/sh
# Frames -> picture.mp4 -> captions + bleep -> optional background music.
#   sh finish.sh <episode dir> <frames dir> [music file]
# Writes <episode>/picture.mp4, final.mp4, final-bleeped.mp4 and, with music,
# final-music.mp4 and final-music-bleeped.mp4. One ffmpeg at a time.
set -e
EP="$1"; FR="$2"; MUSIC="$3"; HERE="$(cd "$(dirname "$0")" && pwd)"
wait_ff() { while pgrep -x ffmpeg >/dev/null; do sleep 5; done; }

wait_ff
ffmpeg -y -loglevel error -framerate 30 -i "$FR/f_%04d.jpg" -c:v libx264 -crf 19 -pix_fmt yuv420p -color_range tv "$EP/picture.mp4"
python3 "$HERE/captions.py" "$EP"

if [ -n "$MUSIC" ]; then
  for n in final final-bleeped; do
    D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$EP/$n.mp4")
    FS=$(python3 -c "print(max(0, $D - 1.5))")
    out="$EP/$(echo $n | sed 's/final/final-music/').mp4"
    wait_ff
    ffmpeg -y -loglevel error -i "$EP/$n.mp4" -i "$MUSIC" -filter_complex \
      "[1:a]volume=0.22,afade=t=out:st=$FS:d=1.5[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]" \
      -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -t "$D" "$out"
    echo "wrote $out"
  done
fi
