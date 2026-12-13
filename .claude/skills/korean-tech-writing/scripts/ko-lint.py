#!/usr/bin/env python3
"""한국어 기술문서 문체 린터 (korean-tech-writing skill).

검토의견서·공문·시정지시·보고서의 문장 구조와 표현을 기계적으로 점검한다.
파이썬 표준 라이브러리만 사용한다. 네트워크 접근과 파일 쓰기는 하지 않는다.

입력: 표준입력, 또는 .md / .txt / .docx / .hwpx 파일 (HWP 바이너리는 미지원).
종료 코드: 위반(hard) 건수가 --baseline 을 넘으면 1, 아니면 0. 입력 오류는 2.

판정 규칙: 위반(hard)은 실행을 실패시키고, 권고(advisory)는 실패시키지 않는다.
"""

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

MAX_ZIP_MEMBER = 50 * 1024 * 1024  # 50 MB: 압축 폭탄(zip bomb) 방지용 상한

# ---------------------------------------------------------------------------
# 규칙 정의: (rule_id, 등급, 정규식, 메시지)
# 등급: "hard" = 위반, "advisory" = 권고
# ---------------------------------------------------------------------------
PHRASE_RULES = [
    # --- 모호한 판정 어미 (위반) ---
    ("vague-ending", "hard",
     r"사료(?:됨|된다|되며|되오니|되므로|되어|되나|되는)",
     "모호한 판정 어미. 근거가 있으면 판정형(~기준에 의거 적정함), 없으면 '~보완이 필요함' 또는 '확인 필요'로 쓴다."),
    ("vague-ending", "hard",
     r"(?:여겨지|여겨짐|여겨진|생각되|생각됨|생각된)",
     "주관적 판단 어미. 판정 근거와 판정 결과를 명시한다."),
    ("vague-ending", "hard",
     r"것으로\s?(?:판단|보이|보임|보여|사료)(?:됨|된다|되며|되나|된|함|한다|며|나)?",
     "추정형 판정. 근거가 있으면 '~이므로 적정함', 없으면 '~데이터 보완이 필요함'으로 쓴다."),
    ("vague-ending", "hard",
     r"(?:듯하다|듯함|듯\s함|듯\s하다|것\s?같다|것\s?같음|것\s?같습니다)",
     "추측 어미. 판정 또는 '확인 필요'로 바꾼다."),
    # --- 이중 피동 (위반) ---
    ("double-passive", "hard",
     r"(?:되어지|되어져|되어진|보여지|보여져|보여진|불리워|쓰여지|쓰여져|쓰여진|씌어지)",
     "이중 피동. '되다/보이다/쓰이다' 또는 능동문으로 고친다."),
    # --- 번역투 (위반) ---
    ("translationese", "hard",
     r"것이\s?가능(?:하|함|합|한)",
     "영어 번역투(it is possible to). '~할 수 있다'로 쓴다."),
    ("translationese", "hard",
     r"(?:함에|하는\s?데|에)\s?있어(?:서)?(?=[\s,]|$)",
     "일본어·영어 번역투(~에 있어서). '~할 때', '~에서', '~은/는'으로 쓴다."),
    ("translationese", "hard",
     r"에\s?다름\s?아니",
     "번역투(~에 다름 아니다). '~이다'로 쓴다."),
    # --- 이중 부정 (위반) ---
    ("double-negative", "hard",
     r"(?:지\s?않을\s?수\s?없|없지\s?않|아니지\s?않|않지\s?않|아니라고\s?할\s?수\s?없)",
     "이중 부정. 긍정문으로 바꾼다."),
    # --- 번역투 (권고) ---
    ("translationese-weak", "advisory",
     r"에\s?대(?:해|하여|한)(?:서)?",
     "번역투(about) 가능성. '~을/를', '~의'로 바꿀 수 있는지 확인한다."),
    ("translationese-weak", "advisory",
     r"[을를]\s?통(?:해|하여|한)",
     "번역투(through) 가능성. '~으로', '~에서'로 바꿀 수 있는지 확인한다."),
    ("translationese-weak", "advisory",
     r"(?:회의|시간|협의|간담회|관계|의미|기회)[를을]\s?가(?:지|졌|질|짐)",
     "번역투(have a meeting). '회의하다', '협의하다'처럼 동사로 쓴다."),
    ("translationese-weak", "advisory",
     r"에\s?의(?:해|하여|한)(?!면)",
     "수동 번역투(by). 행위 주체를 주어로 세운 능동문을 검토한다. ('~에 의거'는 해당 없음)"),
    # --- 명사화 (권고) ---
    ("nominalization", "advisory",
     r"(?:검토|점검|확인|시공|조사|시험|측정|보완|조치|협의|교육|관리|분석)[를을]\s?(?:실시|진행|수행|시행)",
     "명사화. '~를 실시한다' 대신 '~한다'(예: 점검을 실시 → 점검)로 쓴다."),
    # --- 추상 부사 (권고) ---
    ("abstract-adverb", "advisory",
     r"(?:대체로|대체적으로|전반적으로|철저히|철저하게|만전을|적절히|적절하게|원활히|원활하게|최대한|가급적|다소|어느\s?정도|상당히|충분히|면밀히)",
     "추상 부사. 기준·수치·방법으로 바꾼다(예: 철저히 관리 → 1일 2회 점검)."),
    # --- 정량 표현 (권고) ---
    ("vague-quantity", "advisory",
     r"(?:약간|다수|일부|상당수|대부분|수\s?개소|여러\s?개소|소량|다량)",
     "비정량 표현. 개소·수량·비율을 수치로 병기한다."),
    # --- 기한 (권고) ---
    ("vague-deadline", "advisory",
     r"(?:조속히|빠른\s?시일|추후|가능한\s?한\s?빨리|차후|적기에)",
     "기한 불명확. 'YYYY. MM. DD.까지'로 명시한다."),
    # --- 예측 근거 (권고) ---
    ("unsupported-forecast", "advisory",
     r"것으로\s?(?:예상|추정|전망)(?:됨|된다|되며|되나|함|한다)?",
     "예측 표현. 근거(산정식·측정값·출처)를 같은 문단에 병기한다."),
    # --- 기준 코드 (권고) ---
    ("code-number", "advisory",
     r"K[DC]S(?!\s?\d{2}\s?\d{2}\s?\d{2})",
     "KDS/KCS 코드 6자리(예: KCS 00 00 00)가 없다. 코드와 항목을 명시하거나 '(조항 확인 필요)'를 붙인다."),
]

