"""Cross-stage decisions. The sealed original order always precedes supplementary starts."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import mean

from research.cross_model_v1 import campaign
from .coverage import ROOT, freeze, read, digest, require, order
from .matrix import gaps, new_starts
from .stability import progress

LEGACY = Path('experiments/cross-model-v1/registry')


def check_bindings(history, bundle, checked):
    """Operator-only. A resolved backend does not prove an industrial grade will run."""
    entries, schedule = campaign.inventory(LEGACY)
    active = {r['task_id']:r for r in campaign.pool.catalog(compact=True)}
    records = {r['config']:r for r in history if r['phase']=='primary'}
    require(len(records)==148 and set(records)=={s['condition'] for s in schedule},'Historical drift')
    for key,entry in sorted(entries.items()):
        if entry.get('alias'):
            continue
        row = records[key]
        require(entry['task_id']==row['task'] and all(entry[k]==row[k] for k in ('spec','initial')),
                'Input changed')
        if entry['kind']=='activity':
            require(active[entry['task_id']].items()<=entry.items(),'Activity changed')
        task,files,grader,replay = campaign.adapters.select(entry,bundle,checked)
        require(callable(replay) and callable(grader.grade) and set(files)=={'spec.md',task['deliverable']}
                and digest(files['spec.md'])==entry['spec'] and
                digest(files[task['deliverable']])==entry['initial'],'Unbound backend')
        yield dict(condition=key,task=row['task'],version=entry['gate'],scope=entry['kind'],
                   paused=row['status']=='paused',bound=True,cause=None)


def legacy(history, bindings):
    entries, _ = campaign.inventory(LEGACY)
    groups = defaultdict(list)
    for r in history:
        if r['phase']=='primary':
            groups[r['config']].append(r)
    require(len(groups)==len(bindings)==148 and set(groups)=={b['condition'] for b in bindings},
            'Incomplete primary set')
    for b in bindings:
        k = b['condition']
        cohort = groups[k]
        ds = [r for r in cohort if r['provider']=='deepseek']
        require(Counter(r['provider'] for r in cohort)=={'deepseek':3,'qwen':3} and
                all((r['task'],r['spec'],r['initial'])==(b['task'],entries[k]['spec'],entries[k]['initial'])
                    for r in cohort) and b['version']==entries[k]['gate'] and
                b['paused']==any(r['status']=='paused' for r in cohort),'Qualification drift')
        correct = sum(r['reward']==1 for r in ds)
        binary = sum(r['reward'] is not None for r in ds)
        action = ('quarantine' if b['paused'] else 'recover_binding' if not b['bound'] else
                  'check_stops' if binary<3 else 'challenge_positive' if correct==3 else
                  'check_counterexample' if not correct else 'recheck_both')
        yield dict(b,family=ds[0]['family'],activity=ds[0]['activity'],base=ds[0]['base'],
                   group=ds[0]['joint'],action=action,starts=3,binary=binary,success=correct,
                   max_tokens=max(r['tokens'] for r in ds),industrial_seconds=None,
                   trials=sorted(r['trial'] for r in cohort),
                   fresh_after_gate=0 if b['paused'] else 2)


def allocation(original, history, fresh):
    """No success based replacement. Only confirmed incomplete traces add independent work."""
    queue = list(order(original))
    launches = {r['trial']:r for r in fresh}
    done = set(launches)
    approved = {j['trial']:j for j in queue}
    supplements = []
    for j in queue:
        if j['trial'] not in done:
            continue
        r = launches[j['trial']]
        if not r['reviewed']:
            require((r['category'] in ('infrastructure_storage','simulation_inconclusive') or r.get('stop')=='truncated_call')
                    and r['reward'] is None and
                    r['interrupted'],'Unreviewed stop requires operator investigation')
            name = 'supplement-'+j['trial']
            supplements.append(dict(j,trial=name,incident=j['trial'],stop=r.get('stop')))
    approved.update((j['trial'],j) for j in supplements)
    require(len(fresh)==len(done) and done<=set(approved) and all(
        r['config']==approved[r['trial']]['config'] and
        (r['provider'],r['model'])==('deepseek','deepseek-flash') for r in fresh),'Unplanned trial')
    status = progress(original,history,fresh)
    remaining = [j for j in queue+supplements if j['trial'] not in done]
    require(Counter(j['config'] for j in remaining)==
            Counter({x['config']:x['needed'] for x in status['cells']}),'Deficit disagreement')
    costs = defaultdict(list)
    for r in fresh:
        costs[r['config']].append(r['tokens'])
    for j in remaining:
        cost = round(mean([j['forecast'],*costs[j['config']]]))
        yield dict(j,estimate=cost,reason='new_observation_after_incomplete_trace'
                   if 'incident' in j else 'original_repeat_deficit')


def engineering(report):
    """Cover unsolved capabilities even when a low-cost solver has no row to sample."""
    for x in report:
        flags = x['gaps']
        action = next((k for k in ('challenge_first','build_or_qualify','pilot_required',
                       'verify_current_entry','inspect_nulls','repetition_gap','limited_base_coverage',
                       'no_second_confirmed_group','one_artifact_type_or_unknown') if k in flags),None)
        yield {k:x[k] for k in ('id','domain','families','activity','obligation','tools','gaps')} | dict(
            action=action or 'observe',open_cells=x['current_entry_evidence']['configurations'],
            historical_cells=x['history']['configurations'])


def plan(history, folder, index, pin, out):
    from . import receipts
    intake = json.loads((ROOT/'intake.json').read_text())
    require(digest(history)==intake['history'] and digest(ROOT/'original.jsonl')==intake['files']['original'],
            'Bad planning frame')
    prior = list(read(history))
    original = list(read(ROOT/'original.jsonl'))
    fresh = list(receipts.load(folder,index,pin))
    jobs = list(allocation(original,prior,fresh))
    require(digest(ROOT/'bindings.jsonl')=='4a8ec1a40fc7b08a8214daa911d3d2ff4c95436ad182c754c13c8a56e07755ce',
            'Changed qualification snapshot')
    old = list(legacy(prior,list(read(ROOT/'bindings.jsonl'))))
    # Leave the prospective inventory at its frozen cut. Track additions separately by verified config.
    needs = list(engineering(gaps(prior,list(new_starts()))))
    out.mkdir()
    seals = {k:freeze(out/(k+'.jsonl'),rows) for k,rows in
             [('work',jobs),('legacy',old),('directions',needs)]}
    state = dict(files=seals,original=digest(ROOT/'intake.json'),receipts=pin,
                 launches=len(fresh),remaining=len(jobs),estimated_tokens=sum(j['estimate'] for j in jobs),
                 reviewed=sum(r['reviewed'] for r in fresh),
                 interrupted=sum(not r['reviewed'] for r in fresh),
                 renewals=Counter(x['action'] for x in old),directions=Counter(x['action'] for x in needs))
    freeze(out/'decision.jsonl',[state])
    return state


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('history','folder','index','out'):
        p.add_argument(key,type=Path)
    p.add_argument('--sha256',required=True)
    args = p.parse_args()
    print(json.dumps(plan(args.history,args.folder,args.index,args.sha256,args.out)))
