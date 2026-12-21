# ឃ្លានញ៉ាំ (Klean Nham) — Khmer–English Food Search
*Information Retrieval Course Project Presentation*

**Team:** Chhoeun Venghourt · Luch Tithvichea · Heng Hakley  
**App & Demo:** Web Chat (`/`) · "How it Works" Demo (`/demo`) · Telegram Bot (`@Klean_Nham_Bot`) · API Docs (`/docs`)

---

## Slide 1 — Problem & Information Need
- **User:** Phnom Penh residents, students, and visitors looking for where to eat or order food.
- **Bilingual & noisy queries:**
  - English, Khmer, and romanized Khmer (`kuy teav`, `គុយទាវ`, `នំបញ្ចុក`, `amok`)
  - Spelling variants & typos (`carry nodle`, `kuytiew`)
  - Structured constraints (`cheap`, `under $5`, `open now`, `open late`, `in Toul Kork`, `near CADT`, `near me`)
- **Gap in standard map apps:** Weak dish-level search across Khmer/English menus and online-only food sellers.

---

## Slide 2 — Data Collection & Responsible Crawling
- **Multi-source corpus (`data/restaurants.csv`: 14,203 searchable places in Phnom Penh):**
  - Source memberships can overlap. Overture Maps (10,747), Foodpanda Cambodia (2,095), OpenStreetMap (1,605). Canby Publications, Cambodia Yellow Pages and FoodChow supplement coverage.
  - Dish knowledge and recipes include 117 Wikipedia summaries, 56 project-authored summaries, and 99 Food.com recipes.
- **Responsible crawling (`scripts/collect/robots.py`):**
  - Reads `robots.txt` before crawling, skips disallowed paths, enforces `Crawl-delay` (RFC 9309), and uses official APIs with rate limits & named User-Agent.
- **Deduplication & provenance (`scripts/clean/preprocess_and_dedup.py`, `notebook/data_preprocessing.ipynb`):**
  - Spatial near-duplicate removal, phone/brand matching, Phnom Penh scoping (`remove_non_phnom_penh.py`), and facts-only menu cleanup (`remove_template_menus.py`).
  - Every record preserves `source`, `source_url`, `page_url`, and `menu_source`.

---

## Slide 3 — Preprocessing, Inverted Index & Boolean Search
- **Text normalization & tokenization (`backend/food_search/search.py`):**
  - `normalize_text`: Unicode **NFC** normalization (critical for Khmer), zero-width character stripping, whitespace collapse, lowercasing.
  - `tokenize`: English alphanumeric extraction + light plural stemming, Khmer domain vocabulary matching + character **2/3-grams** (since Khmer has no word spaces).
  - **Stop-word removal (`STOP_WORDS`):** English + Khmer function words filtered for classical indexing.
- **Inverted Index (`build_inverted_index`):**
  - Maps terms to document postings with term frequencies across 14,203 searchable places.
- **Boolean Retrieval (`eval_boolean_query`, `boolean_search`):**
  - Recursive-descent parser over inverted-index posting lists supporting **`AND`**, **`OR`**, **`NOT`**, parentheses `(...)`, quoted phrases `"..."`, and implicit `AND`.
  - Example: `pizza AND NOT coffee` → `(pizza AND (NOT coffee))` (results are tie-broken by TF-IDF cosine).

---

## Slide 4 — Classical Search Methods: TF-IDF vs. Cosine vs. BM25
1. **TF-IDF (`tfidf_search`):**
   - Unnormalized dot product over `(1 + log(tf)) * idf` weights.
   - *Strength:* Strong on exact name/area matches when a restaurant has rich text.
   - *Weakness:* Biased toward longer documents with many menu items.
2. **TF-IDF + Cosine Similarity (`tfidf_cosine_search`):**
   - L2-normalized Vector Space Model (`0–1` score).
   - *Strength:* Length normalization can help when documents differ greatly in size.
   - *Weakness:* Length normalization can spread a match across many menu terms.
3. **BM25 + Typo Fix (`bm25_search`):**
   - Term-frequency saturation (`k1`) + soft length normalization (`b`) + RapidFuzz typo correction (`carry nodle` → `curry noodle`) + fuzzy fallback.
   - *Strength:* BM25 + fuzzy scored 0.828 nDCG@5 in the refreshed evaluation.

---

## Slide 5 — Web Graph Analysis (Why Not Applicable)
- **Criterion:** *Build a directed graph from links between pages; apply PageRank and HITS (If applicable).*
- **Why N/A here:**
  - Our corpus consists of structured restaurant/seller entities aggregated from directories, maps, and delivery listings rather than a hyperlinked web graph where restaurants link to one another.
  - Recording `source_url` and `page_url` provides external provenance links to sources/ordering pages, not an internal citation/link graph.
  - Instead of link authority, quality/popularity signals come from venue ratings (`rating_boost`), geographic distance (`haversine_km`), and menu verification.

