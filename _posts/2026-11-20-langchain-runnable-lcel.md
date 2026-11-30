---
title: "유지보수 가능한 LangChain 체인을 만드는 Runnable과 LCEL"
date: 2026-11-20 00:00:00 +0900
tags: [LangChain, Runnable, LCEL, RAG, Python]
style: border
color: primary
description: Runnable의 공통 실행 규격과 LCEL의 조합 방식을 바탕으로 입력·출력 계약이 명확하고 변경하기 쉬운 LangChain 파이프라인을 설계하는 방법을 설명한다.
---

LangChain 예제는 보통 `prompt | model | parser`처럼 짧게 시작한다. 코드가 짧다는 사실만으로 실제 서비스에 적합한 구조가 되는 것은 아니다. 검색 결과를 추가하고, 원래 질문을 보존하고, 일부 단계를 병렬로 실행하고, 모델 장애에 대응하려면 각 단계의 입력과 출력이 분명해야 한다.

이 글에서는 Runnable을 단순한 LangChain 문법이 아니라 **실행 규격**으로, LCEL을 **그 규격을 따르는 구성 요소의 조합 방식**으로 설명한다. 이를 기준으로 보면 체인이 길어져도 데이터가 어디서 만들어지고 어떻게 바뀌는지 추적할 수 있다.

## Runnable은 무엇을 통일하는가

Runnable은 입력을 받아 처리한 뒤 출력을 반환하는 LangChain의 공통 인터페이스다. 프롬프트, 채팅 모델, 출력 파서, 검색기뿐 아니라 Python 함수도 Runnable로 사용할 수 있다.

Runnable의 중요한 점은 구성 요소의 종류가 달라도 실행 방법이 같다는 것이다.

| 실행 목적 | 동기 | 비동기 |
| --- | --- | --- |
| 입력 하나 처리 | `invoke()` | `ainvoke()` |
| 여러 입력 처리 | `batch()` | `abatch()` |
| 결과를 나누어 전달 | `stream()` | `astream()` |

개발 중에는 `invoke()`로 결과를 확인하고, 여러 평가 질문에는 `batch()`를 사용하며, 사용자 화면에는 `stream()`을 적용할 수 있다. 실행 대상은 같고 호출 방법만 달라진다.

```python
answer = chain.invoke({"question": "Runnable이란?"})

answers = chain.batch([
    {"question": "Runnable이란?"},
    {"question": "LCEL이란?"},
])

for chunk in chain.stream({"question": "LCEL이 필요한 이유는?"}):
    print(chunk, end="", flush=True)
```

이 공통 인터페이스 덕분에 체인의 특정 단계를 교체해도 상위 실행 코드를 크게 바꾸지 않아도 된다. 다만 새 구성 요소가 받는 입력과 반환하는 출력은 기존 단계와 호환되어야 한다.

## LCEL은 데이터 흐름을 코드로 표현한다

LCEL은 `|` 연산자로 Runnable을 연결한다.

```python
chain = prompt | model | StrOutputParser()
```

여기서 중요한 것은 실행 순서보다 각 경계의 데이터 형식이다.

```text
dict
  -> ChatPromptValue
  -> AIMessage
  -> str
```

`prompt`는 딕셔너리의 키를 읽어 모델 입력을 만들고, `model`은 메시지를 반환하며, `StrOutputParser`는 메시지에서 문자열을 꺼낸다. 앞 단계의 출력이 다음 단계가 요구하는 입력과 맞지 않으면 체인이 실행되지 않는다.

따라서 LCEL 코드를 읽을 때는 다음 세 가지를 확인해야 한다.

1. 첫 입력의 타입과 필수 키는 무엇인가.
2. 각 Runnable은 어떤 타입을 반환하는가.
3. 다음 Runnable은 그 결과를 그대로 받을 수 있는가.

이 기준은 실행 오류를 찾을 때도 유용하다. 체인이 길어질수록 모델 설정만 확인하기보다 단계 사이의 데이터 타입과 키를 먼저 확인하는 편이 빠르다.