# 용어 통일 그룹: 한 문서에서 2개 이상 섞이면 위반
TERM_GROUPS = [
    ("시공 주체", ["시공사", "시공자", "수급인", "계약상대자", "시공업체"]),
    ("발주 주체", ["발주처", "발주자", "발주기관", "발주청"]),
    ("관리 주체", ["건설사업관리단", "건설사업관리기술인", "감리단", "CM단", "감독관"]),
]

MULTI_INSTR = re.compile(r"(?:하고|하며|하되|하여야\s?하며|되며)(?=[\s,])|하여(?=[\s,])(?!\s?주)")
NOUN_CLUSTER = re.compile(r"[가-힣]{13,}")
RAIL_CONTEXT = re.compile(r"운행선|열차\s?운행|선로\s?인접|궤도\s?인접|활선|운행\s?구간")
RAIL_SAFETY = re.compile(r"차단|열차감시원|감시원|낙하|전도|작업\s?시간|작업\s?승인")

LIST_MARKER = re.compile(
    r"^\s*(?:[-*+•·▪○●□■◦]|\d{1,2}[.)]|[가-하][.)]|\(\d{1,2}\)|\([가-하]\)|[①-⑳]|[㉮-㉻])\s+")
DATE_DOTS = re.compile(r"(\d{4})\.\s?(\d{1,2})\.\s?(\d{1,2})\.")
DECIMAL = re.compile(r"(\d)\.(\d)")
SENT_SPLIT = re.compile(r"(?<=[.?!。])\s+")
PLACEHOLDER = "\u2024"  # ONE DOT LEADER: 분할 전에 날짜·소수점의 마침표를 숨긴다

