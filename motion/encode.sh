#!/usr/bin/env bash
# Blend 4 subframes per frame (tmix) -> 60 fps, mux the beat-locked mix.
set -euo pipefail
cd "$(dirname "$0")"
FR=${1:-build/frames}
OUT=${2:-out/one-shape.mp4}
mkdir -p "$(dirname "$OUT")"
ffmpeg -loglevel error -stats -y \
  -framerate 240 -i "$FR/%06d.png" -i build/mix.wav \
  -filter_complex "[0:v]tmix=frames=4:weights='1 1 1 1',select='eq(mod(n\,4)\,3)',setpts=N/(60*TB),format=yuv420p[v]" \
  -map "[v]" -map 1:a -r 60 -c:v libx264 -preset slow -crf 15 -profile:v high -movflags +faststart \
  -c:a aac -b:a 256k -shortest "$OUT"
echo "wrote $OUT"
