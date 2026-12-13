#!/usr/bin/env python3
"""Gemini API로 영상 직접 분석 (Video Understanding).

- YouTube URL: 다운로드 없이 Gemini가 서버에서 직접 영상·음성을 읽음 (공개 영상만)
- 로컬 파일: Files API로 업로드 후 분석 (mp4/mov/webm 등)

API 키: 환경변수 GEMINI_API_KEY (또는 GOOGLE_API_KEY). 키는 절대 출력·저장하지 않는다.
모델:  --model 또는 환경변수 GEMINI_MODEL. 사용 가능 모델명은 Google AI Studio에서 확인.

표준 라이브러리만 사용 (pip 설치 불필요).

사용 예:
    python gemini_video.py --url "https://youtu.be/ID" --mode study --out yt_study/X/gemini_study.md
    python gemini_video.py --file ./reel.mp4 --mode transcript --out yt_study/X/gemini_transcript.md
    python gemini_video.py --url URL --mode custom --prompt "3분~5분 구간의 명령어만 뽑아줘" --start 180 --end 300
    python gemini_video.py --url URL --mode study --dry-run   # 요청 본문만 확인
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://generativelanguage.googleapis.com"
DEFAULT_MODEL = "gemini-2.5-flash"  # 모델명은 수시로 바뀜 → GEMINI_MODEL 환경변수로 덮어쓰기

PROMPTS = {
    "study": """이 영상을 학습 자료로 분석해 한국어 Markdown으로 정리하라. 추측 금지, 영상에 없는 내용은 쓰지 말 것.

## 1. 한 줄 요약
## 2. 화자의 핵심 주장 (주장마다 [mm:ss] 타임스탬프)
## 3. 단계별 실행 절차 (번호, 각 단계에 필요한 도구·명령·설정값, [mm:ss])
## 4. 화면에만 나온 정보 (코드, 명령어, 메뉴 경로, 파일명, 수치 — 원문 그대로)
## 5. 언급된 도구·서비스·비용 조건 (표: 이름 | 용도 | 무료/유료 | 타임스탬프)
## 6. 근거가 약하거나 과장된 주장 (마케팅 문구, 검증 안 된 효과)
## 7. 판독 불확실 구간 (들리지 않거나 화면이 흐린 부분, [mm:ss])""",
    "transcript": """이 영상의 음성을 원어 그대로 전사(transcribe)하라.
형식: 한 줄에 하나씩 `[mm:ss] 발화 내용`. 화면 자막(burned-in caption)이 음성과 다르면 `(화면: ...)`로 병기.
요약·의역 금지. 알아들을 수 없는 부분은 `[불명확]`.""",
    "scenes": """이 영상의 화면 전환을 시간순으로 기록하라. 한국어 Markdown 표로 출력:
| 시각 [mm:ss] | 화면 유형(인물/슬라이드/코드/UI/그래픽) | 화면 속 텍스트(원문) | 의미 |
코드·명령어·URL·메뉴명은 철자 그대로 옮길 것.""",
}


def ssl_ctx() -> ssl.SSLContext:
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=ca) if ca and Path(ca).exists() else ssl.create_default_context()


def http(method: str, url: str, key: str, body: bytes | None = None, headers: dict | None = None,
         timeout: int = 600, retries: int = 4):
    h = {"x-goog-api-key": key}
    h.update(headers or {})
    delay = 5
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx()) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            data = e.read()
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                print(f"[재시도] HTTP {e.code} → {delay}s 대기 ({attempt + 1}/{retries})", file=sys.stderr)
                time.sleep(delay)
                delay *= 2
                continue
            msg = data.decode("utf-8", "replace")[:1500]
            hint = {
                400: "요청 형식 오류 또는 비공개/연령제한 영상. 모델명·URL 확인",
                403: "API 키 권한 없음 또는 해당 지역/모델 사용 불가",
                404: "모델명이 없음 → GEMINI_MODEL 확인 (AI Studio 모델 목록)",
                429: "무료 할당량(rate limit/일일 한도) 초과 → 잠시 후 재시도 또는 구간(--start/--end) 분할",
            }.get(e.code, "")
            sys.exit(f"[오류] HTTP {e.code}: {hint}\n{msg}")
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(delay)
                delay *= 2
                continue
            sys.exit(f"[오류] 네트워크: {e.reason} (generativelanguage.googleapis.com 접근 허용 여부 확인)")
    raise RuntimeError("unreachable")