MODES = {"strict": (60, 50), "report": (80, 60)}  # (위반 상한, 권고 상한) 글자 수


# ---------------------------------------------------------------------------
# 입력 읽기
# ---------------------------------------------------------------------------
def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _paragraphs_from_xml(data):
    """docx/hwpx XML에서 문단(p) 단위 텍스트를 뽑는다. 표 안의 중첩 문단도 따로 뽑는다."""
    root = ET.fromstring(data)
    out = []

    def collect(p):
        texts, nested = [], []

        def walk(el):
            for ch in el:
                name = _local(ch.tag)
                if name == "p":
                    nested.append(ch)
                elif name == "t":
                    texts.append(ch.text or "")
                    for sub in ch:  # hwpx: hp:t 안의 탭·줄바꿈 요소 뒤 텍스트
                        texts.append(sub.tail or "")
                elif name in ("tab",):
                    texts.append(" ")
                else:
                    walk(ch)

        walk(p)
        out.append("".join(texts))
        for n in nested:
            collect(n)

    def top(el):
        for ch in el:
            if _local(ch.tag) == "p":
                collect(ch)
            else:
                top(ch)

    top(root)
    return out


def _read_zip_xml(path, members):
    paras = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if members(n)]
        if not names:
            raise ValueError("본문 XML을 찾지 못했다")
        for n in sorted(names):
            info = z.getinfo(n)
            if info.file_size > MAX_ZIP_MEMBER:
                raise ValueError(f"{n}: 압축 해제 크기 {info.file_size} bytes가 상한을 넘는다")
            paras.extend(_paragraphs_from_xml(z.read(n)))
    return paras


def read_input(path):
    """(라인 목록, 단위명) 반환. 단위명은 '줄' 또는 '문단'."""
    low = path.lower()
    if low.endswith(".docx"):
        return _read_zip_xml(path, lambda n: n == "word/document.xml"), "문단"
    if low.endswith(".hwpx"):
        return _read_zip_xml(path, lambda n: re.match(r"Contents/section\d+\.xml$", n)), "문단"
    if low.endswith(".hwp"):
        raise ValueError("HWP 바이너리는 지원하지 않는다. 한글에서 HWPX 또는 DOCX로 저장한다")
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc).splitlines(), "줄"
        except UnicodeDecodeError:
            continue
    raise ValueError("UTF-8/CP949로 해독할 수 없다")


# ---------------------------------------------------------------------------
# 점검
# ---------------------------------------------------------------------------
def iter_text_lines(lines):
    """(줄번호, 본문, 길이검사여부) 생성. 코드블록·머리말·표 구분선은 건너뛴다."""
    in_fence = False
    in_front = bool(lines) and lines[0].strip() == "---"
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if in_front:
            if i > 1 and s == "---":
                in_front = False
            continue
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or not s:
            continue
        if re.fullmatch(r"\|?[\s:\-|]+\|?", s):
            continue
        if s.startswith("#"):
            yield i, line, False
            continue
        if s.startswith("|"):
            yield i, line, False  # 표: 표현만 검사, 길이는 검사하지 않음
            continue
        yield i, line, True


def split_sentences(text):
    """문장 목록 [(시작열, 문장)] 반환. 날짜(2026. 12. 13.)와 소수점은 분할하지 않는다."""
    masked = DATE_DOTS.sub(lambda m: m.group(0).replace(".", PLACEHOLDER), text)
    masked = DECIMAL.sub(lambda m: m.group(1) + PLACEHOLDER + m.group(2), masked)
    out, pos = [], 0
    for part in SENT_SPLIT.split(masked):
        start = masked.find(part, pos)
        pos = start + len(part)
        if part.strip():
            out.append((start, part.replace(PLACEHOLDER, ".")))
    return out


