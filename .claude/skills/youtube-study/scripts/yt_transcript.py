#!/usr/bin/env python3
"""YouTube 자막 추출 (Transcript Extraction).

yt-dlp로 수동 자막을 우선, 없으면 자동 자막(auto caption)을 받아
transcript.srt / transcript.txt(30초 단위 타임스탬프) / meta.json 으로 저장한다.

사용 예:
    python yt_transcript.py "https://youtu.be/VIDEO_ID" --out yt_study/20261213_VIDEO_ID
    python yt_transcript.py URL --langs ko,en --block 30

종료 코드: 0 성공, 2 자막 없음, 3 yt-dlp 미설치, 4 다운로드 실패
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TS_RE = re.compile(
    r"(?P<s>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(?P<e>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")


def to_sec(ts: str) -> float:
    ts = ts.replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 2:
        parts = ["0"] + parts
    h, m, s = parts
    return int(h) * 3600 + int(m) * 60 + float(s)


def fmt_srt(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_mmss(sec: float) -> str:
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_vtt(text: str) -> list[dict]:
    """VTT를 [{start, end, text}]로 변환. 자동 자막의 '롤링' 중복 줄을 제거한다."""
    segs: list[dict] = []
    last_line = ""
    cur = None
    for raw in text.splitlines():
        line = raw.strip("﻿").rstrip()
        m = TS_RE.search(line)
        if m:
            cur = {"start": to_sec(m["s"]), "end": to_sec(m["e"]), "lines": []}
            segs.append(cur)
            continue
        if raw.strip("\ufeff\r\n") == "":  # 완전히 빈 줄 = 큐(cue) 구분자
            cur = None
            continue
        if cur is None or not line.strip():  # 자동 자막의 공백 placeholder 줄은 건너뜀
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE")):
            continue
        clean = TAG_RE.sub("", line).replace("&nbsp;", " ").replace("&amp;", "&").strip()
        if not clean or clean == last_line:
            continue
        cur["lines"].append(clean)
        last_line = clean
    out = []
    for s in segs:
        if s["lines"]:
            out.append({"start": s["start"], "end": s["end"], "text": " ".join(s["lines"])})
    return out


def write_outputs(segs: list[dict], out: Path, block: int) -> None:
    with (out / "transcript.srt").open("w", encoding="utf-8") as f:
        for i, s in enumerate(segs, 1):
            f.write(f"{i}\n{fmt_srt(s['start'])} --> {fmt_srt(s['end'])}\n{s['text']}\n\n")
    blocks: dict[int, list[str]] = {}
    for s in segs:
        blocks.setdefault(int(s["start"] // block), []).append(s["text"])
    with (out / "transcript.txt").open("w", encoding="utf-8") as f:
        for k in sorted(blocks):
            f.write(f"[{fmt_mmss(k * block)}] {' '.join(blocks[k])}\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="YouTube 자막 추출")
    ap.add_argument("url")
    ap.add_argument("--out", required=True, help="출력 폴더")
    ap.add_argument("--langs", default="ko,en", help="우선순위 순 언어 코드 (기본 ko,en)")
    ap.add_argument("--block", type=int, default=30, help="transcript.txt 묶음 단위(초)")
    ap.add_argument("--cookies-from-browser", default=None,
                    help="봇 차단 시 로컬 PC 브라우저 쿠키 사용 (예: chrome)")
    a = ap.parse_args()

    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        print("[오류] yt-dlp 미설치: pip install -U yt-dlp", file=sys.stderr)
        return 3
    import yt_dlp

    out = Path(a.out)
    (out / "_subs").mkdir(parents=True, exist_ok=True)
    langs = [x.strip() for x in a.langs.split(",") if x.strip()]
    opts = {
        "skip_download": True,
        "writesubtitles": True,       # 수동 자막 우선
        "writeautomaticsub": True,    # 없으면 자동 자막
        "subtitleslangs": langs,
        "subtitlesformat": "vtt",
        "outtmpl": str(out / "_subs" / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    if a.cookies_from_browser:
        opts["cookiesfrombrowser"] = (a.cookies_from_browser,)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(a.url, download=True)
    except Exception as e:  # yt-dlp는 다양한 예외를 던짐
        print(f"[오류] yt-dlp 실패: {e}", file=sys.stderr)
        print("  - 'Sign in to confirm you're not a bot' → 클라우드 IP 차단. 로컬 PC에서 실행하거나 "
              "--cookies-from-browser chrome 사용, 또는 gemini_video.py 경로로 우회", file=sys.stderr)
        return 4

    manual = set((info.get("subtitles") or {}).keys())
    req = info.get("requested_subtitles") or {}
    chosen = None
    for lg in langs:
        if lg in req and req[lg].get("filepath") and Path(req[lg]["filepath"]).exists():
            chosen = lg
            break
    meta = {
        "id": info.get("id"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "upload_date": info.get("upload_date"),
        "duration_sec": info.get("duration"),
        "url": info.get("webpage_url") or a.url,
        "description": (info.get("description") or "")[:3000],
        "chapters": [
            {"start": c.get("start_time"), "title": c.get("title")}
            for c in (info.get("chapters") or [])
        ],
        "subtitle_lang": chosen,
        "subtitle_kind": (None if not chosen else ("manual" if chosen in manual else "auto")),
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if not chosen:
        print("[경고] 자막 없음 → gemini_video.py --mode transcript 로 음성 전사하세요", file=sys.stderr)
        return 2
    segs = parse_vtt(Path(req[chosen]["filepath"]).read_text(encoding="utf-8", errors="replace"))
    if not segs:
        print("[경고] 자막 파일이 비어 있음", file=sys.stderr)
        return 2
    write_outputs(segs, out, a.block)
    print(json.dumps({"ok": True, "lang": chosen, "kind": meta["subtitle_kind"],
                      "segments": len(segs), "title": meta["title"], "out": str(out)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
