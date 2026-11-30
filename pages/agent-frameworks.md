---
layout: page
title: "에이전트 프레임워크 비교: DSPy, LangGraph, Temporal"
permalink: /coding/agent-frameworks/
nav_exclude: true
---

[English version](/coding/agent-frameworks/en/)

> 하나의 “이메일에서 일정을 찾아 캘린더에 추가하기” 예제로 세 프레임워크의 역할을 구분해 본다.

**학습 목표:** DSPy의 선언적 LLM 프로그래밍, LangGraph의 상태 기반 흐름, Temporal의 장애 복구 가능한 실행을 연결해서 설명할 수 있다.

이 글은 로컬 `lecture5.ipynb`를 그대로 옮긴 문서가 아니다. 코드를 실행하기 전에 구조를 이해하고, 일부를 가린 뒤 직접 다시 작성할 수 있도록 재구성한 학습 가이드다.

---

## 먼저 보는 한 장 요약

| 도구 | 핵심 질문 | 이 예제에서 맡는 일 |
| --- | --- | --- |
| DSPy | LLM의 입출력과 추론을 어떻게 선언하고 개선할까? | 이메일에서 일정 추출, 이모지 선택, 프롬프트 최적화 |
| LangGraph | 여러 단계를 어떤 상태와 분기로 연결할까? | 추출 → 조건 판단 → 이모지 → 캘린더 추가 |
| Temporal | 프로세스가 실패해도 작업을 어떻게 이어갈까? | Activity 재시도, 실행 기록, 서버 타이머, Workflow 복구 |

세 도구는 경쟁 관계라기보다 서로 다른 층을 담당한다.

```text
사용자 요청
   │
   ▼
DSPy: LLM 작업의 입력·출력·추론 방식
   │
   ▼
LangGraph: 상태를 공유하는 단계와 조건부 경로
   │
   ▼
Temporal: 재시도와 기록을 포함한 오래 살아남는 실행
```

## 공통 예제의 흐름

입력은 이메일 한 통이다. 일정 정보가 모두 발견되면 적절한 이모지를 고르고 캘린더에 저장한다. 일정이 아니면 아무것도 추가하지 않는다.

```text
email
  ↓
[일정 추출]
  ├─ 일정 없음 ─────────────→ 종료
  └─ 일정 있음
       ↓
    [이모지 선택]
       ↓
    [캘린더 추가] ──────────→ 완료
```

여기서 중요한 데이터는 `event_name`, `date`, `start`, `duration_minutes`다. 문자열 한 덩어리로 받지 않고 타입이 있는 구조로 받으면 이후 단계가 예측 가능해진다.

## 1. DSPy: 프롬프트보다 입출력을 먼저 선언하기

### Signature

Signature는 LLM 작업의 계약이다. `message -> response`처럼 간단히 쓰거나, 복잡한 경우 클래스로 필드와 타입을 정의한다.

```python
import datetime as dt
import dspy

class ExtractEvent(dspy.Signature):
    """Extract event details from an email."""

    email: str = dspy.InputField()
    event_name: str | None = dspy.OutputField()
    date: dt.date | None = dspy.OutputField()
    start: dt.time | None = dspy.OutputField(desc="24-hour clock")
    duration_minutes: int | None = dspy.OutputField()
```

핵심은 프롬프트 문장을 직접 길게 만드는 대신 “무엇을 받고 무엇을 내보낼지”를 먼저 정의하는 것이다. DSPy가 이 선언을 모델에 전달할 프롬프트로 바꾼다.

### Module

`Predict`와 `ChainOfThought`는 같은 Signature를 서로 다른 방식으로 실행한다. 여러 Module과 일반 Python 분기를 조합하면 더 큰 프로그램이 된다.

```python
class UpdateCalendarFromEmail(dspy.Module):
    def __init__(self):
        self.extract = dspy.ChainOfThought(ExtractEvent)
        self.pick_emoji = dspy.ChainOfThought(PickEmoji)

    def forward(self, email: str):
        details = self.extract(email=email)
        if not (details.event_name and details.date and details.start):
            return dspy.Prediction(status="no event found")

        emoji = self.pick_emoji(event_name=details.event_name).emoji
        # 캘린더 저장 후 결과 반환
```

