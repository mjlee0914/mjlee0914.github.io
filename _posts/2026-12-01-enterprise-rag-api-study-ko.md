---
title: "엔터프라이즈 RAG API 학습 노트"
date: 2026-12-01 00:00:00 +0900
tags: [RAG, FastAPI, LangChain, PGVector, BM25, RRF, Ragas]
style: border
color: primary
description: "규정 챗봇, 하이브리드 상품 추천, RAG 평가를 코드 예제로 따라가는 학습 노트."
---

[English version]({{ '/blog/enterprise-rag-api-study-en' | relative_url }})

## 전체 흐름

![사내 규정 챗봇, 개인화 상품 추천, RAGAS 평가 흐름도]({{ '/assets/images/blog/enterprise-rag-api/rag-flow-ko.png' | relative_url }})

> 아래 코드는 제출 커밋의 실제 코드에서 발췌했다. 중간을 생략한 곳은 `# ...`로 표시했다.

## 1. 사내 규정 챗봇에서 [1]은 어디서 오는가?

서버는 시작할 때 샘플 규정 파일과 PGVector 컬렉션을 준비한다. 실제 적재는 `POST /v1/chatbot/documents/index`에서 한다. TXT나 PDF를 청크로 나누고 임베딩과 메타데이터를 저장한다. 같은 문서 ID로 이미 저장된 내용 해시와 같은 청크는 건너뛴다. 내용이 바뀐 청크는 새로 추가될 뿐 기존 청크는 지우지 않으므로, 과거 규정이 검색 결과에 남을 수 있다. [인덱싱 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/indexer.py)

```python
new_chunks = [c for c in chunks if c.metadata["content_hash"] not in existing_hashes]
skipped_count = len(chunks) - len(new_chunks)

if new_chunks:
    vector_store = get_vector_store(settings.CHATBOT_COLLECTION)
    custom_ids = [f"{doc_id}_{c.metadata['chunk_index']}_{c.metadata['content_hash'][:8]}" for c in new_chunks]
    vector_store.add_documents(new_chunks, ids=custom_ids)
```

`POST /v1/chatbot/ask`로 재택근무 코어타임을 물으면 질문과 의미가 가까운 인사팀 청크를 찾는다. `k`는 후보 수의 상한이고, 점수 임계치는 유사도가 낮은 후보를 걸러낸다. 요청 스키마에서 `department`의 기본값은 `"인사팀"`이다. `department: null`을 보내면 부서 필터 없이 검색한다.

```python
class ChatbotAskRequest(BaseModel):
    question: str = Field(default="재택근무 코어타임은 몇 시부터 몇 시까지인가요?")
    department: str | None = Field(default="인사팀", description="부서 필터 (선택)")
    top_k: int = Field(default=4, ge=1, le=10)
    score_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
```

검색 함수는 `department` 값이 있을 때만 필터를 추가한다. [검색 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/retriever.py)

```python
def retrieve_policy_chunks(
    question: str,
    department: str | None = None,
    top_k: int = 4,
    score_threshold: float = 0.35,
) -> list[Document]:
    """부서 필터링과 유사도 임계치를 적용해 규정 청크를 검색합니다."""
    vector_store = get_vector_store(settings.CHATBOT_COLLECTION)

    search_kwargs: dict = {"k": top_k, "score_threshold": score_threshold}
    if department:
        search_kwargs["filter"] = {"department": {"$eq": department}}

    retriever = vector_store.as_retriever(
        search_type="similarity_score_threshold",
        search_kwargs=search_kwargs,
    )
    docs = retriever.invoke(question)
    # ...
    return docs
```

검색 결과가 없으면 LLM을 호출하지 않고 근거가 없다고 답한다. 결과가 있으면 청크마다 번호를 붙여 LLM에 전달한다. LLM이 인용 번호로 `1`을 반환하면 서버는 그 번호를 첫 번째 청크의 문서 ID와 페이지에 연결해 출처로 돌려준다. 서버는 번호가 유효한 범위인지만 검사한다. 답변 내용이 근거와 실제로 일치하는지는 따로 검증해야 한다. 부서 필터는 검색 범위를 좁히는 조건이다. [출처 매핑 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/generator.py)

