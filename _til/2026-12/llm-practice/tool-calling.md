#### Tool Calling

- 자연어 텍스트 생성의 한계를 넘어, 애플리케이션의 특정 함수를 실행할 수 있도록 모델이 도구명과 인자를 **정형화된 규격**으로 선택해 주는 인터페이스 기술
- 문제를 해결하기 위해 미리 등록된 외부 함수등의 명세를 파악하고 필요한 입력값을 구조화된 형태로 추출함
  - 이 점에서 자연어 응답과 차이가 있음 (Text Output)
    - 자연어 응답은 사전에 학습된 파라미터 기억에만 의존하여 글자를 나열
    - 실시간 연산이나 최신 정보 접근시 오류(환각) 발생이 쉬움

![alt text](../image.png)

---

#### [Tool Calling 4단계 실행 흐름]

1단계: 도구 스키마 전달

- 호출 가능한 도구들의 명칭, 기능 설명, 필요 매개변수 규격을 모델에 전달

**도구 스키마**

- 모델이 올바른 도구를 선택하고 정확한 타입의 인자를 추출할 수 있도록 제공하는 함수의 명세서(이름, 설명, 매개변수 정의).

2단계: 도구 선택 및 인자 생성

- 모델이 사용자 질문을 분석하여 어떤 도구를 쓸지 판단하고, 인자(Argument)를 JSON 형식으로 구성

3단계: 함수 실행

- 애플리케이션(Python 코드)이 모델이 보낸 인자를 파싱하여 실제 도구 함수를 로컬에서 실행

4단계: 최종 결과 반환

- 실행 결과를 다시 모델에 전달하거나, Next.js 프론트엔드 인터페이스에 직접 반영하여 사용자에게 전달

---

#### [실습] chapter07.py — LangChain으로 Tool Calling 해보기

> 목표: "카페라떼 4500원 × 2잔 + 샷 추가 500원"을 모델이 **직접 계산하지 않고**, 계산 함수를 호출하도록 만들기

> 📌 아래 4~5번은 **수정 전 코드(수동 방식)** 설명이다. 지금 `chapter07.py`는 이 과정을 LangGraph가 자동으로 처리한다 → 아래 [LangGraph로 자동화] 섹션 참고. 수동 방식은 `ToolNode`가 내부에서 하는 일을 이해하는 데 필요해서 남겨둠.

**전체 흐름 한눈에 보기**

```
@tool 함수 정의 → bind_tools()로 모델에 등록 → invoke(질문)
   → 모델이 tool_calls(도구 이름 + 인자) 반환 → 파이썬에서 함수 실행 → 9500원
```

---

##### 1. 모델 준비

```python
load_dotenv()  # .env의 OPENAI_API_KEY를 환경 변수로 로드
model = ChatOpenAI(model="gpt-6-luna", reasoning_effort="low")
```

- `load_dotenv()`: API 키를 코드에 직접 쓰지 않고 `.env`에서 읽어오기 위함 (키 유출 방지)
- `reasoning_effort="low"`: 단순한 도구 선택 작업이라 깊은 추론이 필요 없음 → 속도·비용 절약

##### 2. `@tool` 데코레이터 — 파이썬 함수를 "도구 명세서"로 변환 (1단계: 도구 스키마)

```python
@tool
def calculate_beverage_price(unit_price: int, quantity: int, extra_charge: int = 0) -> int:
    """매장 주문 환경에서 음료 단가와 주문 수량, 추가 옵션 금액을 전달받아 총 결제 금액을 산출합니다. ..."""
    total = unit_price * quantity + extra_charge
    return int(total)
```

`@tool`은 함수의 세 가지 정보를 읽어서 스키마를 만든다.

| 함수에서 읽는 것 | 스키마에서의 역할 |
| --- | --- |
| 함수 이름 `calculate_beverage_price` | 도구 이름 (`name`) |
| docstring | 도구 설명 (`description`) → 모델이 **언제 이 도구를 쓸지** 판단하는 근거 |
| 타입 힌트 `int`, 기본값 `= 0` | 매개변수 타입 / 필수 여부 (`parameters`) |

실제로 변환된 스키마 (`convert_to_openai_tool()`로 확인):

