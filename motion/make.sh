#!/usr/bin/env bash
# Full pipeline. Pass your own song as $1 (WAV) to replace the generated one.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build out
SONG=${1:-}
if [ -z "$SONG" ]; then python3 audio/gen_music.py build/song.wav; SONG=build/song.wav; fi
python3 audio/analyze_beats.py "$SONG" build/beats.json 28
python3 audio/mix.py "$SONG" build/beats.json src/cues.json build/mix.wav
python3 build_html.py build/beats.json index.html
node render.cjs beats index.html build/beats          # 1 frame per beat: review before the full render
node render.cjs check index.html build/check          # loop seam + statelessness
rm -rf build/frames && node render.cjs full index.html build/frames 60 4 4
./encode.sh build/frames out/one-shape.mp4