def lint(lines, mode="strict", doc_type=None, disabled=(), unit="줄", max_len=None):
    hard_cap, adv_cap = MODES[mode]
    if max_len:
        hard_cap = max_len
        adv_cap = min(adv_cap, max_len)
    findings = []

    spans = {}  # (줄, 규칙) -> [(시작, 끝)]: 같은 규칙의 겹치는 검출은 1건으로 본다

    def add(line_no, col, rule, sev, msg, match, end=None):
        if rule in disabled:
            return
        if end is not None:
            key = (line_no, rule)
            if any(col <= e and end >= b for b, e in spans.get(key, [])):
                return
            spans.setdefault(key, []).append((col, end))
        findings.append({"line": line_no, "col": col, "rule": rule,
                         "severity": sev, "message": msg, "match": match})

    compiled = [(r, s, re.compile(p), m) for r, s, p, m in PHRASE_RULES]
    body = []
    for no, line, check_len in iter_text_lines(lines):
        body.append(line)
        for rule, sev, rx, msg in compiled:
            for m in rx.finditer(line):
                add(no, m.start() + 1, rule, sev, msg, m.group(0), m.end())
        for m in NOUN_CLUSTER.finditer(line):
            add(no, m.start() + 1, "noun-cluster", "advisory",
                "띄어쓰기 없는 명사 연쇄(13자 이상). 조사·띄어쓰기로 관계를 드러낸다.", m.group(0))
        if not check_len:
            continue
        marker = LIST_MARKER.match(line)
        offset = marker.end() if marker else len(line) - len(line.lstrip())
        for start, sent in split_sentences(line[offset:]):
            s = sent.strip()
            n = len(s)
            col = offset + start + 1
            if n > hard_cap:
                add(no, col, "long-sentence", "hard",
                    f"문장 {n}자. 상한 {hard_cap}자({mode})를 넘는다. 문장을 나눈다.", s[:20] + "…")
            elif n > adv_cap:
                add(no, col, "long-sentence-soft", "advisory",
                    f"문장 {n}자. 권고 {adv_cap}자를 넘는다.", s[:20] + "…")
            if len(MULTI_INSTR.findall(s)) >= 2:
                add(no, col, "multi-instruction", "advisory",
                    "한 문장에 동작이 3개 이상 이어진다. 한 문장에 지시 하나로 나눈다.", s[:20] + "…")

    text = "\n".join(body)

    # 용어 통일
    for label, terms in TERM_GROUPS:
        used = [t for t in terms if t in text]
        if len(used) >= 2:
            add(0, 0, "term-consistency", "hard",
                f"{label} 용어 혼용: {', '.join(used)}. 하나로 통일한다.", "/".join(used))

    # 운행선 안전
    if RAIL_CONTEXT.search(text) and not RAIL_SAFETY.search(text):
        add(0, 0, "rail-safety", "advisory",
            "운행선 인접 작업 언급이 있으나 차단시간·열차감시원·장비 전도·자재 낙하 방지 문구가 없다.", "")

    # 문서 유형별 필수 요소
    if doc_type == "review":
        for key, pat in (("1. 검토 배경 및 목적", r"검토\s?배경|검토\s?목적"),
                         ("2. 관련 기준 및 근거", r"관련\s?기준|근거"),
                         ("3. 현황 및 제출 내용 분석", r"현황|제출\s?내용"),
                         ("4. 종합 검토 의견", r"종합\s?(?:검토\s?)?의견"),
                         ("5. 향후 조치 계획", r"향후\s?조치|유의\s?사항")):
            if not re.search(pat, text):
                add(0, 0, "review-section", "hard", f"검토의견서 목차 누락: {key}", key)
        if not re.search(r"보완\s?후\s?재검토|조건부\s?적정|(?<![부불])적정(?:함|하다|합니다|\s?판정|$|\s)", text):
            add(0, 0, "review-verdict", "hard",
                "판정 누락. '적정 / 조건부 적정 / 보완 후 재검토' 중 하나를 명시한다.", "")
    elif doc_type == "order":
        for key, pat, msg in (
                ("주체", r"시공사|시공자|수급인|계약상대자|현장대리인", "조치 주체(시공사 등)를 명시한다."),
                ("기한", r"\d{4}\s?[.\-년]\s?\d{1,2}\s?[.\-월]\s?\d{1,2}|까지", "조치 기한(YYYY. MM. DD.까지)을 명시한다."),
                ("근거", r"KDS|KCS|시방서|과업지시서|계약|설계도서|기준", "위반 근거(기준·시방·계약 조항)를 명시한다."),
                ("조치", r"하여야\s?한다|하여야\s?함|할\s?것|바랍니다|바람|조치하", "구체적 조치 지시 문장이 없다."),
        ):
            if not re.search(pat, text):
                add(0, 0, f"order-{key}", "hard", f"시정지시 필수 요소 누락({key}): {msg}", key)
    elif doc_type == "letter":
        if not re.search(r"끝\.?\s*$", text.strip()) and "  끝." not in text:
            add(0, 0, "letter-end", "hard", "공문 본문 끝에 '끝.' 표시가 없다.", "")

    findings.sort(key=lambda f: (f["line"], f["col"]))
    return findings


