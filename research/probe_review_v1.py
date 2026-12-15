"""Recheck the bounded stimulus condition on public artifacts, without rerunning VCS.

The public calculation is an independent explanation of observations. It does
not assign rewards or use reserved results. A disagreement requires review.
"""
from pathlib import Path
import json
from research.rollout_round2 import read, require, sha, load_training
from task_families.register_probes_v1.oracle import DEVICES, predict, parse, score

ROOT = Path('experiments/semantic-calibration-v1')


def explain(raw, goal):
    try:
        rows = parse(raw)
    except ValueError:
        return dict(category='invalid_submission',pairs=None)
    bank = [[predict(row,device) for device in DEVICES] for row in rows]
    answer = score(rows,goal,bank)
    labels = ('correct',*DEVICES[2:])
    signatures = list(zip(*bank))
    del signatures[1]
    pairs = [[labels[i],labels[j]] for i in range(len(labels)) for j in range(i)
             if signatures[i]==signatures[j]]
    # Subsets are an offline property of observed word pairs, never an
    # additional public test or a new model-visible verdict.
    counts = [len(set(devices)) for devices in bank]
    exchange = [bool((x[0] & 1) != ((x[0] >> 3) & 1)) for x in rows]
    return dict(signature_counts_by_probe=counts,asymmetric_rw_outer_lanes=exchange,
                combination_required=answer['distinct_signatures']==5 and max(counts)<5,
                category=answer['category'],pairs=pairs,detected=answer['detected'],
                signatures=answer['distinct_signatures'],probes=len(rows))


def review(wave):
    folder = ROOT/wave
    output = []
    for row in read(folder/'summary.json')['rows']:
        if row['block'] != 'B':
            continue
        trial = row['trial_id']
        episode, = [e for e in read(ROOT/'B-plan.json')['episodes'] if e['trial_id']==trial]
        materials = folder/'exchange'/trial
        record, = load_training(materials/'manifest.json',row['manifest_sha256'])
        for event in record['tool_events']:
            obs = event['observation']
            if (not event['executed'] or event['action']['tool'] not in ('test','submit')):
                continue
            final = event['action']['tool']=='submit'
            index = event['action_index']
            source = obs['source_sha256']
            artifact = materials/'artifacts'/(source+('.json' if final else '.txt'))
            require(sha(artifact)==source,'Missing candidate')
            expected = explain(artifact.read_bytes(),episode['goal'])
            actual = record['outcome']['category'] if final else obs['category']
            require(expected['category']==actual,'Signature model disagrees with actual run')
            output.append(dict(trial=trial,action=index,role='terminal' if final else 'public',
                               source_sha256=source,goal=episode['goal'],**expected))
    return dict(scope='Offline explanation only. No new model feedback or grades.',events=output)


if __name__ == '__main__':
    import sys
    result = review(sys.argv[1])
    with Path(sys.argv[2]).open('x') as out:
        json.dump(result,out,indent=2)
        out.write('\n')