LLM이 모든 흐름을 결정하도록 맡기지 않고, 데이터가 부족하면 종료하는 규칙은 Python으로 명시한다.

### Optimizer

GEPA는 모델 가중치를 학습시키는 도구가 아니다. 예제와 평가 함수의 피드백을 이용해 Signature의 지시문을 개선한다.

```text
학습 예제 + 정답
       ↓
현재 프로그램 실행
       ↓
metric: date/start/duration 비교
       ↓
오류 피드백을 보고 instructions 수정
```

최적화 전후를 비교할 때는 같은 평가 세트를 사용해야 한다. 학습에 쓴 데이터로 다시 평가하면 실제 일반화 성능을 알기 어렵다.

### Agent

`dspy.ReAct(..., tools=...)`는 모델이 생각하고 도구를 호출하고 결과를 관찰하는 과정을 반복한다. 정해진 파이프라인과 달리, 어떤 도구가 필요한지를 실행 중에 모델이 선택한다.

## 2. LangGraph: State, Node, Edge로 흐름 보이기

LangGraph에서는 모든 단계가 공유하는 데이터를 State로 정의한다.

```python
from typing import TypedDict

class State(TypedDict):
    email: str
    details: EventDetails | None
```

Node는 State를 읽고 변경된 부분만 반환한다.

```python
def extract_node(state: State):
    details = extract_llm.invoke(state["email"])
    return {"details": details}
```

Edge는 실행 순서를 만든다.

```python
builder.add_edge(START, "extract")
builder.add_edge("extract", END)
```

### Conditional Edge

일정이 있을 때만 다음 단계로 보내려면 라우팅 함수를 둔다.

```python
def route(state: CalendarState):
    details = state["details"]
    if details.event_name and details.date and details.start:
        return "pick_emoji"
    return END
```

이 구조의 장점은 “어떤 조건에서 어느 경로를 타는가”가 그래프와 코드에 드러난다는 점이다. 반대로 Agent는 실행 중 모델이 경로를 고르므로 더 유연하지만 결과를 예측하기 어렵다.

| Workflow | Agent |
| --- | --- |
| 개발자가 단계와 분기를 정함 | 모델이 다음 행동과 도구를 선택함 |
| 반복 가능한 업무에 적합 | 요청 형태가 다양한 업무에 적합 |
| 테스트와 추적이 비교적 쉬움 | 유연하지만 비용과 행동 범위를 통제해야 함 |

## 3. Temporal: 실패해도 이어지는 실행 만들기

Temporal에서는 코드를 Workflow와 Activity로 나눈다.

- **Workflow:** 순서, 분기, 타이머처럼 실행 흐름을 정의한다.
- **Activity:** LLM 호출, 외부 API, 파일 I/O처럼 실패할 수 있는 실제 작업이다.

```python
RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_attempts=5,
)

details = await workflow.execute_activity(
    extract_event,
    email,
    start_to_close_timeout=timedelta(minutes=1),
    retry_policy=RETRY,
)
```

Workflow 코드는 결정적이어야 한다. Temporal은 기록된 History를 재생해 중단 지점부터 상태를 복구하기 때문이다. 네트워크 호출이나 무작위 값 생성은 Workflow 본문이 아니라 Activity에 둔다.

### 재시도와 서버 타이머

Activity가 일시적으로 실패하면 Worker가 아니라 Temporal 서버가 재시도 상태를 관리한다. `workflow.sleep()`도 일반 프로세스의 `sleep()`과 다르다. Worker가 꺼져 있어도 타이머가 서버에 남아 있고, Worker가 돌아오면 다음 작업을 이어간다.

```text
Worker 실행 → Activity 완료 → 20초 타이머
                              │
                         Worker 종료
                              │
                   Temporal 서버가 상태 보관
                              │
                         Worker 재시작
                              ▼
                        다음 단계 계속
```

이미 완료된 Activity의 결과는 History에 기록되므로 복구 과정에서 같은 캘린더 일정이 무조건 한 번 더 추가되는 것은 아니다. 다만 외부 시스템에 쓰는 Activity는 실제 운영에서 멱등성 키를 함께 설계해야 더 안전하다.