```python
docs = retrieve_policy_chunks(question, department, top_k, score_threshold)
if not docs:
    return {
        "question": question,
        "answer": "제공된 사내 규정에서 관련 내용을 찾을 수 없습니다.",
        "citations": [],
        "retrieved_count": 0,
    }

# ...

# 후처리 - LLM이 실제 인용했다고 밝힌 번호(cited_numbers)에 해당하는 문서 메타데이터만 매핑
citations = []
for num in result.cited_numbers:
    if 1 <= num <= len(docs):
        meta = docs[num - 1].metadata
        citations.append({
            "ref_number": num,
            "doc_id": meta.get("doc_id"),
            "department": meta.get("department"),
            "page": meta.get("page"),
        })
```

## 2. 상품 추천에서 검색을 두 번 하는 이유

두 검색은 잘하는 일이 다르다. BM25는 `16ZD90SP-KR0193` 같은 모델코드처럼 글자가 정확히 같아야 하는 토큰을 잘 찾는다. 벡터 검색은 표현이 달라도 사용 목적이 비슷한 상품을 찾는다. 이 카탈로그에는 같은 라인업의 파생 모델이 수십 개씩 있다. 그래서 벡터 검색만으로는 비슷한 파생 모델이 섞여 들어와 정확한 SKU를 고르기 어렵다.

BM25 토크나이저는 하이픈이 들어간 모델코드를 한 토큰으로 유지하면서, 하이픈으로 나눈 조각도 보조 토큰으로 추가한다. 그래서 전체 코드는 완전 매칭되고, 베이스 모델명(`16zd90sp`)만으로도 매칭된다.

```python
def tokenize_korean_catalog(text: str) -> list[str]:
    """한글 어절, 영문 브랜드, 하이픈/슬래시 모델코드(예: 16zd90sp-kr0193, rtx4070)를 보존하여 토큰화합니다."""
    cleaned = re.sub(r"[^\w\s\-/]", " ", text.lower())
    tokens: list[str] = []
    for raw_token in cleaned.split():
        if len(raw_token) > 1:
            tokens.append(raw_token)
            # 하이픈 결합 모델코드(예: 16zd90sp-kr0193)는 베이스 모델명(16zd90sp)으로도 매칭되도록 보조 토큰 추가
            if "-" in raw_token:
                tokens.extend(part for part in raw_token.split("-") if len(part) > 1)
    return tokens
```

`POST /v1/recommend/personalized`는 현재 요청과 검색·클릭 기록을 받아 검색어를 두 가지로 만든다. BM25용 검색어에는 `16ZD90SP-KR0193 RTX4070 64GB`처럼 모델코드와 스펙을 넣는다. 벡터용 검색어에는 “출장 중 휴대하면서 여러 컨테이너를 돌릴 노트북”처럼 사용 목적을 담는다.

두 검색 모두 카테고리와 예산 조건을 적용하지만 방식이 다르다. 벡터 검색은 PGVector의 JSONB 필터로 DB 안에서 거른다.

```python
conditions: list[dict] = []
if category:
    conditions.append({"category": {"$eq": category}})
if max_budget is not None:
    conditions.append({"price": {"$lte": max_budget}})

if len(conditions) == 1:
    filter_dict = conditions[0]
elif len(conditions) > 1:
    filter_dict = {"$and": conditions}
else:
    filter_dict = None

return store.similarity_search_with_relevance_scores(query, k=top_k, filter=filter_dict)
```

BM25는 컬렉션의 문서를 모두 불러와 Python에서 거른 뒤, 요청마다 인덱스를 새로 만든다. 그래서 상품 수가 늘어나면 BM25 쪽이 병목이 될 수 있다. [BM25 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/bm25_retriever.py)

```python
for content, meta in cur.fetchall():
    metadata = meta or {}
    if category and metadata.get("category") != category:
        continue
    if max_budget is not None and metadata.get("price", 0) > max_budget:
        continue
    docs.append(Document(page_content=content, metadata=metadata))

# ... (search_bm25_catalog)
docs = fetch_filtered_catalog_docs(category=category, max_budget=max_budget)
# ...
tokenized_corpus = [tokenize_korean_catalog(doc.page_content) for doc in docs]
bm25 = BM25Okapi(tokenized_corpus)
```

RRF는 척도가 서로 다른 검색 점수 대신 각 목록에서의 순위를 합친다. 한 목록에만 나온 상품은 그 목록에서 받은 점수만 더해진다. 개인화 추천 API의 기본 가중치 0.5 / 0.5와 `rrf_k=60`을 쓰면, BM25에서 1위이고 벡터 검색에서 4위인 상품의 점수는 `0.5/61 + 0.5/64 ≈ 0.016009`다. [RRF 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/hybrid_rrf.py)

