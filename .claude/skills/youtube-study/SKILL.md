---
name: youtube-study
description: 유튜브 영상(URL)이나 로컬 영상 파일(mp4 등)을 Claude가 직접 "보고" 공부해 타임스탬프 근거가 달린 학습노트로 정리하고, 필요하면 배운 절차를 전문가 에이전트·스킬로 만든다. 자막 추출 + 장면 프레임 분석 + Gemini 영상 이해 3단 구성. Use when the user gives a YouTube link or video file and asks to 요약, 공부, 강의 정리, 영상 분석, 따라 하기, "이 영상대로 만들어줘", or wants a skill/agent built from a video's know-how.
---

# youtube-study — 영상 학습 자동화 스킬

영상 1편을 **자막(무엇을 말했나) + 장면(무엇을 보여줬나) + Gemini(영상 전체 이해)** 3개 출처로 읽고,
교차 검수(cross-check)를 거쳐 학습노트를 만든다. 요청 시 배운 내용을 전문가 에이전트로 전환한다.

스크립트 경로: 이 파일 기준 `scripts/` (아래 `$S`로 표기).
`S=.claude/skills/youtube-study/scripts` (사용자 전역 설치 시 `~/.claude/skills/youtube-study/scripts`)

## 0. 사전 점검 (1회)

```bash
python3 -c "import yt_dlp" 2>/dev/null || pip install -U yt-dlp
which ffmpeg ffprobe
test -n "$GEMINI_API_KEY" && echo "Gemini OK" || echo "Gemini 키 없음"
```

| 구성요소 | 용도 | 없을 때 |
|---|---|---|
| yt-dlp | 자막·저해상도 영상 다운로드 | 2·3단계 생략 → Gemini 경로 사용 |
| ffmpeg | 장면 전환 프레임 추출 | 3단계 생략 |
| GEMINI_API_KEY | 영상 직접 분석, 무자막 영상 전사 | 자막+프레임만으로 진행, 노트에 "Gemini 미사용" 명시 |
| Pillow | 콘택트시트(프레임 모음 이미지) | 개별 프레임을 직접 Read |

Gemini 키는 Google AI Studio(aistudio.google.com) > Get API key 에서 무료 발급.
키를 채팅에 붙여넣게 하지 말 것. 사용자가 셸 환경변수로 설정하도록 안내한다.

## 1. 입력 판별 · 작업 폴더

- 출력 폴더: `yt_study/<YYYYMMDD>_<videoID 또는 파일명>/` (오늘 날짜)
- 재생목록·여러 URL: 영상별 폴더를 따로 만들고 마지막에 통합노트 1개 작성
- 로컬 파일: **원본은 복사·수정하지 않고 경로만 읽는다**
- 60분 초과 영상: Gemini는 `--start/--end`로 20~30분 구간 분할, `--low-res` 사용

## 2. 자막 추출 (말한 내용)

```bash
python3 $S/yt_transcript.py "<URL>" --out yt_study/<폴더>
```
- 산출: `transcript.txt`(30초 블록 `[mm:ss]`), `transcript.srt`, `meta.json`(제목·채널·챕터·설명란)
- 수동 자막 > 자동 자막 순. `meta.json`의 `subtitle_kind`가 `auto`면 고유명사·수치 오인식 가능성을 노트에 표기
- 종료코드 2(자막 없음) → 4단계 `--mode transcript`로 전사
- 종료코드 4(봇 차단 "Sign in to confirm…") → 클라우드 IP 차단. 로컬 PC에서 `--cookies-from-browser chrome` 또는 Gemini 경로로 우회
- 로컬 파일은 이 단계 생략 (4단계 transcript 모드 사용)

## 3. 장면 분석 (보여준 내용)

```bash
python3 $S/scene_frames.py "<URL 또는 파일경로>" --out yt_study/<폴더>
```
- 산출: `frames/scene_XXXX.jpg`, `frames.json`(프레임별 시각), `sheets/sheet_XX.jpg`(12컷 콘택트시트, 컷마다 `#번호 mm:ss`)
- **Claude가 `sheets/*.jpg`를 Read 도구로 모두 열어** 화면에만 있는 정보를 읽는다:
  코드·명령어, 메뉴 경로, 파일명, 슬라이드 수치, 도표. 원문 철자 그대로 `scenes.md`에 기록
  (`| #번호 | mm:ss | 화면 유형 | 화면 속 텍스트 | 의미 |`)