# ---------------------------------------------------------------------------
# 출력
# ---------------------------------------------------------------------------
def report(name, findings, unit, as_json):
    if as_json:
        return
    for f in findings:
        prefix = "문단" if unit == "문단" else ""
        loc = f"{name}:{prefix}{f['line']}:{f['col']}" if f["line"] else f"{name}:문서"
        tag = "위반" if f["severity"] == "hard" else "권고"
        m = f" [{f['match']}]" if f["match"] else ""
        print(f"{loc} {tag} {f['rule']}: {f['message']}{m}")


def selftest():
    cases = [
        ("기초 콘크리트 강도는 적정한 것으로 사료됨.", "vague-ending"),
        ("시험 결과가 보여진다.", "double-passive"),
        ("야간 시공하는 것이 가능하다.", "translationese"),
        ("품질관리에 있어서 중요하다.", "translationese"),
        ("보완하지 않을 수 없다.", "double-negative"),
        ("현장을 철저히 관리한다.", "abstract-adverb"),
        ("점검을 실시한다.", "nominalization"),
        ("KCS 기준에 따른다.", "code-number"),
    ]
    for text, rule in cases:
        got = {f["rule"] for f in lint([text])}
        assert rule in got, (text, rule, got)
    # 통과해야 하는 문장
    clean = ["시공사는 2026. 12. 20.까지 앵커 인발시험 성과표를 제출하여야 한다.",
             "KCS 14 20 10 기준에 의거 적정함.",
             "압축강도 27.5 MPa는 설계기준강도 24 MPa 이상이다."]
    for text in clean:
        got = [f for f in lint([text]) if f["severity"] == "hard"]
        assert not got, (text, got)
    # 날짜·소수점에서 문장을 나누지 않는다
    # "~하여 주시기 바랍니다"는 지시 1개
    assert not any(f["rule"] == "multi-instruction" for f in lint(["점검하고, 결과를 제출하여 주시기 바랍니다."]))
    # 겹치는 검출은 1건
    assert sum(f["rule"] == "vague-ending" for f in lint(["적정한 것으로 사료됨."])) == 1
    assert len(split_sentences("2026. 12. 13. 회의에서 27.5 MPa를 확인함. 끝.")) == 2
    # 긴 문장
    long = "가" * 30 + " " + "나" * 35 + "."
    assert any(f["rule"] == "long-sentence" for f in lint([long]))
    # 용어 혼용
    assert any(f["rule"] == "term-consistency" for f in lint(["시공사는 제출한다.", "수급인은 보완한다."]))
    # 문서 유형
    assert any(f["rule"].startswith("order-") for f in lint(["보완 바람."], doc_type="order"))
    assert not [f for f in lint(["시공사는 KCS 14 20 10에 따라 2026. 12. 20.까지 보완하여야 한다."],
                                doc_type="order") if f["rule"].startswith("order-")]
    assert any(f["rule"] == "letter-end" for f in lint(["제출하여 주시기 바랍니다."], doc_type="letter"))
    assert not any(f["rule"] == "letter-end" for f in lint(["제출하여 주시기 바랍니다.  끝."], doc_type="letter"))
    assert any(f["rule"] == "review-verdict" for f in lint(["검토 배경", "종합 의견: 검토함."], doc_type="review"))
    assert not any(f["rule"] == "review-verdict" for f in lint(["종합 검토 의견: 조건부 적정"], doc_type="review"))
    assert any(f["rule"] == "review-verdict" for f in lint(["종합 검토 의견: 부적정함"], doc_type="review"))
    # 운행선 안전
    assert any(f["rule"] == "rail-safety" for f in lint(["운행선 인접 구간에서 굴착한다."]))
    assert not any(f["rule"] == "rail-safety" for f in lint(["운행선 인접 구간은 차단시간 내 굴착한다."]))
    print("selftest OK")


