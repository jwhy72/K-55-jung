"""Inline the Geist font and the measured beat grid into one self-contained HTML file.

Usage: python3 build_html.py build/beats.json index.html
"""
import base64
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).parent


def main(beats_json, out):
    tpl = (ROOT / "src/index.template.html").read_text(encoding="utf-8")
    font = base64.b64encode((ROOT / "fonts/Geist-Variable.woff2").read_bytes()).decode()
    b = json.load(open(beats_json))
    grid = {"period": b["period"], "loop": b["loop"], "beats": b["beats"], "bpm": b["bpm"]}
    mix = ROOT / "build/mix.wav"
    audio = base64.b64encode(mix.read_bytes()).decode() if mix.exists() else ""
    html = tpl.replace("__FONT_B64__", font).replace("__BEATS_JSON__", json.dumps(grid)).replace("__AUDIO_B64__", audio)
    pathlib.Path(out).write_text(html, encoding="utf-8")
    print(f"wrote {out} ({len(html) / 1024:.0f} KiB), loop {grid['loop']:.4f}s @ {grid['bpm']} BPM")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