```python
for rank, (doc, raw_score) in enumerate(bm25_hits, start=1):
    pid = doc.metadata.get("product_id")
    registry[pid] = {
        "document": doc,
        "bm25_rank": rank,
        "bm25_raw_score": round(raw_score, 4),
        "vector_rank": None,
        "vector_raw_score": 0.0,
        "rrf_score": bm25_weight * (1.0 / (rrf_k + rank)),
    }

for rank, (doc, raw_score) in enumerate(vector_hits, start=1):
    pid = doc.metadata.get("product_id")
    addition = vector_weight * (1.0 / (rrf_k + rank))
    if pid in registry:
        registry[pid]["vector_rank"] = rank
        registry[pid]["vector_raw_score"] = round(float(raw_score), 4)
        registry[pid]["rrf_score"] += addition
    else:
        registry[pid] = {
            "document": doc,
            "bm25_rank": None,
            "bm25_raw_score": 0.0,
            "vector_rank": rank,
            "vector_raw_score": round(float(raw_score), 4),
            "rrf_score": addition,
        }

ranked_items = sorted(registry.values(), key=lambda x: x["rrf_score"], reverse=True)
```

최종 추천 3개를 요청하면 리랭커는 RRF 상위 후보를 최대 6개(`req.top_k * 2`)까지 검토한다. 리랭커는 후보의 원문 스펙과 리뷰, 그리고 활동 기록으로 만든 구매 의도 요약을 읽는다. 그 뒤 상품을 다시 고르고 추천 이유를 쓴다. 정답 SKU가 이 후보 안에 없으면 리랭커 단계에서는 되살릴 수 없다. [추천 라우터 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/router.py)

```python
rewritten = rewrite_query_from_activity(req.user_request, req.activity_log)

candidates = hybrid_rrf_search(
    keyword_query=rewritten.keyword_query,
    semantic_query=rewritten.semantic_query,
    top_k=req.top_k * 2,
    category=req.activity_log.preferred_category,
    max_budget=req.activity_log.max_budget,
)

recommendations = rerank_and_compress_candidates(
    user_request=req.user_request,
    intent_summary=rewritten.intent_summary,
    hybrid_candidates=candidates,
    top_k=req.top_k,
)
```

## 3. 검색이 개선됐는지 어떻게 확인했나?

Golden QA 9문항으로 두 구성을 비교했다. 기준선은 벡터 검색만 쓰고, 개선 구성은 검색어 변환·필터·하이브리드 검색·리랭킹을 모두 적용한다. 두 모드의 답변 프롬프트는 같다.

| 지표 | 확인하는 내용 |
| --- | --- |
| Context precision | 관련 근거가 상위에 있는가 |
| Context recall | 기준 답변에 필요한 근거를 찾았는가 |
| Faithfulness | 생성된 주장을 검색 문맥이 뒷받침하는가 |
| Answer relevancy | 답변이 질문에 얼마나 관련 있는가 |

검색이 잘못된 파생 모델을 가져와도, 답변이 그 문맥의 스펙을 그대로 설명하면 faithfulness는 높게 나온다. 사용자에게는 오답인데도 그렇다.

회귀 검사는 두 모드의 지표별 평균 차이를 계산하고, 모든 차이가 -0.02 이상일 때만 통과로 판정한다. [회귀 검사 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/evaluations/regression_service.py)

```python
def run_regression_comparison(top_k: int = 3) -> dict:
    """Baseline(vector_only) 대비 Improved(hybrid_rerank)의 성능 향상을 비교 검증합니다."""
    base_samples = collect_pipeline_outputs("vector_only", top_k=top_k)
    hybrid_samples = collect_pipeline_outputs("hybrid_rerank", top_k=top_k)

    base_scored = run_ragas_metrics(base_samples)
    hybrid_scored = run_ragas_metrics(hybrid_samples)

    base_avg = _summarize_averages(base_scored)
    hybrid_avg = _summarize_averages(hybrid_scored)

    improvement_delta = {
        metric: round(hybrid_avg[metric] - base_avg[metric], 4)
        for metric in base_avg
    }

    return {
        "baseline_vector_only": base_avg,
        "improved_hybrid_rerank": hybrid_avg,
        "improvement_delta": improvement_delta,
        "regression_passed": all(delta >= -0.02 for delta in improvement_delta.values()),
    }
```