## 딕셔너리가 체인에서 중요한 이유

LLM 애플리케이션은 하나의 값만 전달하는 경우보다 여러 값을 함께 유지해야 하는 경우가 많다. RAG에서는 최소한 사용자의 질문과 검색 문맥이 필요하다.

```python
{
    "question": "환불 조건은?",
    "context": "검색된 문서 내용",
}
```

LCEL에 딕셔너리를 연결하면 LangChain은 내부적으로 이를 `RunnableParallel`로 변환한다.

```python
setup = {
    "context": retriever,
    "question": RunnablePassthrough(),
}
```

같은 입력이 각 항목에 전달되고, 실행 결과는 항목 이름을 키로 갖는 딕셔너리로 합쳐진다. `retriever`는 검색 결과를 만들고 `RunnablePassthrough()`는 원래 질문을 유지한다.

이 방식은 두 작업이 같은 원본 입력을 받을 때 적합하다. 반면 체인 중간에 이미 만들어진 딕셔너리에 필드를 추가하려면 `assign()`이 더 명확하다.

## 기존 데이터를 유지하는 `assign()`

`RunnablePassthrough.assign()`은 입력 딕셔너리를 보존하면서 새로운 키를 추가한다.

```python
add_context = RunnablePassthrough.assign(
    context=lambda data: retriever.invoke(data["question"])
)
```

입력과 출력의 형태는 다음과 같다.

```text
입력: {"question": "환불 조건은?"}
출력: {"question": "환불 조건은?", "context": [...]}
```

`assign()`을 여러 번 연결하면 데이터가 어느 단계에서 추가되는지 코드에 드러난다.

```python
pipeline = (
    RunnablePassthrough.assign(
        context=lambda data: retriever.invoke(data["question"])
    )
    | RunnablePassthrough.assign(
        source_count=lambda data: len(data["context"])
    )
)
```

이 구조에서는 `question`과 `context`가 유지된 상태에서 `source_count`가 추가된다. 체인 후반부에서 앞 단계의 값이 다시 필요하다면 값을 문자열 하나로 일찍 축소하지 말고 딕셔너리 상태를 유지하는 편이 좋다.

## 모든 로직을 `|`로 표현할 필요는 없다

LCEL은 순차 실행과 병렬 실행을 간결하게 표현한다. 그러나 조건문, 반복문, 여러 단계의 예외 처리가 포함된 로직까지 하나의 LCEL 표현식으로 만들면 흐름을 읽기 어려워질 수 있다.

이때는 일반 Python 함수에 `@chain`을 적용할 수 있다.

```python
from langchain_core.runnables import chain

@chain
def select_retriever(data: dict):
    question = data["question"]

    if data.get("search_type") == "keyword":
        return bm25_retriever.invoke(question)

    return vector_retriever.invoke(question)
```

`select_retriever`는 Python 함수처럼 작성했지만 Runnable이므로 다른 단계와 연결하고 `invoke()`, `batch()` 같은 메서드로 실행할 수 있다.

선택 기준은 다음과 같이 정리할 수 있다.

- 데이터의 순차 변환은 LCEL로 표현한다.
- 독립적인 여러 작업은 딕셔너리 또는 `RunnableParallel`로 구성한다.
- 기존 딕셔너리에 값을 추가할 때는 `assign()`을 사용한다.
- 분기와 예외 처리가 복잡해지면 `@chain` 함수로 분리한다.

## RAG 파이프라인을 입력·출력 계약으로 설계하기

다음 코드는 질문을 받아 문서를 검색하고, 검색 문맥을 사용해 답변을 생성한다.

```python
from langchain.chat_models import init_chat_model
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough

prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "주어진 문맥만 사용해 답변하세요.\n\n[문맥]\n{context}",
    ),
    ("human", "{question}"),
])

model = init_chat_model(
    model="gpt-4o-mini",
    model_provider="openai",
    temperature=0,
)

rag_chain = (
    RunnablePassthrough.assign(
        context=lambda data: retriever.invoke(data["question"])
    )
    | prompt
    | model
    | StrOutputParser()
)
```

