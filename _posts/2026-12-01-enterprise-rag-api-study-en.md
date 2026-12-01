---
title: "Inside My Enterprise RAG API"
date: 2026-12-01 00:00:00 +0900
tags: [RAG, FastAPI, LangChain, PGVector, BM25, RRF, Ragas]
style: border
color: primary
description: "A code walkthrough of policy retrieval, hybrid recommendations, and RAG evaluation."
---

[한국어 버전]({{ '/blog/enterprise-rag-api-study-ko' | relative_url }})

## System flow

![Flowchart for the policy chatbot, personalized recommendations, and RAGAS evaluation]({{ '/assets/images/blog/enterprise-rag-api/rag-flow-en.png' | relative_url }})

> The examples below are excerpts from the submitted commit. `# ...` indicates omitted code.

## 1. Where does chatbot citation [1] come from?

At startup, the server prepares sample files and PGVector collections. `POST /v1/chatbot/documents/index` splits a TXT or PDF document into chunks and stores embeddings with metadata. It skips content hashes already stored under the same document ID. When a chunk changes, the indexer adds the new chunk, leaving older policy text searchable. [Indexing code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/indexer.py)

```python
new_chunks = [c for c in chunks if c.metadata["content_hash"] not in existing_hashes]
skipped_count = len(chunks) - len(new_chunks)

if new_chunks:
    vector_store = get_vector_store(settings.CHATBOT_COLLECTION)
    custom_ids = [f"{doc_id}_{c.metadata['chunk_index']}_{c.metadata['content_hash'][:8]}" for c in new_chunks]
    vector_store.add_documents(new_chunks, ids=custom_ids)
```

For a question about remote-work core hours, `POST /v1/chatbot/ask` retrieves semantically similar HR chunks. `k` caps the candidates, and the score threshold filters out low-similarity results. The request schema defaults `department` to `"인사팀"` (HR). Sending `department: null` searches across departments.

```python
class ChatbotAskRequest(BaseModel):
    question: str = Field(default="재택근무 코어타임은 몇 시부터 몇 시까지인가요?")
    department: str | None = Field(default="인사팀", description="부서 필터 (선택)")
    top_k: int = Field(default=4, ge=1, le=10)
    score_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
```

The retriever applies the department filter when `department` has a value. [Retrieval code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/retriever.py)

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

If retrieval returns no chunks, the server replies that it found no supporting evidence without calling the LLM. Otherwise, it numbers the chunks and passes them to the model. When the model returns citation number `1`, the server maps it to the first chunk’s document ID and page. It validates the citation number’s range. Verifying that the cited text supports the answer requires a separate check. [Citation mapping code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/chatbot/generator.py)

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

## 2. Why use two retrieval methods for recommendations?

BM25 matches exact tokens such as `16ZD90SP-KR0193`. Vector search matches products to a use case even when the wording differs. The catalog contains dozens of variants within some product lines, so semantic similarity alone can surface closely related SKUs with different specifications.

The BM25 tokenizer keeps a hyphenated model code as one token and adds its hyphen-separated parts as extra tokens. This supports queries for both the full code and a base model such as `16zd90sp`.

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

`POST /v1/recommend/personalized` uses the current request and recent search and click history to produce two queries. The BM25 query contains model codes and specs such as `16ZD90SP-KR0193 RTX4070 64GB`. The vector query describes the use case, such as a portable laptop for running several containers on business trips.

Both retrieval paths apply category and budget constraints. The vector path filters in the database using PGVector’s JSONB metadata filter.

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

The BM25 path loads the full collection, filters it in Python, and builds the index per request. This can become a bottleneck as the catalog grows. [BM25 code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/bm25_retriever.py)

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

Reciprocal Rank Fusion (RRF) combines the ranks from result lists with different score scales. A product in only one list receives only that list’s contribution. With the personalized endpoint’s default weights of 0.5 and 0.5 and `rrf_k=60`, a product ranked first by BM25 and fourth by vector search scores `0.5/61 + 0.5/64 ≈ 0.016009`. [RRF code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/hybrid_rrf.py)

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

For three final recommendations, the reranker examines up to six fused candidates (`req.top_k * 2`). It receives the candidates’ original specs and reviews and the purchase-intent summary derived from the activity history. It selects products and writes recommendation reasons. A SKU excluded from the candidate pool cannot be recovered at this step. [Recommendation router](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/recommend/router.py)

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

## 3. How was retrieval quality evaluated?

The evaluation compares two configurations on nine reference questions. The baseline uses vector search. The improved configuration adds query rewriting, filters, hybrid retrieval, and reranking. Both use the same answer-generation prompt.

| Metric | What it checks |
| --- | --- |
| Context precision | Whether relevant evidence ranks high |
| Context recall | Whether retrieval covers the evidence required by the reference answer |
| Faithfulness | Whether the retrieved context supports the generated claims |
| Answer relevancy | How closely the answer addresses the question |

An answer can score well on faithfulness while accurately describing the wrong product variant.

The regression check compares the mean scores for each metric. It passes when every difference is at least -0.02. [Regression check](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/evaluations/regression_service.py)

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

The README reports four runs, each with gains in context precision and recall. One run failed the regression check because faithfulness fell by about 0.03.

The two modes receive different inputs. The baseline receives the question alone. The improved mode also receives predefined activity keywords, category, and budget from the reference dataset. [Evaluation dataset and collection code](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/src/v1/evaluations/dataset_builder.py)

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

How closely the activity history matches the reference answer varies by question.

- Four of the nine questions have a full reference model code in the activity keywords, such as `16ZD90SP-KR0193` in QA-001.
- Four have a base model identifier, such as `SM-X920N`.
- One has general keywords without a model code.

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

The measured change combines the effects of additional inputs and changes to the retrieval pipeline. In QA-001, QA-004, and QA-005, the same full model code already appears in the question, so the baseline also receives it.

To isolate each contribution, start by giving both modes the same category and budget filters. Then repeat the evaluation with full reference model codes removed from activity history. Finally, toggle BM25 while holding the other stages constant. [Reported results](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/README.md)

### Why Answer Relevancy varies across questions

RAGAS generates questions from the answer and compares their embeddings with the original question. If a user asks for a 4TB SSD for outdoor footage backups, an answer that lists only specs may yield a question like “What are this SSD’s capacity and protection rating?” The specs may be correct while the reconstructed question loses the outdoor backup use case and the request for a recommendation.

In the hybrid-only run reported in the README, the short specification question QA-005 scored 0.96, and the outdoor backup question QA-009 scored 0.45. To test the effect of answer wording, keep the retrieved context fixed and repeatedly score a specs-only answer and one that connects the specs to the user’s purpose. [Reported results](https://github.com/mjlee0914/rag-enterprise-api-assignment/blob/20755c3e6011c81474b707edd69bf04057151809/README.md)
