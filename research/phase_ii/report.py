"""Offline public audit. Run from the repository root. No reserved scores are loaded."""
import argparse
from collections import Counter, defaultdict
import json
from random import Random
from statistics import fmean

from research import cross_model_checkpoint as ck
from research import cross_model_family_split as ancestry
from research.cross_model_three_sweeps import REVIEW
from research.cross_model_v1.transport import require
from .audit import audit

HOME = ck.HOME
STUDY = HOME / 'paired-study'
REGISTRY = HOME / 'registry'
MANIFEST = '71dce150492b92e6428c79f6b03878a6eb5acab9a72702308957276a919f660c'
INDEX = '9185a7e853b78b00d62a19cd1420b57704360cbe3c4725074f16d45f327310d3'


def archive(history, index, primary):
    """Count extra records separately, without adding historical rows to any matched trial."""
    require(len(history) == len({r['episode'] for r in history}), 'Repeated historical record')
    branches = {'history': (len(history), sum(r['trajectory'] for r in history)),
                'history_separate': (len(index['research_only']), 0),
                'primary': (len(primary), sum(r['reviewed'] for r in primary))}
    seen = {r['trial'] for r in primary}
    for name, folder in [('early_pilot', HOME), ('compatibility', STUDY),
                         *((k, STUDY/k) for k in ('derived', 'validation', 'continuation',
                                                  'recovery', 'checker-retest'))]:
        counts = Counter()
        for kind in ('training', 'interruptions'):
            for path in (folder/kind).glob('*.json'):
                if folder == STUDY and path.stem != ck.PILOT:
                    continue
                data = ck.read(path)
                require(data['trial'] not in seen and data['requests'], 'Overlapping branch or no receipt')
                seen.add(data['trial'])
                counts[kind] += 1
        branches[name] = (sum(counts.values()), counts['training'])
    totals = tuple(map(sum, zip(*branches.values())))
    frozen = ck.read(STUDY/'sweeps-0888.json')
    require(totals == (frozen['records'], frozen['available_tool_trajectories']), 'Branch totals')
    return dict(branches=branches, records=totals[0], reviewed=totals[1])


def buckets(rows, key):
    out = defaultdict(list)
    for r in rows:
        out[r[key]].append(r)
    return dict(out)


def totals(rows):
    counts = Counter()
    for r in rows:
        counts.update(starts=1, tokens=r['tokens'], actions=len(r['events']), responses=r['responses'])
        for key in ('submitted', 'submitted_untested', 'reviewed', 'exhausted', 'tests',
                    'no_change', 'returns', 'rejected', 'denied_tests','after_cap_edits',
                    'after_cap_changes', 'post_fail_retest', 'regression_observed',
                    'repair_opportunity_chain', 'last_pass_changed', 'prior_pass_restored'):
            counts[key] += r[key]
        counts[{'PASS':'first_pass','FAIL':'first_fail','INVALID':'first_invalid',
                'NONE':'no_test','ENV_ERROR':'first_env_error'}[r['first']]] += 1
        counts[{1:'success', 0:'failure', None:'null'}[r['reward']]] += 1
        counts['binary'] += r['reward'] is not None
        counts['invalid_submission'] += r['category'] == 'invalid_submission'
        counts['same_byte_binary'] += r['public_binary'] and r['reward'] is not None
        counts['exhaustion_seen_before_untested_change'] += (
            r['submitted_untested'] and r['exhaustion_seen_before_change'])
        counts['untested_exhausted'] += r['submitted_untested'] and r['exhausted']
        counts['first_pass_tokens'] += r['first_pass_tokens'] or 0
        counts['ever_passed'] += r['first_pass_tokens'] is not None
        counts['tokens_after_first_fail_response'] += (
            r['tokens']-r['first_failure_tokens'] if r['first_failure_tokens'] is not None else 0)
    return dict(counts)