제출 README에 기록한 네 번의 실행에서 precision과 recall은 매번 올랐다. 한 번은 faithfulness가 약 0.03 떨어져 회귀 검사 전체가 실패했다.

다만 두 모드가 받는 입력이 같지 않다는 점을 함께 봐야 한다. 기준선은 질문만 받는다. 개선 구성은 Golden QA에 미리 적어 둔 활동 기록(`activity_keywords`)과 카테고리·예산 조건도 받는다. [평가 데이터·수집 코드](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/evaluations/dataset_builder.py)

```python
if pipeline_mode == "vector_only":
    # [Baseline] 활동 로그 변환 및 BM25 없이 순수 Vector 검색만 수행 (1,000개 중 파생 모델 구분 취약)
    vec_hits = search_vector_catalog(item.question, top_k=top_k)
    contexts = [doc.page_content for doc, _ in vec_hits]
    # ...
else:
    # [Improved] 활동 로그 Query Rewrite + BM25/Vector 하이브리드 RRF + 메타데이터 필터 + Re-ranking
    log = UserActivityLog(
        recent_searches=item.activity_keywords,
        clicked_products=[],
        preferred_category=item.category,
        max_budget=item.max_budget,
    )
    rewritten = rewrite_query_from_activity(item.question, log)
    candidates = hybrid_rrf_search(
        keyword_query=rewritten.keyword_query,
        semantic_query=rewritten.semantic_query,
        bm25_weight=0.6,
        vector_weight=0.4,
        top_k=top_k * 2,
        category=log.preferred_category,
        max_budget=log.max_budget,
    )
```

활동 기록이 정답과 얼마나 가까운지는 문항마다 다르다.

- 9문항 중 4문항: 정답 모델코드 전체가 들어 있다. 예를 들어 QA-001에는 `16ZD90SP-KR0193`이 들어 있다.
- 4문항: 정답의 베이스 모델명만 들어 있다(예: `SM-X920N`).
- 1문항: 모델코드 없이 일반 키워드만 들어 있다.

```python
{
    "question_id": "QA-001",
    "query_type": "exact_keyword",
    "question": "모델코드 16ZD90SP-KR0193 노트북의 정확한 무게, GPU, RAM 용량과 가격을 알려줘",
    # ...
    "category": "노트북",
    "max_budget": 1800000,
    "activity_keywords": ["16ZD90SP-KR0193", "그램 프로 16 64GB"],
},
```

일부 문항의 활동 기록에 기준 답변의 모델코드가 들어 있으므로, 이번 비교 결과에는 추가 입력의 효과와 검색 구성의 효과가 섞여 있다. QA-001·004·005는 같은 전체 모델코드가 질문에도 이미 들어 있다. 이 세 문항에서는 활동 기록이 기준선에 없던 모델코드를 새로 알려준 것은 아니다.

공정하게 비교하려면 조건을 하나씩 바꿔야 한다. 먼저 기준선에도 같은 카테고리·예산 필터를 준다. 그다음 정답 모델코드가 빠진 활동 기록으로 다시 실행한다. 마지막으로 다른 조건을 고정한 채 BM25만 켜고 꺼서, 각 요소가 얼마나 기여하는지 따로 확인해야 한다. [제출 기록](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/README.md)

### Answer Relevancy가 문항마다 달라지는 이유

RAGAS는 답변을 바탕으로 질문을 역생성하고, 원래 질문과 역생성 질문의 임베딩 유사도를 비교한다. 예를 들어 “야외 촬영 데이터를 백업할 4TB SSD를 추천해 줘”라는 질문에 스펙만 나열하면, 역생성 질문은 “이 SSD의 용량과 방수방진 등급은?”처럼 바뀔 수 있다. 스펙은 맞아도 야외 백업이라는 용도와 추천 의도가 빠지면 점수가 낮아질 수 있다.

제출 README의 하이브리드 단독 평가에서는 짧은 스펙 질문 QA-005가 0.96, 야외 촬영 문항 QA-009가 0.45였다. 이 차이의 원인을 확인하려면 검색 문맥을 고정하고, 스펙만 나열한 답변과 사용자 목적을 설명한 답변을 같은 조건에서 여러 번 채점해 비교할 수 있다. [제출 기록](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/README.md)