---

## Slide 6 — Evaluation Setup & Metrics

- Seven methods on the same 160 queries and frozen 14,203-place corpus. The refreshed judgment pool includes the top five from every method.
- P@5 counts relevant results in the five slots. nDCG@5 gives higher weight to relevant results near the top. Bootstrap intervals reflect variation across queries.
- The 42-query pilot and separate 24-query set check parsing and expected empty results. Independent judgments are pending.
- The 20 December answer sample covers 24 searches and six follow-ups and scored **0.949 faithfulness** and **0.900 relevance** on a 0–1 scale with model judges. The older 200-answer sample was graded on 30 November and reported 0.940 faithfulness and 0.724 relevance. The query mixes differ.

---

## Slide 7 — Retrieval Results & Error Analysis

| Method | P@5 | nDCG@5 | 95% nDCG interval |
|---|---:|---:|---:|
| TF-IDF | 0.78 | 0.797 | 0.744-0.850 |
| TF-IDF + Cosine | 0.699 | 0.711 | 0.648-0.771 |
| BM25 + fuzzy | 0.807 | 0.828 | 0.775-0.873 |
| Embeddings | 0.485 | 0.493 | 0.427-0.558 |
| Hybrid (no filters) | 0.784 | 0.804 | 0.753-0.853 |
| Hybrid | 0.896 | 0.914 | 0.879-0.946 |
| Hybrid + reranker | 0.915 | 0.940 | 0.907-0.967 |

All 42 pilot and 24 separate validation queries parsed their requested filters. The strict search returned zero results on all four expected-empty pilot queries and all five expected-empty validation queries. Independent relevance scores are pending both reviewers' judgments. [Retrieval evidence](../../latest/ir/retrieval/)

---

## Slide 8 — Modern Retrieval & RAG (Bonus)
- **Dense search:** Multilingual SentenceTransformer (`paraphrase-multilingual-MiniLM-L12-v2`) in ChromaDB (`hnsw:space: cosine`).
- **Hybrid search:** Min-max normalized BM25 + Cosine Embeddings (`HYBRID_WEIGHT`), query filter parsing, and `haversine_km` distance scoring.
- **Cross-encoder reranking:** `BAAI/bge-reranker-v2-m3` re-scores top candidates (measured in `docs/reports/embedding-experiments.md`).
- **RAG-Fusion (Multi-query + HyDE):** Evaluated via `eval_run.py --fusion`; **off by default** because it made no clear difference to Hybrid + reranker on either test set, while adding latency.
- **Grounded RAG (`backend/food_search/llm.py`):** Gemini / Ollama writes concise answers strictly from retrieved place rows, citing source links and displaying result cards alongside.

---

## Slide 9 — Working Application & Live Demonstration
- **Demo sequence.** Try `រកអាម៉ុកត្រីនៅបឹងកេងកង`, then `fish amok under $9 in Sen Sok`, then `martian moonstone stew in Daun Penh`. Show the menu price source, then the empty result. Point out that delivery and dine-in prices can differ.
- **Web Chat (`/`):** Bilingual English/Khmer chat, voice input/output, location sharing, photo-to-dish recognition (`EfficientNet-B0`), and place cards with source/map links.
- **Interactive IR Demo (`/demo`):**
  - **Ask (RAG):** Inspect query understanding, retrieved & scored rows, and exact LLM prompt.
  - **Compare retrieval:** Side-by-side ranking for **TF-IDF**, **TF-IDF Cosine**, **BM25**, **Embeddings**, and **Hybrid** (with adjustable hybrid weight slider) + live **Boolean search (`AND`, `OR`, `NOT`)** over the inverted index.
  - **Photo (ML) & Data:** Classifier pipeline and corpus coverage charts.

---

## Slide 10 — Architecture, Reproducibility & Key Takeaways
- **One copy of the code:** [notebook/rag_chatbot.ipynb](file:///Users/luchtithvichea/Desktop/project/food-search/notebook/rag_chatbot.ipynb) imports, tests and evaluates the app in `backend/` ([search.py](file:///Users/luchtithvichea/Desktop/project/food-search/backend/food_search/search.py), [api.py](file:///Users/luchtithvichea/Desktop/project/food-search/backend/food_search/api.py), [llm.py](file:///Users/luchtithvichea/Desktop/project/food-search/backend/food_search/llm.py)).
- **Automated verification:** End-to-end `pytest` suite (`tests/test_chatbot.py`) + reproducible eval scripts (`scripts/eval/eval_run.py`, `scripts/eval/eval_generation.py`).
- **Key lesson:** Dense embeddings alone fail on low-resource Khmer and exact restaurant names; combining classical IR (BM25 + inverted index + filters) with embeddings and optional reranking gives the strongest, most reliable system.