```json
{
  "type": "function",
  "function": {
    "name": "calculate_beverage_price",
    "description": "매장 주문 환경에서 ... 총 결제 금액을 산출합니다.\n\nArgs:\n    unit_price: 음료 단가 ...",
    "parameters": {
      "type": "object",
      "properties": {
        "unit_price":   { "type": "integer" },
        "quantity":     { "type": "integer" },
        "extra_charge": { "type": "integer", "default": 0 }
      },
      "required": ["unit_price", "quantity"]
    }
  }
}
```

- 기본값이 있는 `extra_charge`는 `required`에서 빠짐 → "샷 추가"가 없는 질문이면 모델이 생략 가능
- 타입 힌트 `int` → `"integer"`로 바뀜 → 모델이 `"4500원"` 같은 문자열 대신 숫자 `4500`을 넣도록 유도
- 💡 **주의**: 기본 `@tool`은 docstring의 `Args:` 부분을 매개변수별 설명으로 나누지 않고 description에 통째로 넣는다. 매개변수마다 `description`을 붙이고 싶다면 `@tool(parse_docstring=True)`를 사용
- 데코레이터를 거친 `calculate_beverage_price`는 더 이상 일반 함수가 아니라 `StructuredTool` 객체 → 그래서 나중에 `()`가 아닌 `.invoke()`로 실행

> 비유: `@tool`은 함수에 **메뉴판 설명서**를 붙여주는 것. 모델(점원)은 주방(함수 내부 코드)을 볼 수 없고, 메뉴판(스키마)만 보고 어떤 걸 주문할지 정한다. 그래서 docstring을 잘 쓰는 게 중요!

##### 3. `bind_tools()` — 모델에 도구 목록 등록

```python
tools = [calculate_beverage_price]
model_with_tools = model.bind_tools(tools)
```

- `tools` 리스트를 변수로 빼두면 모델(`bind_tools`)과 `ToolNode`가 **같은 도구 목록**을 공유 → 도구 추가 시 한 곳만 고치면 됨

- 원래 `model`은 그대로 두고, **도구 목록이 붙은 새 모델 객체**를 반환
- 이후 `model_with_tools`를 호출할 때마다 위의 스키마가 요청에 함께 실려 감
- 리스트로 받기 때문에 도구 여러 개를 등록할 수 있고, 모델이 그중에서 골라 씀

##### 4. 모델 호출 — 모델은 "계산"이 아니라 "주문서 작성"만 한다 (2단계: 도구 선택 및 인자 생성)

```python
user_query = "단가 4500원짜리 카페라떼 2잔을 사고 샷 추가 500원을 더하면 총 얼마인가요?"
ai_message = model_with_tools.invoke(user_query)
```

반환된 `AIMessage`에서 봐야 할 두 가지:

| 속성 | 내용 |
| --- | --- |
| `ai_message.content` | 자연어 답변. 도구를 호출하기로 결정하면 **비어 있거나(`''`) 아주 짧음** |
| `ai_message.tool_calls` | 모델이 고른 도구 정보 리스트 |

`tool_calls`의 각 항목은 딕셔너리:

```python
{
  "name": "calculate_beverage_price",      # 어떤 도구를
  "args": {"unit_price": 4500, "quantity": 2, "extra_charge": 500},  # 어떤 인자로
  "id": "call_xxx..."                      # 이번 호출의 고유 ID
}
```

- 핵심: 모델은 9500이라는 **답을 계산하지 않았다**. 문장에서 숫자를 뽑아 **함수 인자 형태로 정리**만 했다
- `id`는 지금은 출력만 하지만, 나중에 실행 결과를 모델에 다시 돌려줄 때(`ToolMessage(tool_call_id=...)`) "이 결과가 어떤 호출에 대한 답인지" 연결하는 용도

##### 5. 파이썬에서 실제 실행 (3단계: 함수 실행)

```python
if ai_message.tool_calls:
    tool_call = ai_message.tool_calls[0]
    execution_result = calculate_beverage_price.invoke(tool_call['args'])
    # → 4500 * 2 + 500 = 9500
```

