#!/usr/bin/env python3
"""장면 분석용 프레임 추출 (Scene Frame Extraction).

입력: YouTube URL 또는 로컬 영상 파일 (원본은 수정하지 않음)
처리: ffmpeg 장면 전환 감지(scene change) + 최대 간격 보장 샘플링
출력: frames/scene_XXXX.jpg, frames.json, sheets/sheet_XX.jpg(타임코드 표기 콘택트시트)

Claude는 sheets/*.jpg 를 Read 도구로 열어 화면에만 있는 정보(코드, 슬라이드,
UI 메뉴, 수치)를 읽는다.

사용 예:
    python scene_frames.py "https://youtu.be/VIDEO_ID" --out yt_study/20261213_VIDEO_ID
    python scene_frames.py ./lecture.mp4 --out yt_study/20261213_lecture --threshold 0.25 --max-gap 15
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PTS_RE = re.compile(r"pts_time:(?P<t>[0-9.]+)")


def fmt_tc(sec: float) -> str:
    sec_i = int(sec)
    h, r = divmod(sec_i, 3600)
    m, s = divmod(r, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def download(url: str, work: Path, max_height: int, cookies: str | None) -> Path:
    try:
        import yt_dlp
    except ImportError:
        sys.exit("[오류] yt-dlp 미설치: pip install -U yt-dlp")
    opts = {
        # 장면 분석에는 저해상도 영상만 필요 → 용량·시간 절약
        "format": f"bv*[height<={max_height}]/b[height<={max_height}]/wv*/w",
        "outtmpl": str(work / "video.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    if cookies:
        opts["cookiesfrombrowser"] = (cookies,)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return Path(ydl.prepare_filename(info))


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def extract(video: Path, frames_dir: Path, threshold: float, max_gap: int, width: int) -> list[float]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("scene_*.jpg"):
        old.unlink()
    # 첫 프레임 + 장면 전환 + max_gap 초 이상 공백 시 강제 샘플
    sel = (f"select='isnan(prev_selected_t)+gt(scene\\,{threshold})"
           f"+gte(t-prev_selected_t\\,{max_gap})'")
    cmd = [
        "ffmpeg", "-hide_banner", "-nostdin", "-i", str(video),
        "-vf", f"{sel},showinfo,scale={width}:-2",
        "-fps_mode", "vfr", "-q:v", "4", str(frames_dir / "scene_%04d.jpg"),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        # 구버전 ffmpeg는 -fps_mode 미지원 → -vsync 사용
        cmd[cmd.index("-fps_mode")] = "-vsync"
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"[오류] ffmpeg 실패:\n{r.stderr[-1500:]}")
    return [float(m["t"]) for m in PTS_RE.finditer(r.stderr)]


def thin(items: list[dict], max_frames: int) -> list[dict]:
    if len(items) <= max_frames:
        return items
    step = len(items) / max_frames
    keep = {int(i * step) for i in range(max_frames)}
    for i, it in enumerate(items):
        if i not in keep:
            Path(it["path"]).unlink(missing_ok=True)
    return [it for i, it in enumerate(items) if i in keep]


def contact_sheets(items: list[dict], sheets_dir: Path, cols: int = 4, rows: int = 3) -> list[str]:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("[참고] Pillow 미설치 → 콘택트시트 생략 (pip install pillow)", file=sys.stderr)
        return []
    sheets_dir.mkdir(parents=True, exist_ok=True)
    for old in sheets_dir.glob("sheet_*.jpg"):
        old.unlink()
    per = cols * rows
    out = []
    for k in range(0, len(items), per):
        chunk = items[k:k + per]
        ims = [Image.open(it["path"]).convert("RGB") for it in chunk]
        w = max(im.width for im in ims)
        h = max(im.height for im in ims)
        sheet = Image.new("RGB", (w * cols, h * rows), "white")
        d = ImageDraw.Draw(sheet)
        for i, (im, it) in enumerate(zip(ims, chunk)):
            x, y = (i % cols) * w, (i // cols) * h
            sheet.paste(im, (x, y))
            label = f"#{it['index']} {it['timecode']}"
            d.rectangle([x, y, x + 8 * len(label) + 8, y + 16], fill="black")
            d.text((x + 4, y + 2), label, fill="yellow")
        p = sheets_dir / f"sheet_{k // per + 1:02d}.jpg"
        sheet.save(p, quality=85)
        out.append(str(p))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="장면 전환 프레임 추출")
    ap.add_argument("src", help="YouTube URL 또는 로컬 영상 경로")
    ap.add_argument("--out", required=True)
    ap.add_argument("--threshold", type=float, default=0.30, help="장면 전환 민감도 0~1 (낮을수록 많이 뽑음)")
    ap.add_argument("--max-gap", type=int, default=20, help="장면 전환이 없어도 이 초마다 1장 강제 추출")
    ap.add_argument("--max-frames", type=int, default=72, help="최대 프레임 수 (토큰 비용 상한)")
    ap.add_argument("--width", type=int, default=480)
    ap.add_argument("--max-height", type=int, default=480, help="URL 다운로드 해상도 상한")
    ap.add_argument("--keep-video", action="store_true", help="다운로드 영상 보존 (기본 삭제)")
    ap.add_argument("--cookies-from-browser", default=None)
    a = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"[오류] {tool} 미설치")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    downloaded = False
    if re.match(r"https?://", a.src):
        try:
            video = download(a.src, out, a.max_height, a.cookies_from_browser)
        except Exception as e:
            print(f"[오류] 영상 다운로드 실패: {e}\n  → gemini_video.py --mode scenes 로 우회", file=sys.stderr)
            return 4
        downloaded = True
    else:
        video = Path(a.src)
        if not video.exists():
            sys.exit(f"[오류] 파일 없음: {video}")

    duration = probe_duration(video)
    times = extract(video, out / "frames", a.threshold, a.max_gap, a.width)
    files = sorted((out / "frames").glob("scene_*.jpg"))
    if len(times) != len(files):  # showinfo 파싱 실패 대비
        times = (times + [None] * len(files))[: len(files)]
    items = [
        {"index": i + 1, "time_sec": (round(t, 2) if t is not None else None),
         "timecode": fmt_tc(t) if t is not None else "?", "file": f.name, "path": str(f)}
        for i, (f, t) in enumerate(zip(files, times))
    ]
    items = thin(items, a.max_frames)
    sheets = contact_sheets(items, out / "sheets")

    result = {
        "source": a.src,
        "duration_sec": round(duration, 2),
        "threshold": a.threshold,
        "max_gap_sec": a.max_gap,
        "frame_count": len(items),
        "frames": [{k: v for k, v in it.items() if k != "path"} for it in items],
        "sheets": [Path(s).name for s in sheets],
    }
    (out / "frames.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if downloaded and not a.keep_video:
        video.unlink(missing_ok=True)
    print(json.dumps({"ok": True, "frames": len(items), "sheets": len(sheets),
                      "duration_sec": result["duration_sec"], "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
