"""Run the pilot queries and pool candidates for independent human judgments.

Use the candidate sheet to record whether the cited branch serves the dish and satisfies
every requested condition. Enter 1, 0, or unsure in label and record the evidence in notes.
Open-now searches use a fixed Phnom Penh time. Review empty queries in checks.csv and use
coverage.csv to find dish and district combinations with few source-backed candidates.
"""

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from food_search import search  # noqa: E402

QUERIES = ROOT / "data/eval/ir_pilot_queries.csv"
K = 5
CHECK_TIME = datetime(2026, 12, 20, 19, tzinfo=search.TZ)


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def judgeable_row(case, place):
    items = search.menu_entries(place.menu)
    keys = search.dish_keys(case["dish"])
    matched = search.matching_dishes(items, keys, k=5)
    price = search.dish_menu_price(place.menu, keys)
    status = search.open_status(place, CHECK_TIME) if case["open_now"] else None
    return {
        "query_id": case["id"], "query": case["query"], "dish": case["dish"],
        "expected_area": case["area"], "price_below_usd": case["max_price"],
        "open_at": CHECK_TIME.isoformat() if case["open_now"] else "",
        "place_id": place.id, "place_name": place.name, "area": search.BKK1 if place.in_bkk1 else place.area,
        "matched_menu_items": "; ".join(str(it.get("name_en") or it.get("name_kh") or it.get("name") or "")
                                       for it in matched),
        "stored_matching_dish_price": price if math.isfinite(price) else "",
        "stored_open_status": "" if status is None else status,
        "source_url": place.source_url, "menu_source_url": place.menu_source_url,
        "hours_source_url": place.hours_source_url, "label": "", "notes": "", "source_checked_on": "",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="a new folder for the pilot results")
    parser.add_argument("--queries", type=Path, default=QUERIES)
    parser.add_argument("--rerank", default="", help="cross-encoder model for the hybrid run")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new directory")

    dataset = search.DATA_DIR / "restaurants.csv"
    inputs = {"restaurants_sha256": dataset, "queries_sha256": args.queries,
              "search_sha256": Path(search.__file__), "bkk1_boundary_sha256": search.BKK1_BOUNDARY}
    input_hashes = {key: fingerprint(path) for key, path in inputs.items()}
    with args.queries.open(encoding="utf-8", newline="") as stream:
        cases = list(csv.DictReader(stream))
    search.init()
    evidence = search.df.loc[search.df[["lat", "lng"]].notna().all(axis=1)
                             & search.df["menu_source_url"].ne("") & search.df["hours_source_url"].ne("")]
    checks, pool, rankings, coverage = [], [], [], []
    rng = random.Random(42)
    for case in cases:
        query = case["query"]
        text, filters = search.parse_query_filters(query)
        limit = float(case["max_price"]) if case["max_price"] else None
        parsed = (filters.get("area") == case["area"] and filters.get("max_price") == limit
                  and bool(filters.get("open_now")) == bool(case["open_now"]))
        baseline = search.bm25_search(text, K)
        search.RERANK_MODEL = ""
        results = search.hybrid_search(query, K, now=CHECK_TIME)
        methods = [("BM25 + fuzzy", baseline), ("Hybrid", results)]
        if args.rerank:
            search.RERANK_MODEL = args.rerank
            results = search.hybrid_search(query, K, now=CHECK_TIME)
            methods.append(("Hybrid + reranker", results))
        selected = list(dict.fromkeys(place_id for _, ranked in methods for place_id in ranked["id"]))
        rng.shuffle(selected)
        for place in search.get_rows(selected).itertuples(index=False):
            pool.append(judgeable_row(case, place))
        for method, ranked in methods:
            for rank, place_id in enumerate(ranked["id"], start=1):
                rankings.append({"query_id": case["id"], "method": method, "rank": rank, "place_id": place_id})

        no_match_expected = case["expect_empty"] == "1"
        if not (limit or case["open_now"] or no_match_expected):
            keys = search.dish_keys(case["dish"])
            menus = evidence.loc[search.area_matches(evidence, case["area"]), "menu"]
            candidates = sum(math.isfinite(search.dish_menu_price(menu, keys)) for menu in menus)
            coverage.append({"dish": case["dish"], "district": case["area"],
                             "priced_menu_candidates_with_coordinates_and_hours_sources": candidates})
        checks.append({
            "query_id": case["id"], "query": query, "lang": case["lang"], "dish": case["dish"],
            "expected_area": case["area"], "parsed_area": filters.get("area", ""),
            "price_below_usd": case["max_price"], "parsed_budget_usd": filters.get("max_price", ""),
            "requested_open_now": bool(case["open_now"]), "parsed_open_now": bool(filters.get("open_now")),
            "filters_parsed": parsed, "expected_no_match": no_match_expected, "hybrid_count": len(results),
            "reranked": results.attrs["reranked"], "unverified": ", ".join(results.attrs["unverified"]),
            "no_match_check": (not len(results) and not results.attrs["unverified"]) if no_match_expected else "",
            "candidate_count": len(selected),
        })

    if any(fingerprint(path) != input_hashes[key] for key, path in inputs.items()):
        raise RuntimeError("Pilot inputs changed during evaluation. Run it again on a stable snapshot.")
    if args.rerank and not any(row["reranked"] for row in checks):
        raise RuntimeError("The cross-encoder did not rerank any results")

    args.out.mkdir(parents=True)
    write_csv(args.out / "checks.csv", checks)
    write_csv(args.out / "rankings.csv", rankings)
    write_csv(args.out / "candidate_judgments.csv", pool)
    write_csv(args.out / "coverage.csv", coverage)
    run = {"completed_at": datetime.now(search.TZ).isoformat(timespec="seconds"), **input_hashes,
           "searchable_places": len(search.df), "queries": len(checks), "top_k": K,
           "open_at": CHECK_TIME.isoformat(), "embedding_model": search.EMBED_MODEL, "reranker": args.rerank}
    (args.out / "run.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    print(f"{len(checks)} queries, {len(pool)} query-place pairs to judge, {sum(r['filters_parsed'] for r in checks)} filter checks passed")
    no_matches = [r for r in checks if r['expected_no_match']]
    print(f"{sum(r['no_match_check'] for r in no_matches)} of {len(no_matches)} expected no-match checks passed")


if __name__ == "__main__":
    main()