- `if ai_message.tool_calls:` → 모델이 도구를 안 쓰기로 할 수도 있으므로 먼저 확인 (빈 리스트면 `[0]`에서 `IndexError`)
- `.invoke(args 딕셔너리)` → 스키마 기준으로 인자 검증 후 함수 실행
- **실제 계산은 우리 컴퓨터(로컬)의 파이썬이 수행** → 결과가 항상 정확함 (모델의 환각 X)

---

#### 정리: 역할 분담

| 누가 | 무엇을 |
| --- | --- |
| 개발자 | 함수 + docstring + 타입 힌트 작성 (`@tool`) |
| LangChain | 함수 → JSON 스키마 변환, 모델에 전달 (`bind_tools`) |
| 모델 (LLM) | 질문을 읽고 **어떤 도구를, 어떤 인자로** 쓸지 결정 (`tool_calls`) |
| 파이썬 (애플리케이션) | 실제로 함수를 실행해 결과 생성 (`.invoke`) |

#### 수동 방식의 한계

- 4단계 **최종 결과 반환**이 빠져 있음 → 9500을 `print`만 하고 끝. 모델이 결과를 받아 자연어로 답하지 못함
- 도구를 **한 번만** 호출한다고 가정 (`tool_calls[0]`) → 도구를 여러 번 이어서 써야 하는 질문은 처리 불가
- `tool_calls` 꺼내기 → 함수 실행 → 결과 돌려주기를 매번 사람이 코드로 써야 함

→ 이 반복 작업을 **LangGraph의 순환 그래프**로 자동화한다.

---

#### [LangGraph로 자동화] chapter07.py 수정 버전

**그래프 구조**

```
START → chatbot ─(tools_condition)─┬─ tool_calls 있음 → tools ─┐
           ▲                       └─ tool_calls 없음 → END    │
           └──────────────────────────────────────────────────┘
                       (tools → chatbot 순환 엣지)
```

- `chatbot` 노드: 모델을 호출해 "도구를 쓸지 / 바로 답할지" 결정
- `tools` 노드: 모델이 요청한 도구를 실제로 실행
- 도구 실행 후 **다시 `chatbot`으로 돌아가서** 모델이 결과를 보고 다음 행동을 정함 → 더 이상 도구가 필요 없으면 END

> 비유: 점원(chatbot)이 주문서를 주방(tools)에 넘기고, 주방이 음식을 만들면 다시 점원에게 돌려줌. 점원은 음식을 손님에게 설명하며 내주거나(END), 추가 주문이 필요하면 다시 주방에 넘김.

##### 1. State — 대화 기록을 쌓는 `add_messages`

```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
```

- `Annotated[list, add_messages]`: `messages` 칸을 업데이트할 때 **덮어쓰지 말고 `add_messages` 규칙(reducer)으로 합쳐라**는 표시
- 노드가 `{"messages": [response]}`를 반환하면 기존 리스트 **뒤에 이어 붙음** → 대화 기록이 순서대로 누적
- 추가로 `("user", "질문")` 같은 튜플을 `HumanMessage` 객체로 자동 변환해줌
- reducer가 없으면? → 노드가 반환할 때마다 리스트가 **통째로 교체**되어 이전 질문/도구 결과가 사라짐

##### 2. 노드 — `chatbot_node`와 `ToolNode`

```python
def chatbot_node(state: AgentState):
    response = model_with_tools.invoke(state["messages"])
    return {"messages": [response]}

tool_node = ToolNode(tools=tools)
```

- `chatbot_node`: 질문 하나가 아니라 **지금까지의 대화 기록 전체**(`state["messages"]`)를 모델에 넘김 → 두 번째 호출 때는 도구 결과(`ToolMessage`)까지 보고 답할 수 있음
- `ToolNode`: 수동 방식에서 직접 했던 일을 대신해주는 **미리 만들어진(prebuilt) 노드**
  1. 마지막 `AIMessage`의 `tool_calls`를 꺼냄
  2. 이름이 맞는 도구를 찾아 `args`로 실행
  3. 결과를 `ToolMessage(tool_call_id=...)`로 감싸 state에 추가
  - 이때 `tool_call_id`로 "이 결과가 어느 호출에 대한 답인지" 연결됨 (앞에서 본 `id`의 쓰임)

##### 3. 엣지 — `tools_condition`으로 자동 분기 + 순환