## 세 도구를 고르는 기준

```text
LLM의 구조화된 입출력이나 프롬프트 개선이 핵심인가? → DSPy
여러 LLM/도구 단계를 상태와 분기로 연결해야 하는가? → LangGraph
몇 시간~몇 달 이어지고 장애 후에도 복구해야 하는가? → Temporal
```

하나만 선택해야 하는 것은 아니다. 예를 들어 DSPy Module을 Temporal Activity 안에서 실행하고, 복잡한 대화 흐름이 필요하면 그 Activity 내부에서 LangGraph를 호출할 수 있다. 단, 처음부터 세 도구를 모두 넣기보다 실제 요구사항이 생기는 층부터 추가하는 편이 단순하다.

## 직접 해 보는 실습

### 1단계: 구조화 추출

- [ ] `ExtractEvent` Signature를 직접 작성한다.
- [ ] 일정이 있는 이메일과 없는 이메일을 각각 넣는다.
- [ ] `date`, `time`, `None`이 예상한 타입으로 나오는지 확인한다.

### 2단계: 조건부 그래프

- [ ] `State`, `extract_node`, `route`를 빈 화면에서 다시 작성한다.
- [ ] 일정이 없을 때 이모지 Node가 호출되지 않는 테스트를 만든다.
- [ ] 각 Node가 전체 State가 아닌 변경된 필드만 반환하는 이유를 설명한다.

### 3단계: 실패 복구

- [ ] 처음 두 번 실패하고 세 번째 성공하는 Activity를 만든다.
- [ ] 최대 시도 횟수와 timeout을 바꾸며 실행 결과를 기록한다.
- [ ] Worker를 중단했다가 다시 실행하고 Workflow 상태를 확인한다.

### 4단계: 설계 확장

다음 요구사항을 어느 층에 넣을지 먼저 적은 뒤 구현한다.

1. 같은 일정의 중복 등록 방지
2. 사용자가 날짜를 승인한 뒤에만 등록
3. 24시간 전에 알림 전송
4. 추출 정확도 평가 데이터 20개 추가

## 확인 문제

1. DSPy Signature와 LangGraph State는 둘 다 데이터 구조를 정의한다. 두 역할은 무엇이 다른가?
2. 조건부 Edge와 ReAct Agent 중 어떤 것이 더 예측 가능하며, 그 이유는 무엇인가?
3. LLM 호출을 Temporal Workflow 본문에서 직접 실행하면 왜 복구가 어려워지는가?
4. GEPA가 바꾸는 것은 모델 가중치인가, 지시문인가?
5. 재시도가 있어도 캘린더 저장 Activity에 멱등성이 필요한 이유는 무엇인가?

<details>
<summary>정답 확인</summary>

1. Signature는 LLM 작업의 입력·출력 계약이고, State는 그래프 Node들이 공유하는 실행 데이터다.
2. 조건과 경로를 개발자가 명시하는 조건부 Edge가 더 예측 가능하다.
3. 같은 History를 재생할 때 LLM 응답이 달라질 수 있어 결정성이 깨진다.
4. 평가 피드백을 바탕으로 Signature의 지시문을 바꾼다.
5. Activity가 결과 기록 전에 외부 쓰기를 마치고 실패하면 재시도 시 같은 쓰기가 반복될 수 있기 때문이다.

</details>

## 실행 전 주의사항

- API 키는 `.env`에 두고 출력하거나 커밋하지 않는다.
- GEPA 셀은 여러 번 모델을 호출하므로 비용과 호출량을 먼저 확인한다.
- 로컬 Temporal 개발 서버와 `tinycal` 보조 패키지가 있어야 원본 실습 전체를 실행할 수 있다.
- 그래프 PNG 생성은 외부 Mermaid 서비스에 접근할 수 있다.
- 이 페이지는 개념 학습용으로 재구성했으며, 원본 노트북 전체 실행 결과를 보장하지 않는다.

## 출처

- 로컬 학습 노트: `2026-11/langgraph/lecture5.ipynb`
- [DSPy documentation](https://dspy.ai/)
- [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview)
- [Temporal Python SDK documentation](https://docs.temporal.io/develop/python)
