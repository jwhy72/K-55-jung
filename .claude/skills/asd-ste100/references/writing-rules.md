# ASD-STE100 작성 규칙 — 요약 및 출처

> 원본 `original/writing-rules.en.md`(v0.4.1)의 한국어 번역본이다. 인용문과 영문 예문은 원문을 유지한다.

이 문서는 ASD-STE100(간이기술영어, Simplified Technical English)의 공개된 공식 설명을 요약한다. 규칙 *범주*를 의역한 것이며, 표준 본문이나 약 900단어 사전을 그대로 싣지 않는다. 공식 문서는 공식 사이트에서 무료 다운로드를 신청해 받는다.

## ASD-STE100 개요

ASD-STE100은 통제 자연어(controlled natural language)다. 1986년 지금의 ASD(유럽항공우주방위산업협회, AeroSpace and Defense Industries Association of Europe)가 처음 발행했다(당시 AECMA Document PSC-85-16598). 계기는 유럽 항공사들의 요청이었다. 대부분 비원어민 인력이었던 이들은 잘못 읽힐 수 없는 정비 문서가 필요했다. 항공기에서 지시를 잘못 읽으면 인명 사고로 이어지기 때문이다. 표준 관리는 STE 유지관리그룹(STEMG, Simplified Technical English Maintenance Group)이 맡는다. Issue 6(2013년)부터 무료 다운로드가 가능하다. 현행판은 Issue 9(2025년 1월)다.

## 구성

- **9개 절, 53개 작성 규칙** — 단어 선택, 문법, 문장 구조, 문체를 다룬다.
- **사전** — 승인 단어 약 900개. 단어마다 의미 1개, 품사 1개로 제한한다. 대체어를 제시한 비권장 단어 약 1,200개를 함께 싣는다.
- **용어 허용 규정** — 기관은 기본 약 900단어 외에 자체 승인 기술 명사·동사 사전을 정의할 수 있다. 기본 사전이 다루지 못하는 분야 어휘가 대상이다.

## 규칙 범주(의역)

**단어 선택**
- 승인 단어를 승인된 의미와 품사로만 쓴다.
- 단어 하나는 의미 하나에만 대응한다. 사전상 뜻이 여러 개인 단어를 문맥으로 구분하게 하지 않는다.
- 격식 있거나 드문 동의어보다 평이하고 짧고 흔한 단어를 쓴다.
- 동작은 승인 동사로 표현하고, 그 동사에서 파생한 명사로 표현하지 않는다(Rule 3.7).
- 동사와 전치사를 붙여 구동사를 만들지 않는다(Rule 9.3). 구동사의 의미는 구성 단어로 예측할 수 없다. 비원어민 독자와 번역 시스템 모두 잘못 처리한다.

**동사 형태**
- 허용 형태: 부정사, 명령형, 단순 현재, 단순 과거, 단순 미래, 형용사로만 쓰는 과거분사.
- 현재완료, 과거완료, 그 밖의 복합·조동사 구문은 금지한다. "We have received"는 불허, "We received"는 허용한다.
- "-ing" 형태는 기술 명사이거나 기술 명사의 일부일 때만 허용한다. 동사 형태로는 쓰지 않는다.

**태(Voice)**
- 절차문과 지시문은 능동태가 필수다.
- 수동태는 설명문에서만 허용한다. 그것도 행위자를 정말 모르거나 독자에게 무관할 때로 한정한다.

**문장 구조**
- 한 문장에 지시 하나.
- 절차·지시문은 문장당 약 20단어 이하, 설명문은 약 25단어 이하.
- 문장을 줄이려고 동사, 주어, 관사를 생략하지 않는다. 표준은 이런 생략이 명료함이 아니라 모호성을 만든다고 명시적으로 경고한다.
- 명사 연쇄(수식어로 쌓은 명사 나열)는 3단어가 상한이다.
- 세미콜론은 일절 허용하지 않는다(Rule 8.1): "You can use all standard English punctuation marks but not the semicolon (;)." 대신 문장을 나눈다. 엠 대시를 포함한 다른 표준 문장부호는 모두 허용한다.

**문단과 문서 구조**
- 문단당 주제 1개.
- 문단당 약 6문장 이하.
- 순서, 조건, 복잡한 열거는 산문에 묻지 말고 세로 목록(번호 또는 글머리)으로 쓴다.

**안전 지시**
- 안전 관련 지시는 문장 중간에 묻지 말고, 명확한 명령이나 조건으로 시작한다.

## 이 스킬이 STE를 에이전트 출력에 적용하는 이유

STE는 추가 질문을 할 수 없는 독자의 모호성을 없애려고 만들었다. 활주로에서 매뉴얼만 보고 일하며 작성자에게 연락할 수 없는 기술자가 그 독자다. 다른 에이전트의 출력, 도구 설명, 시스템 메시지를 해석하는 AI 에이전트도 같은 처지다. "이 수동태 문장은 호출자가 X를 한다는 뜻인가, 피호출자가 X를 한다는 뜻인가?"를 물어볼 통로가 없다. 정비사를 체결 토크 사양 오독에서 지키는 규칙이, 후속 에이전트를 지시 오독에서도 지킨다.

## 출처

- [ASD-STE100 공식 사이트](https://www.asd-ste100.org/)
- [ASD-STE100 — About STE](https://www.asd-ste100.org/about_STE.html)
- [ASD Europe — Simplified Technical English](https://www.asd-europe.org/standards-specifications/simplified-technical-english/)
- [Simplified Technical English — Wikipedia](https://en.wikipedia.org/wiki/Simplified_Technical_English)
- [TechScribe — ASD-STE100 Simplified Technical English](https://www.techscribe.co.uk/techw/asd-simplified-technical-english.htm)
- [SKYbrary — Simplified Technical English (STE)](https://skybrary.aero/articles/simplified-technical-english-ste)