```python
builder.add_edge(START, "chatbot")
builder.add_conditional_edges("chatbot", tools_condition)
builder.add_edge("tools", "chatbot")
app = builder.compile()
```

- `tools_condition`: LangGraph가 제공하는 **라우터 함수**. 마지막 메시지에 `tool_calls`가 있으면 `"tools"`, 없으면 `END`를 반환
  - 그래서 노드 이름을 꼭 `"tools"`로 등록해야 함 (`tools_condition`이 이 이름을 반환하기 때문)
  - `END`로 가는 분기도 `tools_condition`이 처리하므로 `END`를 직접 import할 필요 없음
- `add_edge("tools", "chatbot")`: 이 **순환 엣지** 덕분에 도구 결과를 모델이 다시 볼 수 있음 → 4단계(최종 결과 반환)가 완성됨

##### 4. 실행 — 입력도 출력도 State 모양

```python
user_query = input("질문 입력:")  # 터미널에서 질문을 입력받음

system_prompt = (
    "당신은 매장 주문 금액을 안내하는 도우미입니다.\n"
    "- 금액 계산이 필요한 질문에는 절대 직접 계산하지 말고, 반드시 calculate_beverage_price 도구를 사용하세요.\n"
    "- 음료뿐 아니라 음식 등 모든 주문 금액 계산에 이 도구를 사용합니다.\n"
    "- 단가 없이 총액만 주어지면 그 총액을 unit_price로, quantity는 1로 넣으세요.\n"
    "- 서비스 차지, 배달비, 옵션 추가 금액 등 추가 비용은 extra_charge에 합산해서 넣으세요.\n"
    "- 도구 결과를 받은 뒤에는 그 결과를 바탕으로 최종 금액을 한국어로 안내하세요."
)

result = app.invoke({"messages": [
    ("system", system_prompt),   # 모델 전체의 행동 규칙 (아래 "4. system 메시지" 참고)
    ("user", user_query),
]})

for message in result["messages"]:
    message.pretty_print()

print(result["messages"][-1].content[0]['text'])  # 최종 답변 (아래 "실제 실행에서 배운 것" 참고)
```

- `input()`: 그 줄에서 실행을 멈추고 Enter를 칠 때까지 기다린 뒤, 입력한 내용을 **문자열**로 반환 → 질문을 코드에 고정하지 않아도 됨
- `app.invoke()`에는 문자열이 아니라 **`AgentState` 모양 딕셔너리**를 넣어야 함
- 결과도 State 모양 → `result["messages"]`에 대화 전체가 순서대로 쌓여 있음
- 마지막 메시지(`[-1]`)가 모델의 최종 자연어 답변

**실행 흐름 (가짜 모델로 확인한 결과)**

| 순서 | 실행된 노드 | state에 추가된 메시지 |
| --- | --- | --- |
| 0 | (입력) | `SystemMessage`: 규칙 + `HumanMessage`: "단가 4500원짜리 카페라떼 2잔을 ..." |
| 1 | chatbot | `AIMessage`: `tool_calls = [calculate_beverage_price(4500, 2, 500)]` |
| 2 | tools | `ToolMessage`: `9500` |
| 3 | chatbot | `AIMessage`: 최종 답변 (`tool_calls` 없음 → END) |

- `chatbot` 노드는 **2번** 실행됨 (도구 호출 결정 1번 + 최종 답변 1번)

> ✅ 확인한 것: 모델 자리에 정해진 응답을 돌려주는 가짜 모델을 넣고 그래프를 끝까지 실행 → 위 표의 메시지 순서, `ToolNode`의 실제 함수 실행(9500) 확인
> ❌ 확인 안 한 것: 실제 OpenAI 모델로 도구가 호출되는 질문을 실행한 결과 (인자 추출 정확도, 최종 답변 문구). 도구가 호출되지 않는 경우는 아래 "실제 실행에서 배운 것"에서 확인

---

#### 수동 방식 vs LangGraph 비교

| | 수동 방식 (수정 전) | LangGraph (수정 후) |
| --- | --- | --- |
| `tool_calls` 꺼내서 실행 | 직접 코드 작성 | `ToolNode`가 처리 |
| 도구 쓸지 말지 분기 | `if ai_message.tool_calls:` | `tools_condition` |
| 결과를 모델에 돌려주기 | 안 함 (print로 끝) | `tools → chatbot` 순환 엣지 |
| 도구 여러 번 호출 | 불가 (`[0]`만 처리) | 가능 (tool_calls가 없어질 때까지 반복) |
| 대화 기록 | 따로 관리 안 함 | `add_messages`로 state에 누적 |