이 체인은 다음 계약을 가진다.

| 단계 | 입력 | 출력 |
| --- | --- | --- |
| 시작 | `{"question": str}` | `dict` |
| 검색 문맥 추가 | `dict` | `{"question": str, "context": list}` |
| 프롬프트 | `dict` | `ChatPromptValue` |
| 모델 | `ChatPromptValue` | `AIMessage` |
| 출력 파서 | `AIMessage` | `str` |

표로 정리하면 각 단계의 책임과 오류 위치가 명확해진다. 검색 결과가 없으면 검색 단계, 프롬프트 키 오류가 나면 프롬프트 직전의 딕셔너리, 문자열 변환이 잘못되면 출력 파서를 확인할 수 있다.

## 실패 대응은 체인의 일부로 구성한다

모델 API 호출은 요청 제한이나 네트워크 문제로 실패할 수 있다. Runnable은 재시도와 대체 실행 구성을 제공한다.

```python
retry_model = model.with_retry(stop_after_attempt=3)
```

재시도는 일시적인 실패에 사용할 수 있다. 같은 요청이 여러 번 실행되므로 외부 상태를 변경하는 도구와 함께 사용할 때는 중복 실행 가능성을 확인해야 한다.

```python
stable_model = primary_model.with_fallbacks([fallback_model])
```

fallback은 기본 Runnable이 실패했을 때 대체 Runnable을 실행한다. 두 모델의 입력과 출력 형식이 같아야 체인의 나머지 단계를 그대로 유지할 수 있다.

재시도와 fallback을 추가했다고 모든 장애가 해결되는 것은 아니다. 인증 오류나 잘못된 입력처럼 반복해도 성공하지 않는 오류는 재시도 대상에서 제외해야 한다. 또한 모델이 바뀌면 답변 품질과 비용이 달라질 수 있으므로 대체 모델의 결과도 별도로 평가해야 한다.

## 체인을 검증할 때 확인할 항목

긴 체인을 한 번에 실행하기 전에 각 단계의 입출력을 따로 확인하면 오류 원인을 분리하기 쉽다.

```python
input_data = {"question": "LCEL이란?"}

with_context = add_context.invoke(input_data)
print(with_context.keys())

prompt_value = prompt.invoke(with_context)
print(prompt_value)

response = model.invoke(prompt_value)
print(type(response))
```

실제 프로젝트에서는 다음 항목을 테스트할 수 있다.

- 필수 입력 키가 없을 때 의도한 오류가 발생하는가.
- 검색 결과가 비어 있어도 프롬프트가 정상적으로 구성되는가.
- `batch()` 결과의 순서가 입력 순서와 일치하는가.
- 스트리밍 중 예외가 발생했을 때 사용자에게 완료된 답변으로 표시되지 않는가.
- 기본 모델 실패 시 fallback 모델이 실행되는가.
- retry가 허용한 횟수를 초과하지 않는가.

## 정리

Runnable의 핵심은 LangChain 구성 요소를 같은 방식으로 실행할 수 있다는 점이다. LCEL의 핵심은 그 구성 요소 사이의 데이터 전달을 코드에 명시하는 데 있다.

체인을 작성할 때 `|` 문법 자체보다 각 단계의 입력과 출력에 집중하면 구조가 명확해진다. 질문과 검색 문맥처럼 계속 필요한 값은 딕셔너리로 유지하고, 필드 추가에는 `assign()`을 사용하며, 복잡한 제어 흐름은 `@chain` 함수로 분리할 수 있다. 여기에 단계별 검증과 실패 대응을 추가하면 예제 수준의 체인을 실제 애플리케이션 구조로 발전시킬 수 있다.

## 참고 자료

- [LangChain Runnable & LCEL 심화 강의 교안](https://app.notion.com/p/teamsparta/LangChain-Runnable-LCEL-41d2dc3ef51480a5bae2e26ddbafe523)