def paired(rows, iterations=4000):
    """Equal-weight mean of cluster contrasts. Missing trials stay in the start denominator."""
    sample = [r for r in rows if not r['review_condition']]
    result = {}
    for key in ('task','condition','base','family','keep_together'):
        contrasts, binary, low, high, complete_pairs = [], [], [], [], []
        paired_n = 0
        for members in buckets(sample, key).values():
            groups = buckets(members, 'provider')
            d, q = (totals(groups[k]) for k in ('deepseek', 'qwen'))
            n = d['starts']
            require(n == q['starts'], 'Unbalanced comparison')
            by_service = [{(r['condition'], r['repeat']):r['reward'] for r in groups[k]}
                          for k in ('deepseek','qwen')]
            left, right = by_service
            require(left.keys() == right.keys() and len(left) == n, 'Unpaired slots')
            known = [left[k]-right[k] for k in left if None not in (left[k],right[k])]
            if known:
                complete_pairs.append(fmean(known))
                paired_n += len(known)
            delta = (d.get('success', 0)-q.get('success', 0))/n
            contrasts.append(delta)
            low.append(delta-q.get('null', 0)/n)
            high.append(delta+d.get('null', 0)/n)
            if d['binary'] and q['binary']:
                binary.append(d.get('success', 0)/d['binary']-q.get('success', 0)/q['binary'])
        result[key] = dict(groups=len(contrasts), start_gap=fmean(contrasts),
                           binary_groups=len(binary), binary_gap=fmean(binary) if binary else None,
                           complete_pair_n=paired_n, complete_pair_groups=len(complete_pairs),
                           complete_pair_gap=fmean(complete_pairs) if complete_pairs else None,
                           missing_range=[fmean(low), fmean(high)])
        if key == 'base':
            rng = Random(888)
            means = sorted(fmean(rng.choices(contrasts, k=len(contrasts))) for _ in range(iterations))
            result[key]['resampled_base_quantiles'] = [means[iterations//40], means[-1-iterations//40]]
    return result


def linkage(rows):
    """Ablate edge classes to explain connectivity, never to relax a split constraint."""
    strong = ancestry.build()
    require(strong == ck.read(ancestry.OUTPUT), 'Changed parent constraints')
    groups = {v:k for k,values in strong['keep_together'].items() for v in values}
    for row in rows:
        row['keep_together'] = groups[row['task']]
    for versions in buckets([r for r in rows if r['source']], 'source').values():
        require(len({r['keep_together'] for r in versions}) == 1, 'Unresolved shared delivery')
    sizes = {}
    for fields in [('base',), ('family',), ('initial',), ('base','family','spec'),
                   ('base','family','spec','initial'), ('keep_together',)]:
        parent = {}
        def root(k):
            while k in parent:
                k = parent[k]
            return k
        owner = {}
        for r in rows:
            for field in fields:
                identity = r[field]
                if identity is None:
                    continue
                a = root(owner.setdefault((field,identity), r['task']))
                b = root(r['task'])
                if a != b:
                    parent[max(a,b)] = min(a,b)
        clusters = Counter(root(r['task']) for r in rows)
        sizes['+'.join(fields)] = dict(components=len(clusters), largest=max(clusters.values()))
    shared = []
    for digest, members in buckets(rows, 'initial').items():
        if len({r['base'] for r in members}) > 1:
            shared.append(dict(sha256=digest, bases=len({r['base'] for r in members}),
                               files=sorted({r['file'] for r in members}), trials=len(members)))
    return dict(historical=strong['previous'], with_parents=strong['current'],
                largest_historical_group=max(map(len,strong['keep_together'].values())),
                components=sizes, shared_starters=shared)


def complexity(entry):
    """Observable obligations, not a ranking of cognitive difficulty."""
    if entry.get('required_faults'):
        return 'fault_targets_' + str(len(entry['required_faults']))
    labels = set(entry.get('capabilities', []))
    features = sorted(labels & {'byte_lanes','address_data_phase','target_switch','ro','w1c',
                                'rw','exact_access_waits','reset_cancellation'})
    return '+'.join(features) or 'other_or_unmapped'


def load():
    require(ck.sha(STUDY/'manifest-0888.json') == MANIFEST
            and ck.sha(STUDY/'inventory-0888.json') == INDEX, 'Unexpected checkpoint')
    entries, matrix = ck.campaign.inventory(REGISTRY)
    index = ck.read(REGISTRY/'index.json')
    manifest = ck.read(STUDY/'manifest-0888.json')
    require(manifest['registry'] == ck.sha(REGISTRY/'index.json'), 'Registry drift')
    results = ck.read(STUDY/'inventory-0888.json')['results']
    require(len(matrix) == len(results) == 888 and set(results) == {s['trial'] for s in matrix},
            'Incomplete primary matrix')
    rows, seen = [], set()
    for position, slot in enumerate(matrix, 1):
        trial = slot['trial']
        result = results[trial]
        require(all(result[k] == v for k,v in slot.items()), 'Slot mismatch')
        entry = entries[slot['condition']]
        require(entry['task_id'] == slot['task'] and not entry.get('alias'), 'Task drift')
        for kind, digest in manifest['files'][trial].items():
            require(ck.sha(STUDY/kind/(trial+'.json')) == digest, 'Changed projection ' + trial)
        file = 'training' if result['reviewed'] else 'interruptions'
        data = ck.read(STUDY/file/(trial+'.json'))
        require(data['trial'] == trial and data['provider'] == slot['provider'], 'Projection drift')
        row, receipts = audit(data, entry, result)
        for key in receipts:
            require(key and key not in seen, 'Repeated response receipt')
            seen.add(key)
        row.update(complexity=complexity(entry), test_cap=entry['public_tests'],
                   capabilities=entry.get('capabilities'), faults=entry.get('required_faults'),
                   position=position, review_condition=slot['condition']==results[REVIEW]['condition'])
        rows.append(row)
    links = linkage(rows)
    history = ck.campaign.lines(REGISTRY/'history.jsonl')
    meta = dict(manifest=MANIFEST, checkpoint=INDEX, receipts=len(seen), linkage=links,
                bases=len(index['bases']), entries=len(entries), conditions=len(buckets(rows,'condition')),
                archive=archive(history, index, rows))
    return rows, meta


def summary(rows):
    groups = {}
    for key in ('provider','kind','family','base','task','goal','start','first','keep_together',
                'test_cap','complexity','feedback','public_protocol'):
        groups[key] = {str(k) if k is not None else 'unknown':totals(g) for k,g in buckets(rows, key).items()}
    untested = [r for r in rows if r['submitted_untested']]
    stable = {}
    comparable = [r for r in rows if not r['review_condition']]
    for model, runs in buckets(comparable, 'provider').items():
        c = Counter()
        for members in buckets(runs, 'condition').values():
            labels = {r['reward'] for r in members}
            c['unknown' if None in labels else 'mixed' if len(labels) > 1
              else 'all_pass' if 1 in labels else 'all_fail'] += 1
        stable[model] = c
    return dict(all=totals(rows), repeats=stable,
                distinct_success_files=len({r['source'] for r in rows if r['reward'] == 1}), categories=Counter(r['category'] for r in rows),
                stops=Counter(r['stop'] for r in rows), grouped=groups,
                untested={str(k):totals(g) for k,g in buckets(untested,'exhausted').items()},
                paired=paired(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--view', choices=['summary','rows','full'], default='summary')
    parser.add_argument('--trial')
    args = parser.parse_args()
    rows, meta = load()
    if args.view == 'rows' or args.trial:
        selected = [r for r in rows if not args.trial or r['trial'] == args.trial]
        require(selected, 'Unknown trial')
        for row in selected:
            print(json.dumps(row, sort_keys=True))
    else:
        stats = summary(rows)
        if args.view == 'summary':
            stats.pop('grouped')
        print(json.dumps(dict(**meta, **stats), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