---

#### 실제 실행에서 배운 것

실제 OpenAI 모델로 `"오늘 마라탕 오억원어치랑 콰삭킹억원어치 먹었더니 배달비가 1조 나왔어"`를 입력해서 실행해 봤다.

##### 1. 모델이 도구를 호출하지 않을 수도 있다 (정상 동작)

- 메시지 기록에 `Tool Calls`나 `ToolMessage` 없이 `HumanMessage → AIMessage(최종 답변)`만 남음
- 이유: 모델은 **docstring(도구 설명)**을 보고 도구를 쓸지 판단함. 도구는 "음료 단가 × 수량 + 추가 옵션"용인데, 질문은 그 구조가 아니라서 쓰지 않음
- `tools_condition`이 `tool_calls`가 없는 것을 보고 바로 `END`로 보냄 → 그래프가 설계대로 동작한 것
- 💡 도구를 쓰게 하고 싶다면? 함수 코드가 아니라 **docstring(메뉴판)**이 모델의 판단 기준

##### 2. `AIMessage.content`는 문자열이 아닐 수 있다

처음에 `print(result["messages"][-1].content)`로 출력했더니 이렇게 나왔다.

```
[{'type': 'text', 'text': '와, 마라탕 오억 원어치에 ...', 'annotations': [], 'id': 'msg_...', 'phase': 'final_answer'}]
```

- 이 모델은 OpenAI **Responses API** 형식으로 응답함 → `.content`가 문자열이 아니라 **content block 리스트**
- 원하는 문장은 `리스트[0]` 딕셔너리의 `'text'` key 안에 있음

**값을 꺼내는 과정 (시행착오 포함)**

| 시도 | 결과 | 이유 |
| --- | --- | --- |
| `result["messages"][-1]['text']` | ❌ 에러 | `[-1]`은 `AIMessage` **객체** → 딕셔너리처럼 `[]`로 접근 불가. `.content`와 `[0]` 두 단계를 건너뜀 |
| `result["messages"][-1].content[0].text` | ❌ `AttributeError` | `[0]`은 **딕셔너리** → 점(`.`)으로 접근 불가 |
| `result["messages"][-1].content[0]['text']` | ✅ | 객체 → `.content` → 리스트 `[0]` → 딕셔너리 `['text']` |

> 비유: 택배 상자(`AIMessage`) → 봉투 묶음(`.content` 리스트) → 첫 봉투(`[0]`) → 편지(`['text']`). 상자를 열지 않고 편지를 꺼낼 수는 없다.

**📌 접근 규칙: 지금 손에 든 값의 타입이 접근 방법을 정한다**

| 타입 | 접근 방법 | 예 |
| --- | --- | --- |
| 객체 | `.속성` | `message.content` |
| 리스트 | `[숫자]` | `content[0]` |
| 딕셔너리 | `['key']` | `block['text']` |

- 헷갈리면 `print(type(값))`으로 그 시점의 타입을 확인

##### 3. 더 안전한 방법: `AIMessage.text`

`content[0]['text']`는 **"content가 리스트이고 첫 block이 text"**라는 가정에 기댄다.

| 상황 | `content[0]['text']` | `.text` |
| --- | --- | --- |
| text block 1개 (지금) | ✅ | ✅ |
| 앞에 reasoning 같은 다른 block이 먼저 옴 | ❌ `KeyError` 또는 엉뚱한 내용 | ✅ |
| 모델을 바꿔 content가 **문자열**로 옴 | ❌ `[0]`이 첫 **글자**만 꺼냄 | ✅ |

```python
print(result["messages"][-1].text)  # text block만 모아 문자열로 반환
```

- `.text`는 `AIMessage` 객체의 **속성** → 괄호 `()` 없이, `[-1]` 바로 뒤에 붙임
- `pretty_print()`도 리스트를 그대로 보여주지만, 디버깅용이라 그대로 둬도 됨

