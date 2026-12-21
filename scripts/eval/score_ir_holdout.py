"""Prepare blind review sheets or score returned independent judgments for a saved run."""

import argparse
import json
from pathlib import Path

import pandas as pd

from eval_agree import kappa
from eval_run import K, ndcg, precision


def prepare(run, out):
    pool = pd.read_csv(run / 'candidate_judgments.csv', dtype=str, keep_default_na=False)
    # Eight shared questions span both languages, a price limit, hours, and expected empty results.
    shared = {'H02', 'H06', 'H09', 'H11', 'H15', 'H18', 'H20', 'H21'}
    remaining = sorted(set(pool.query_id) - shared)
    out.mkdir(parents=True, exist_ok=False)
    for side, own in [('A', remaining[::2]), ('B', remaining[1::2])]:
        part = pool[pool.query_id.isin(shared | set(own))]
        part.to_csv(out / f'annotator_{side}.csv', index=False)


def score(run, out, annotators):
    keys = ['query_id', 'place_id']
    pool = pd.read_csv(run / 'candidate_judgments.csv', dtype=str)
    allowed = set(pool[keys].itertuples(index=False, name=None))
    labeled = []
    for path in annotators:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)[keys + ['label']]
        pairs = set(frame[keys].itertuples(index=False, name=None))
        if not pairs <= allowed or frame.duplicated(keys).any() or not frame.label.isin(['0', '1', 'unsure', '']).all():
            raise ValueError(f'{path} contains duplicate or invalid judgments for this run')
        labeled.append(frame)
    a, b = labeled
    shared = a.merge(b, on=keys, suffixes=('_A', '_B'))
    both = shared[shared.label_A.isin(['0', '1']) & shared.label_B.isin(['0', '1'])]
    if not len(both):
        raise ValueError('At least one shared pair needs a binary judgment from both reviewers')
    combined = pd.concat([a, b]).groupby(keys).label.agg(set)
    labels = {key: int(next(iter(values))) for key, values in combined.items() if values in ({'0'}, {'1'})}
    checks = pd.read_csv(run / 'checks.csv', dtype={'query_id': str}).set_index('query_id')
    runs = pd.read_csv(run / 'rankings.csv', dtype={'query_id': str, 'place_id': str})
    by_query = []
    excluded = []
    for query, group in pool.groupby('query_id'):
        query_pairs = list(group[keys].itertuples(index=False, name=None))
        if not all(key in labels for key in query_pairs):
            excluded.append(query)
            continue
        relevant = {key[1] for key in query_pairs if labels[key]}
        for method in runs.method.unique():
            ids = runs[(runs.query_id == query) & (runs.method == method)].sort_values('rank').place_id.tolist()
            by_query.append({'method': method, 'query_id': query, 'P@5': precision(ids, relevant),
                             'nDCG@5': ndcg(ids, relevant) if relevant else None,
                             'expected_no_match': bool(checks.loc[query, 'expected_no_match']),
                             'returned_places': len(ids), 'positive_judgments': len(relevant)})
    out.mkdir(parents=True, exist_ok=False)
    scores = pd.DataFrame(by_query, columns=['method','query_id','P@5','nDCG@5','expected_no_match',
                                            'returned_places','positive_judgments'])
    scores.to_csv(out / 'human_per_query.csv', index=False)
    with_positives = scores[scores.positive_judgments > 0]
    with_positives.groupby('method')[['P@5','nDCG@5']].mean().to_csv(out / 'human_metrics.csv')
    report = {'shared_binary_judgments': len(both), 'agreement': float((both.label_A == both.label_B).mean()),
              'cohen_kappa': float(kappa(both.label_A, both.label_B)),
              'queries_with_positive_labels_scored': with_positives.query_id.nunique(),
              'excluded_incomplete_or_disputed_queries': excluded}
    (out / 'human_agreement.json').write_text(json.dumps(report, indent=2) + '\n')
    both[both.label_A != both.label_B].to_csv(out / 'disagreements.csv', index=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--annotators', type=Path, nargs=2)
    args = parser.parse_args()
    if args.annotators:
        score(args.run, args.out, args.annotators)
    else:
        prepare(args.run, args.out)