def upload_file(path: Path, key: str) -> dict:
    """Files API resumable 업로드 → ACTIVE 상태까지 대기."""
    size = path.stat().st_size
    mime = mimetypes.guess_type(path.name)[0] or "video/mp4"
    _, hdr, _ = http(
        "POST", f"{API}/upload/v1beta/files", key,
        body=json.dumps({"file": {"display_name": path.name}}).encode(),
        headers={
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(size),
            "X-Goog-Upload-Header-Content-Type": mime,
            "Content-Type": "application/json",
        },
    )
    up_url = {k.lower(): v for k, v in hdr.items()}.get("x-goog-upload-url")
    if not up_url:
        sys.exit("[오류] 업로드 URL 발급 실패")
    _, _, data = http(
        "POST", up_url, key, body=path.read_bytes(),
        headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize",
                 "Content-Length": str(size)},
    )
    f = json.loads(data)["file"]
    print(f"[업로드] {f.get('name')} ({size / 1e6:.1f} MB) 처리 대기…", file=sys.stderr)
    for _ in range(120):  # 최대 약 10분
        if f.get("state") == "ACTIVE":
            return f
        if f.get("state") == "FAILED":
            sys.exit("[오류] Gemini 측 영상 처리 실패")
        time.sleep(5)
        _, _, data = http("GET", f"{API}/v1beta/{f['name']}", key)
        f = json.loads(data)
    sys.exit("[오류] 영상 처리 시간 초과")


def main() -> int:
    ap = argparse.ArgumentParser(description="Gemini 영상 분석")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url", help="공개 YouTube URL")
    src.add_argument("--file", help="로컬 영상 파일")
    ap.add_argument("--mode", choices=["study", "transcript", "scenes", "custom"], default="study")
    ap.add_argument("--prompt", help="custom 모드 프롬프트 (또는 다른 모드 뒤에 덧붙일 지시)")
    ap.add_argument("--model", default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL))
    ap.add_argument("--start", type=int, help="분석 시작 초 (긴 영상 분할용)")
    ap.add_argument("--end", type=int, help="분석 종료 초")
    ap.add_argument("--low-res", action="store_true", help="저해상도 처리로 토큰 절감 (긴 영상)")
    ap.add_argument("--out", help="결과 Markdown 경로 (없으면 표준출력)")
    ap.add_argument("--dry-run", action="store_true", help="API 호출 없이 요청 본문 출력")
    a = ap.parse_args()

    if a.mode == "custom" and not a.prompt:
        ap.error("--mode custom 은 --prompt 필요")
    prompt = a.prompt if a.mode == "custom" else PROMPTS[a.mode] + (f"\n\n추가 지시: {a.prompt}" if a.prompt else "")

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key and not a.dry_run:
        sys.exit("[오류] GEMINI_API_KEY 미설정. Google AI Studio(aistudio.google.com) > Get API key 에서 발급")

    if a.url:
        file_part = {"fileData": {"fileUri": a.url}}
    elif a.dry_run:
        file_part = {"fileData": {"fileUri": "<upload-after-run>", "mimeType": "video/mp4"}}
    else:
        p = Path(a.file)
        if not p.exists():
            sys.exit(f"[오류] 파일 없음: {p}")
        f = upload_file(p, key)
        file_part = {"fileData": {"fileUri": f["uri"], "mimeType": f.get("mimeType", "video/mp4")}}

    if a.start is not None or a.end is not None:
        vm = {}
        if a.start is not None:
            vm["startOffset"] = f"{a.start}s"
        if a.end is not None:
            vm["endOffset"] = f"{a.end}s"
        file_part["videoMetadata"] = vm

    body = {
        "contents": [{"role": "user", "parts": [file_part, {"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    if a.low_res:
        body["generationConfig"]["mediaResolution"] = "MEDIA_RESOLUTION_LOW"

    if a.dry_run:
        print(json.dumps({"model": a.model, "body": body}, ensure_ascii=False, indent=2))
        return 0

    t0 = time.time()
    _, _, data = http(
        "POST", f"{API}/v1beta/models/{a.model}:generateContent", key,
        body=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
    )
    res = json.loads(data)
    cands = res.get("candidates") or []
    if not cands:
        sys.exit(f"[오류] 응답 없음 (차단 사유: {res.get('promptFeedback')})")
    text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
    usage = res.get("usageMetadata", {})
    header = (f"<!-- source: {a.url or a.file} | model: {a.model} | mode: {a.mode} | "
              f"tokens in/out: {usage.get('promptTokenCount')}/{usage.get('candidatesTokenCount')} | "
              f"{time.time() - t0:.0f}s | finish: {cands[0].get('finishReason')} -->\n\n")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(header + text, encoding="utf-8")
        print(json.dumps({"ok": True, "out": a.out, "usage": usage}, ensure_ascii=False))
    else:
        print(header + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