> ✅ 확인한 것: langchain-core 1.8.5에서 content block 리스트로 만든 `AIMessage`의 `.text`가 텍스트만 반환하는 것 확인. 실제 모델 실행 결과(도구 미호출, content block 리스트 형태)는 위 출력으로 확인.
> ❌ 확인 안 한 것: 실제 모델에서 `.text`로 출력한 결과, 도구가 **호출되는** 질문(예: "아메리카노 3000원짜리 3잔이면 얼마야?")의 실제 실행 결과

##### 4. 모델이 계산을 직접 해버리는 경우 → system 메시지 추가

`"오늘 치킨만 10억원어치 먹고 서비스 차지 500억원 나왔다"`를 입력했더니:

```
치킨값 10억 원에 서비스 차지 500억 원이면 총 **501억 원**이네요.
실제 결제 금액을 계산해 드리려는 거라면, 치킨 단가와 수량을 알려 주세요.
```

- 이번에도 `Tool Calls` 없음. 그런데 마라탕 때와 달리 **직접 계산**(501억)하고 **"단가와 수량"을 되물음**
- "단가와 수량"을 물은 것 = 모델이 스키마의 `required: ["unit_price", "quantity"]`를 보고 있다는 증거. 필수 인자가 없으니 도구를 안 부름
- 모델이 직접 계산한 것 = tool calling이 막으려던 상황. 숫자가 복잡해지면 틀릴 수 있음(환각)

**모델이 도구를 쓰게 만드는 방법 (약한 것 → 강한 것)**

| 방법 | 범위 | 특징 |
| --- | --- | --- |
| docstring 고치기 | 도구 하나의 설명서 | "언제 쓰는지"를 더 넓고 분명하게 |
| **system 메시지** ✅ 채택 | 모델 전체의 행동 규칙 | "계산은 반드시 도구로", "총액만 있으면 quantity=1" 같은 규칙 |
| `bind_tools(tools, tool_choice=...)` | 무조건 강제 | ⚠️ 도구 결과를 받은 뒤에도 또 도구를 불러야 해서 `END`에 못 가고 **무한 순환** (`recursion_limit`에 걸림) |

**system 메시지 넣을 때의 시행착오**

```python
# ❌ 처음 시도
result = app.invoke({"messages": [
    ("system_message", "")
    ("user", user_query)
]})
```

| 문제 | 증상 | 수정 |
| --- | --- | --- |
| 역할 이름 `"system_message"` | `ValueError: Unexpected message type: 'system_message'. Use one of 'human', 'user', 'ai', 'assistant', 'function', 'tool', 'system', ...` | `"system"` |
| 내용 `""` | 에러는 없지만 아무 규칙도 전달 안 됨 | 지시문 작성 |
| 튜플 사이 쉼표 없음 | `("a","b")("c","d")`를 **튜플 호출**로 해석 → `TypeError` | `,` 추가 |

- 튜플 역할 이름 규칙: `"system"` → `SystemMessage`, `"user"` → `HumanMessage` (`add_messages`가 변환)
- **넣는 위치에 따른 차이**
  - `app.invoke()` 입력에 넣기 (현재 방식) → state에 **저장**됨 → `pretty_print()`에 `System Message`로 보임
  - `chatbot_node` 안에서 모델 호출 직전에 붙이기 → state에 안 남고 모델에 **전달만** 됨
  - 지금은 1회 실행이라 상관없지만, 대화를 이어가는 구조(checkpointer)에서는 system 메시지가 계속 쌓이지 않도록 `chatbot_node`에서 붙이는 게 깔끔함

> ✅ 확인한 것: `"system_message"` → `ValueError`, `"system"` → `SystemMessage` 변환을 직접 실행해 확인. 가짜 모델로 그래프를 실행해 두 번의 chatbot 호출 모두 `SystemMessage`가 맨 앞에 전달되는 것, 메시지 기록에 `System Message`가 남는 것 확인. 치킨 질문 실제 출력(system 메시지 추가 전)은 위 결과로 확인.
> ❌ 확인 안 한 것: system 메시지를 넣은 뒤 **실제 모델**이 치킨/마라탕 질문에 도구를 호출하는지. 쉼표 누락 시 `TypeError`는 파이썬 문법상 예상되는 결과로, 직접 실행하지는 않음.

---
