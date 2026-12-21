# Independent relevance review

Each reviewer opens their own CSV and works independently. Use the menu source and branch address to verify the exact dish and the requested conditions. For BKK1, verify the sangkat if it is part of the request. A restaurant's general opening hours do not establish when a breakfast-only dish is served.

The sheets cover 213 query–place pairs from BM25, hybrid search, and hybrid search with reranking. The sheets share 63 query–place pairs for measuring reviewer agreement.

Use `1` when the candidate satisfies the question, `0` when the evidence rules it out, and `unsure` when the evidence is incomplete or conflicting. Add a source link or short explanation in `notes` and the date checked. Use the fixed timestamp in `open_at` for opening-hours queries. A delivery price and a dine-in price may differ.

Once both sheets are returned, run from the repository root.

```sh
venv/bin/python scripts/eval/score_ir_holdout.py --run latest/ir/holdout --annotators latest/ir/holdout/annotators/annotator_A.csv latest/ir/holdout/annotators/annotator_B.csv --out results/ir_human_review
```

Agreement uses shared binary judgments. Queries with unresolved or missing judgments are listed separately and excluded from ranking averages. Expected no-match cases are reported separately in `checks.csv` and `human_per_query.csv`.
