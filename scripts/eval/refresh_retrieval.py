"""Refresh the existing rule-labelled cohort using current top-five results from every method."""

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from eval_build import EVAL, NEAR_KM, QUESTIONS, needs_strong, strong_text, weak_text
from eval_ir_pilot import fingerprint, search
from eval_run import K, average_precision, f1, mrr, ndcg, precision, recall


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--landmarks', type=Path, required=True, help='Frozen landmark coordinates by name')
    parser.add_argument('--rerank', default='BAAI/bge-reranker-v2-m3')
    args = parser.parse_args()
    if args.out.exists():
        parser.error('--out must be a new directory')
    data = search.DATA_DIR / 'restaurants.csv'
    inputs = {'restaurants_sha256': data, 'previous_queries_sha256': EVAL / 'queries.csv',
              'previous_judgments_sha256': EVAL / 'judgments.csv', 'search_sha256': Path(search.__file__),
              'landmarks_sha256': args.landmarks, 'bkk1_boundary_sha256': search.BKK1_BOUNDARY}
    hashes = {key: fingerprint(path) for key, path in inputs.items()}
    cohort = pd.read_csv(EVAL / 'queries.csv', dtype=str)
    previous = pd.read_csv(EVAL / 'judgments.csv').groupby('query')
    specs = {spec[0]: spec for spec in QUESTIONS}
    landmarks = json.loads(args.landmarks.read_text())
    search.init()
    index = search.df.set_index('id')
    searchable = set(index.index)
    scores, judgments, queries, ranks = [], [], [], []
    reranked_queries = 0
    for i, case in enumerate(cohort.itertuples(index=False), start=1):
        query, kind, words, *named_landmark = specs[case.query]
        spot = landmarks[named_landmark[0]] if named_landmark else None
        _, filters = search.parse_query_filters(query)
        area = filters.get('area')
        area_matches = search.area_matches(index, area) if area else None
        search.RERANK_MODEL = ''
        runs = {
            'TF-IDF': search.tfidf_search(query, K), 'TF-IDF + Cosine': search.tfidf_cosine_search(query, K),
            'BM25 + fuzzy': search.bm25_search(query, K), 'Embeddings': search.embedding_search(query, K),
            'Hybrid (no filters)': search.hybrid_search(query, K, use_query_filters=False),
            'Hybrid': search.hybrid_search(query, K, user_loc=spot),
        }
        search.RERANK_MODEL = args.rerank
        reranked = search.hybrid_search(query, K, user_loc=spot)
        reranked_queries += int(reranked.attrs['reranked'])
        runs['Hybrid + reranker'] = reranked
        old = previous.get_group(query).set_index('id')
        old_ids = [pid for pid in old.index if pid in searchable]
        pool = dict.fromkeys(old_ids + [pid for run in runs.values() for pid in run['id']])
        relevant = set()
        for pid in pool:
            place = index.loc[pid]
            document = strong_text(place)
            hit = next((word for word in words if word.lower() in document), '')
            evidence = 'name/menu' if hit else 'none'
            if not hit and not needs_strong(query, kind):
                category = weak_text(place)
                hit = next((word for word in words if word.lower() in category), '')
                evidence = 'category/tags only' if hit else 'none'
            correct_area = area_matches is None or bool(area_matches.at[pid])
            correct_city = not filters.get('city') or place.city == filters['city']
            within_range = spot is None or (pd.notna(place.lat) and pd.notna(place.lng)
                                            and search.haversine_km(*spot, place.lat, place.lng) <= NEAR_KM)
            rule = int(bool(hit) and correct_area and correct_city and within_range)
            changed_by_hand = (pid in old.index and old.at[pid, 'label'] != old.at[pid, 'rule_label']
                               and (area != search.BKK1 or correct_area))
            label = int(old.at[pid, 'label']) if changed_by_hand else rule
            if label:
                relevant.add(pid)
            reason = 'checked by hand' if changed_by_hand else (
                f'{evidence}: {hit or "no rule term"}. Area {correct_area}, city {correct_city}, distance {within_range}.')
            judgments.append({'query': query, 'id': pid, 'label': label, 'rule_label': rule, 'name': place['name'],
                              'dish': place.dish_en, 'area': place.area, 'evidence': evidence, 'reason': reason})
        queries.append({'query': query, 'relevant_ids': ';'.join(pid for pid in pool if pid in relevant),
                        'lang': case.lang, 'kind': kind})
        for method, run in runs.items():
            ids = run['id'].tolist()
            ranks.extend({'method': method, 'query': query, 'rank': rank, 'id': pid}
                         for rank, pid in enumerate(ids, start=1))
            if relevant:
                scores.append({'method': method, 'query': query, 'kind': kind, 'lang': case.lang,
                               'n_relevant': len(relevant), 'P@5': precision(ids, relevant), 'Recall@5': recall(ids, relevant),
                               'F1@5': f1(ids, relevant), 'MAP@5': average_precision(ids, relevant),
                               'MRR': mrr(ids, relevant), 'nDCG@5': ndcg(ids, relevant)})
        if i % 20 == 0:
            print(f'{i}/{len(cohort)} queries', flush=True)

    if any(fingerprint(path) != hashes[key] for key, path in inputs.items()):
        raise RuntimeError('Retrieval inputs changed during the evaluation')
    if not reranked_queries:
        raise RuntimeError('The cross-encoder did not rerank any results')

    frame = pd.DataFrame(scores)
    metrics = ['P@5', 'Recall@5', 'F1@5', 'MAP@5', 'MRR', 'nDCG@5']
    overall = frame.groupby('method', sort=False)[metrics].mean().round(3)
    rng = np.random.default_rng(0)
    intervals = {}
    for method, group in frame.groupby('method', sort=False):
        values = group[metrics].to_numpy()
        means = values[rng.integers(0, len(values), (2000, len(values)))].mean(axis=1)
        low, high = np.percentile(means, [2.5, 97.5], axis=0)
        intervals[method] = {f'{metric} 95% CI': f'{lo:.3f}-{hi:.3f}' for metric, lo, hi in zip(metrics, low, high)}
    args.out.mkdir(parents=True)
    overall.to_csv(args.out / 'eval_results.csv')
    overall.join(pd.DataFrame.from_dict(intervals, orient='index')).to_csv(args.out / 'eval_results_ci.csv')
    frame.to_csv(args.out / 'eval_per_query.csv', index=False)
    for field in ('kind', 'lang'):
        grouped = frame.groupby([field, 'method'])
        grouped[metrics].mean().round(3).assign(questions=grouped.size()).to_csv(args.out / f'eval_by_{field}.csv')
    for name, rows in [('queries', queries), ('judgments', judgments), ('rankings', ranks)]:
        pd.DataFrame(rows).to_csv(args.out / f'{name}.csv', index=False)
    (args.out / 'landmarks.json').write_text(json.dumps(landmarks, indent=2) + '\n')
    run = {'completed_at': datetime.now(search.TZ).isoformat(timespec='seconds'), **hashes,
           'candidate_queries': len(cohort), 'scored_queries': frame['query'].nunique(),
           'without_positive_judgments': [row['query'] for row in queries if not row['relevant_ids']],
           'searchable_places': len(index), 'judgments': len(judgments), 'top_k': K,
           'embedding_model': search.EMBED_MODEL, 'reranker': args.rerank, 'reranked_queries': reranked_queries}
    (args.out / 'run.json').write_text(json.dumps(run, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(overall.to_string(), flush=True)


if __name__ == '__main__':
    main()
