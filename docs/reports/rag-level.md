# What level of RAG is Klean Nham? (updated 20 Dec 2026)

Klean Nham uses a modular RAG architecture. A search turn retrieves restaurant records and a model can write an answer from those records. Follow-up questions can reuse the shown places. Greetings, direct facts, and photo recognition follow their own paths.

The evaluation section records the ranking comparison, the separate validation queries, and the answer-quality sample.

## Level 1: Naive RAG (index → retrieve → generate)

| Part | In Klean Nham | Where |
|---|---|---|
| Indexing | 14,203 places, each one document (name, dish, tags, area, menu, description), cleaned and de-duplicated | `data_preprocessing.ipynb`, `search.clean_df` |
| Vector store | Multilingual MiniLM embeddings in ChromaDB (cosine) | `search.build_text_index` |
| Retrieve | Top places for the question | `search.hybrid_search` |
| Generate | The AI answers from the retrieved rows only, never another place: in the chat, Telegram and the demo's Ask tab. With no model (the user chooses "No AI", or none answers) the chat and Telegram show a one-line lead and the place cards | `llm.build_prompt`, `llm.generate_answer`, `llm.search_answer` |

## Level 2: Advanced RAG (better questions in, better context out)

| Stage | Technique | In Klean Nham | Measured |
|---|---|---|---|
| Before retrieval | Query rewriting | The chat's planning call rewrites a message into a standalone search that keeps the earlier wishes ("any open now?" after "coffee near me" → "coffee open now near me") | conversation tests |
| | Query expansion | English ↔ Khmer dish synonyms (`expand_query`), typo correction (`fix_typos`), filler words removed | per kind: typo, dish_kh |
| | Metadata filters | Price, area, city, rating, open now / late, from the question's words (`parse_query_filters`, `apply_filters`); a condition the data cannot check is reported, not applied | "Hybrid (no filters)" 0.804 vs "Hybrid" 0.914 nDCG@5 |
| | Geocoding | "near CADT" → OpenStreetMap → distance ranking | "near" questions |
| | Multi-query, HyDE | Built and measured, **off by default** (see below) | yes: no clear gain |
| Retrieval | Hybrid search | BM25 + fuzzy + embeddings, min-max fused, + rating / distance / home-city bonus, dish-must-match rule | BM25 0.828, embeddings 0.493, hybrid 0.914 |
| After retrieval | Reranking | Cross-encoder `BAAI/bge-reranker-v2-m3` on the top 10 | 0.914 → 0.94 nDCG@5 |
| | Relevance cut-off | Places that do not really match are dropped: an honest "nothing matches" instead of filler | tests |
| | Context compression | The answer prompt gets only the menu items that matter (dish first, cheapest for a price question, 8 at most) instead of whole menus: the prompt for "cheap coffee near CADT" went from 55,249 to 5,326 characters | `llm.prompt_menu`, test |

## Level 3: Modular RAG (separate modules, chosen per message)

| Module (survey name) | In Klean Nham | Where |
|---|---|---|
| Routing | Each message goes to one path: search, follow-up about the places shown, small talk, recipe, what a dish is, "more", photo, voice | `llm.plan_turn`, `api.answer_chat`, `dishes.recipe_intent` |
| Adaptive retrieval (retrieve only when needed) | Follow-ups ("which one is cheapest?") and small talk are answered without a new search | `llm.answer_followup`, `llm.chat_reply` |
| Memory | The last turns and the places on screen ("number 2", "another one?", "what about amok instead?", "more") | `HISTORY_TURNS`, `context_ids`, `same_search` |
| Search module / tools | OpenStreetMap geocoding; Google Maps place links | `search.geocode_place`, `place_ids.py` |
| Iterative retrieval (search again) | Nothing found → the conditions are dropped one at a time (open now, price, rating; never the area) and the answer says so; words that match nothing → an AI wording that names a known dish | `search.search_with_retry`, `llm.retry_note` |
| Fusion (RAG-Fusion) | Multi-query + reciprocal rank fusion, with guards; measured, off by default | `search.hybrid_search(variants=, hyde=)`, `llm.expand_search` |
| Predict (HyDE) | A made-up "ideal place" sentence searched by embeddings; measured, off by default | same |
| Multimodal input | Photo → dish (EfficientNet, 134 dishes) → search; voice → text → search | `dishes.py`, `voice.py` |
| Facts built from data | Lists, tables, menus and "all share one value" answers are built from the rows, not written by the AI, so they cannot be made up | `llm.facts_answer`, `llm.which_answer` |
| Model fallback | The chosen model, then the next ones in `LLM_MODELS`, then plain cards | `llm.complete` |

## Evaluation

The 20 December retrieval run used the 160-query cohort, 14,203 places, and 12,356 word-rule judgments. Its top-five pool includes all seven methods. The [run files](../../latest/ir/retrieval/) include dataset and code checksums, the per-query results, English and Khmer breakdowns, and the frozen landmark coordinates.

| Method | P@5 | nDCG@5 | 95% nDCG interval |
|---|---:|---:|---:|
| TF-IDF | 0.78 | 0.797 | 0.744-0.850 |
| TF-IDF + Cosine | 0.699 | 0.711 | 0.648-0.771 |
| BM25 + fuzzy | 0.807 | 0.828 | 0.775-0.873 |
| Embeddings | 0.485 | 0.493 | 0.427-0.558 |
| Hybrid (no filters) | 0.784 | 0.804 | 0.753-0.853 |
| Hybrid | 0.896 | 0.914 | 0.879-0.946 |
| Hybrid + reranker | 0.915 | 0.940 | 0.907-0.967 |

The 18 December rule-labelled run reported 0.924 nDCG@5 for hybrid with reranking. The current run uses an updated corpus and a refreshed judgment pool. The separately saved 79-query AI-labelled comparison is also from 18 December. The earlier multi-query and HyDE experiments are described in [Embedding experiments](embedding-experiments.md).

All 42 pilot and 24 separate validation queries parsed their requested filters. The strict search returned zero results on all four expected-empty pilot queries and all five expected-empty validation queries. Independent relevance scores are pending both reviewers' judgments. The filter checks measure parsing and expected empty results. Relevance still needs independent judgments and the prototype's fixed-time results do not establish an establishment's live status.

The 20 December answer sample covers 24 searches and six follow-ups and scored **0.949 faithfulness** and **0.900 relevance** on a 0–1 scale with model judges. The older 200-answer sample was graded on 30 November and reported 0.940 faithfulness and 0.724 relevance. The query mixes differ. The 20 December sample has **0.917 relevance for search answers** and **0.833 for follow-ups**. Each score row records its judge, and the sample combines generated replies with deterministic follow-up and no-match replies. [Answer results](../../latest/ir/generation/eval_generation_summary.csv) · [Evidence spot check](../../latest/ir/generation/spot_check.md)

## What would make it Agentic RAG (level 4)

1. **Self-check before replying**: grade the answer against the rows (as `eval_generation.py` does offline) and rewrite
   or drop an unsupported claim before the user sees it (Self-RAG / CRAG style).
2. **Multi-step questions**: split "a cheap kuy teav place near CADT that is open late and delivers" into steps, search
   for each, and combine.
3. **The model decides when and what to search** (tool calls), instead of the fixed routing rules and one planning call.

Each of these costs extra AI calls per message; on the free Gemini tier (20 calls a day for the stronger models, ~15 a
minute for the light one) that is the real limit.