def main(argv=None):
    ap = argparse.ArgumentParser(description="한국어 기술문서 문체 린터. 파일이 없으면 표준입력을 읽는다.")
    ap.add_argument("files", nargs="*", metavar="FILE", help=".md .txt .docx .hwpx")
    ap.add_argument("--mode", choices=list(MODES), default="strict",
                    help="strict: 위반 60자/권고 50자 (기본), report: 위반 80자/권고 60자")
    ap.add_argument("--type", dest="doc_type", choices=["review", "order", "letter"],
                    help="문서 유형별 필수 요소 점검: review=검토의견서, order=시정지시, letter=공문")
    ap.add_argument("--max-len", type=int, help="문장 길이 위반 상한(글자 수, 공백 포함) 직접 지정")
    ap.add_argument("--baseline", type=int, default=0, metavar="N", help="위반 N건까지 통과 (기본 0)")
    ap.add_argument("--disable", action="append", default=[], metavar="RULES",
                    help="끌 규칙 ID, 쉼표 구분, 반복 가능")
    ap.add_argument("--json", action="store_true", help="JSON 출력")
    ap.add_argument("--selftest", action="store_true", help="내장 테스트 실행")
    a = ap.parse_args(argv)

    if a.selftest:
        selftest()
        return 0

    disabled = {r.strip() for d in a.disable for r in d.split(",") if r.strip()}
    sources = []
    try:
        if a.files:
            for p in a.files:
                lines, unit = read_input(p)
                sources.append((p, lines, unit))
        else:
            sources.append(("<stdin>", sys.stdin.read().splitlines(), "줄"))
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as e:
        print(f"입력 오류: {e}", file=sys.stderr)
        return 2

    total_hard = total_adv = 0
    results = {}
    for name, lines, unit in sources:
        fs = lint(lines, a.mode, a.doc_type, disabled, unit, a.max_len)
        results[name] = fs
        total_hard += sum(f["severity"] == "hard" for f in fs)
        total_adv += sum(f["severity"] == "advisory" for f in fs)
        report(name, fs, unit, a.json)

    if a.json:
        print(json.dumps({"files": results, "hard": total_hard, "advisory": total_adv,
                          "baseline": a.baseline, "mode": a.mode, "type": a.doc_type},
                         ensure_ascii=False, indent=2))
    else:
        print(f"\n위반 {total_hard}건 (허용 {a.baseline}), 권고 {total_adv}건, 모드 {a.mode}"
              + (f", 유형 {a.doc_type}" if a.doc_type else ""))
    return 1 if total_hard > a.baseline else 0


if __name__ == "__main__":
    sys.exit(main())
