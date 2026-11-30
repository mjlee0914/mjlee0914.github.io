---
layout: page
title: "Agent Frameworks: DSPy, LangGraph, and Temporal"
permalink: /coding/agent-frameworks/en/
nav_exclude: true
---

[한국어 버전](/coding/agent-frameworks/)

> Compare three frameworks through one email-to-calendar example.

## The Short Version

| Tool | Main responsibility | Role in the example |
| --- | --- | --- |
| DSPy | Declare and improve LLM behavior | Extract an event, pick an emoji, optimize instructions |
| LangGraph | Connect stateful steps and branches | Extract → route → pick emoji → update calendar |
| Temporal | Keep long-running work reliable | Retry activities, record history, recover after failure |

They solve problems at different layers and can be used together.

```text
Request
  ↓
DSPy: typed LLM input and output
  ↓
LangGraph: state, nodes, and conditional routes
  ↓
Temporal: durable execution, retries, and timers
```

## One Shared Example

The input is an email. The program extracts an event. If the required fields exist, it chooses an emoji and adds the event to a calendar; otherwise, it stops.

```text
email → extract details ─┬─ no event → END
                         └─ event → pick emoji → add event → END
```

The structured result contains an event name, date, start time, and optional duration. Typed fields make downstream behavior more predictable than a free-form response.

## DSPy: Declare the LLM Contract

A Signature describes what an LLM receives and returns. A Module selects an inference strategy and can combine multiple Signatures with ordinary Python logic.

```python
class ExtractEvent(dspy.Signature):
    """Extract event details from an email."""

    email: str = dspy.InputField()
    event_name: str | None = dspy.OutputField()
    date: dt.date | None = dspy.OutputField()
    start: dt.time | None = dspy.OutputField(desc="24-hour clock")
    duration_minutes: int | None = dspy.OutputField()
```

`Predict` performs a basic inference call, while `ChainOfThought` adds a reasoning field before the answer. A `dspy.Module` can combine extraction, validation, and emoji selection into one reusable program.

GEPA uses labeled examples, a metric, and feedback to rewrite a Signature's instructions. It does not train new model weights. A fair before-and-after comparison must use the same held-out test set.

`dspy.ReAct` adds dynamic tool selection: the model reasons, acts through a tool, observes the result, and repeats.

## LangGraph: Make the Flow Explicit

LangGraph organizes execution with three concepts:

- **State** is the shared data passed between steps.
- **Node** reads State and returns the fields it updates.
- **Edge** defines which Node runs next.

```python
class State(TypedDict):
    email: str
    details: EventDetails | None

def extract_node(state: State):
    return {"details": extract_llm.invoke(state["email"])}
```

A conditional Edge checks the extracted details. Complete events continue to the emoji Node; incomplete results go directly to `END`.

| Workflow | Agent |
| --- | --- |
| The developer defines steps and branches | The model chooses its next action and tool |
| Predictable and easier to test | Flexible for varied requests |
| Good for repeatable processes | Requires tighter cost and behavior controls |

## Temporal: Make Execution Durable

Temporal separates orchestration from failure-prone work:

- A **Workflow** defines order, branches, child workflows, and durable timers.
- An **Activity** performs LLM calls, API calls, I/O, and other work that may fail.

```python
details = await workflow.execute_activity(
    extract_event,
    email,
    start_to_close_timeout=timedelta(minutes=1),
    retry_policy=RETRY,
)
```

Workflow code must be deterministic because Temporal reconstructs state by replaying recorded History. Network calls and random behavior belong in Activities.

An Activity can fail twice and succeed on its third retry without changing the Workflow. A durable `workflow.sleep()` also survives a Worker shutdown because the server keeps the timer and execution state.

Completed Activity results are recorded, but production write Activities should still use idempotency keys. A failure after an external write but before completion is recorded can otherwise cause a duplicate write on retry.

## Choosing a Tool

```text
Need typed LLM behavior or prompt optimization?      → DSPy
Need stateful steps, loops, and explicit branching? → LangGraph
Need hours-long execution and failure recovery?     → Temporal
```

Start with the layer your requirements need. Add the others only when their responsibility becomes real; using all three by default adds unnecessary operational complexity.

## Practice Checklist

- [ ] Rebuild the event Signature without copying it.
- [ ] Test emails with and without events.
- [ ] Build a graph whose emoji Node is skipped when extraction is incomplete.
- [ ] Create an Activity that fails twice and succeeds on the third attempt.
- [ ] Stop and restart the Worker during a durable timer.
- [ ] Decide where duplicate prevention, human approval, reminders, and evaluation data belong.

## Review Questions

1. How is a DSPy Signature different from LangGraph State?
2. Why is a conditional Edge more predictable than a ReAct agent?
3. Why should an LLM call not run directly inside a Temporal Workflow?
4. What does GEPA change?
5. Why does a retried write Activity still need idempotency?

## Before Running the Notebook

- Keep API keys in `.env`; never print or commit them.
- GEPA can make many model calls, so check cost and limits first.
- The complete exercise requires the local Temporal development server and the course's `tinycal` helper package.
- Mermaid PNG rendering may call an external service.
- This page is a study-oriented reconstruction, not a claim that every notebook cell was executed successfully.

## Sources

- Local study notebook: `2026-11/langgraph/lecture5.ipynb`
- [DSPy documentation](https://dspy.ai/)
- [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview)
- [Temporal Python SDK documentation](https://docs.temporal.io/develop/python)