- 조정: 슬라이드 강의는 `--threshold 0.2`, 화면 변화가 많은 숏폼은 `--max-gap 5`, 토큰 절약은 `--max-frames 36`
- 다운로드 영상은 기본 삭제(`--keep-video`로 보존). 프레임은 개인 학습용으로만 사용

## 4. Gemini 영상 이해 (영상 전체)

```bash
python3 $S/gemini_video.py --url "<URL>"  --mode study      --out yt_study/<폴더>/gemini_study.md
python3 $S/gemini_video.py --file <경로>   --mode transcript --out yt_study/<폴더>/gemini_transcript.md
```
- 모드: `study`(구조화 요약, 기본) / `transcript`(타임스탬프 전사) / `scenes`(화면 전환표) / `custom --prompt "..."`
- YouTube URL은 다운로드 없이 Gemini가 직접 읽음 → yt-dlp 차단 환경의 1순위 우회로. **공개 영상만** 가능
- 모델명: `GEMINI_MODEL` 환경변수 또는 `--model`. 404면 AI Studio에서 현재 모델명 확인
- `--dry-run`으로 요청 본문만 확인 가능 (키 불필요)

## 5. 교차 검수 (검수 절차 — 생략 금지)

세 출처(자막 T / 화면 S / Gemini G)를 대조해 `claims` 표를 만든다.

| # | 주장·절차 | 근거 시각 | T | S | G | 판정 |
|---|---|---|---|---|---|---|

판정 규칙:
- **확인**: 2개 이상 출처 일치
- **단일출처**: 1개 출처만 → 노트에 `(단일출처: T/S/G)` 표기
- **불일치**: 출처 간 수치·명령어가 다름 → 화면(S) 원문 우선, 차이를 노트에 명시
- **확인 필요**: 영상 밖 사실(가격, 무료 한도, 최신 버전, 법·약관)은 영상 주장만으로 확정하지 않는다
- Gemini 요약에만 있고 자막·화면에 근거가 없는 문장은 환각(hallucination) 의심 → 삭제 또는 "확인 필요"
- 마케팅성 주장("엄청 앞서 있다", "딱 3개면 된다")은 사실과 분리해 `과장·홍보성 주장` 항목에 둔다

## 6. 학습노트 작성

`references/note_template.md` 형식으로 `yt_study/<폴더>/<YYYYMMDD>_<주제>_학습노트.md` 작성.
필수: TL;DR 3줄, 단계별 절차(타임스탬프·명령어 원문), 도구·비용 표, 검수표, 한계·리스크, 따라 하기 체크리스트.

전문분야 영상(토목·철도·안전 등)은 영상 내용을 **비공식 출처**로 분류한다.
설계·시공 판단 근거는 KDS·KCS·공사시방서가 우선이며, 영상 속 수치·기준 조항은 원문 대조 전까지 "확인 필요"로 둔다.

## 7. (요청 시) 전문가 에이전트·스킬로 전환

사용자가 "이걸로 에이전트/스킬 만들어줘", "전담 비서 짜줘"라고 하면:
1. 학습노트의 **검수 '확인' 항목만** 절차로 채택 (단일출처·확인 필요 항목은 제외 또는 주석)
2. `references/agent_template.md`로 초안 작성 → 목적·입력·절차·검수 체크리스트·금지사항·출력형식 포함
3. 저장 위치: 서브에이전트 `.claude/agents/<이름>.md`, 스킬 `.claude/skills/<이름>/SKILL.md`
4. 원본 영상 URL·작성일을 출처로 남기고, 사용자 검토 후 확정

## 산출물 요약

```
yt_study/20261213_<id>/
├─ meta.json  transcript.txt  transcript.srt      # 2단계
├─ frames/  frames.json  sheets/  scenes.md       # 3단계
├─ gemini_study.md (gemini_transcript.md)          # 4단계
└─ 20261213_<주제>_학습노트.md                      # 5~6단계
```

## 유의사항

- 저작권: 자막·프레임·전사문은 개인 학습용. 재배포·영상 재가공 업로드 금지. YouTube 약관상 다운로드 제한 → 장면 분석은 저해상도·임시 다운로드 후 삭제가 기본
- Gemini 무료 티어: 입력 데이터가 Google 서비스 개선에 쓰일 수 있음(약관 확인 필요). 사내·비공개 영상은 `--file` 업로드 금지 또는 유료 티어 사용
- 비공개·연령제한·멤버십 영상은 Gemini URL 분석 불가
- 한도·가격·모델명은 수시로 바뀜 → 노트에 "확인 필요"로 남기고 AI Studio에서 확인
