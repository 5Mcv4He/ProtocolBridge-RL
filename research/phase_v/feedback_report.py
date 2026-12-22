"""Reduce three pinned operator studies without mixing trials, controls or comparisons."""
from collections import Counter
import json
from pathlib import Path
from research.phase_iv6.coverage import require
from . import consume

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v/session'
PINS = {
    'blind':'4d2a58bc6952517188d6fcadeeb1715adb7a1ca0af2f1d637e3cc39eb7a417de',
    'history':'b83c060b45b81c429d1429078c44a0022e8923e3540dfe3ea421a406727ee39b',
    'probes':'afb7a7c04d067053250df61bdddbb0bb453055f7fa50d224e6f5600997bd599a',
}


def controls(rows):
    result = Counter()
    for r in rows:
        legs = r['legs']
        require(len(legs) in (1,2) and len({s['prompt'] for s in legs})==1,'Unmatched prompts')
        result['sessions'] += len(legs)
        for s in legs:
            scores = s['scores']
            require(len(scores)==len(r['answers'])==len(s['feedback'])-1 and
                    scores[s['own']]==[1,1] and all(a==b for a,b in scores),
                    'Unverified or divergent control')
            statuses = [v[0] for v in s['feedback'][1:]]
            first = statuses.index('PASS') if 'PASS' in statuses else 0
            require(first==s['selected'] and scores[first]==[s['reward'],s['heldout']],
                    'Wrong public selection')
            result['candidates'] += len(scores)
            result['public_terminal_gap'] += sum((status=='PASS')!=(score[0]==1)
                                                for status,score in zip(statuses,scores,strict=True))
        if len(legs)==1:
            continue
        a,b = legs
        result['pairs'] += 1
        result['common_winner'] += any(x[0]==y[0]==1 for x,y in zip(a['scores'],b['scores'],strict=True))
        result['draft_differs'] += a['feedback'][0]!=b['feedback'][0]
        result['first_differs'] += a['feedback'][1]!=b['feedback'][1]
        result['fixed_both'] += a['scores'][0][0]==b['scores'][0][0]==1
        result['selected_both'] += a['reward']==b['reward']==1
        result['fixed_pass'] += sum(s['scores'][0][0]==1 for s in legs)
        result['selected_pass'] += sum(s['reward']==1 for s in legs)
    return dict(result,configs=len({s['config'] for r in rows for s in r['legs']}))


def model(rows):
    changes = [r['change'] for r in rows if r['change']]
    require(all(c['before']-c['fixed']+c['introduced']==c['after'] for c in changes),
            'Behavior accounting error')
    return dict(starts=len(rows),submitted=sum(r['submitted'] for r in rows),
                binary=sum(r['reward'] is not None for r in rows),
                correct=sum(r['reward']==1 for r in rows),repairs=sum(r['repair'] for r in rows),
                matching_first=sum(r['first']['bytes'] for r in rows),
                matching_final=sum(r['final']['bytes'] for r in rows),
                successful_bytes=sum(r['final']['bytes'] and r['reward']==1 for r in rows),
                first_behavior=sum(r['first']['same_behavior'] for r in rows),
                final_behavior=sum(r['final']['same_behavior'] for r in rows),
                comparable=len(changes),fixed_some=sum(c['fixed']>0 for c in changes),
                regressed_while_fixing=sum(c['fixed']>0 and c['introduced']>0 for c in changes))


def paired(history,probes,by_config):
    from .policy_results import OBS
    waves = list(consume.authenticated(DATA.parent/'paired/observations.jsonl',OBS))
    h = {r['trial']:r for r in history if by_config[r['config']]['panel']=='conflict'}
    matched = {}
    for seq,wave in enumerate(waves):
        for detail in wave['details']:
            row = h.pop(detail['trial'])
            require(detail['reward']==row['reward'],'Different decision')
            matched[seq,row['config']] = row
    require(not h and len(matched)==192 and len(waves)==3,'Incomplete conflict data')
    counts = {k:Counter() for k in ('declared','additional')}
    for pair in probes:
        if pair['panel']!='conflict' or len(pair['legs'])!=2:
            continue
        a,b = [r['config'] for r in pair['legs']]
        require(by_config[a]['initial']==by_config[b]['initial'],'Changed starter')
        declared = by_config[a]['origin'] in ('shared','rewrite','coupled','blank')
        result = counts['declared' if declared else 'additional']
        result['pairs'] += 1
        scores = []
        for k in range(len(waves)):
            x,y = matched[k,a],matched[k,b]
            scores.append(x['reward']==y['reward']==1)
            eligible = all(not z['prior_test'] and z['first']['valid'] for z in (x,y))
            first_pass = eligible and x['first']['correct'] and y['first']['correct']
            result['both_evaluable_before_test'] += eligible
            result['first_both_before_test'] += first_pass
            result['final_both_given_evaluable'] += eligible and scores[-1]
            result['retained_first_both'] += first_pass and scores[-1]
            result['both_binary'] += all(z['reward'] is not None for z in (x,y))
        result['final_both'] += sum(scores)
        result['all_three'] += all(scores)
    return counts


def report():
    def load(name):
        return list(consume.authenticated(DATA/(name+'.jsonl'),PINS[name]))
    blind,probes,history = map(load,('blind','probes','history'))
    by_config = {r['config']:r for r in blind}
    require(len(blind)==len(by_config) and len(history)==len({r['trial'] for r in history}) and
            Counter(r['config'] for r in history)==Counter(dict.fromkeys(by_config,3)),
            'Incomplete study')
    summary = {}
    for name in sorted({r['panel'] for r in blind}):
        g = [r for r in blind if r['panel']==name]
        summary[name] = dict(configs=len(g),fixed=sum(r['fixed']==1 for r in g),
                             selected=sum(r['reward']==1 for r in g),
                             opportunities=sum(len(r['candidates'])>1 for r in g))
    return dict(privileged=controls(probes),
                comparisons={name:controls([r for r in probes if r['panel']==name])
                             for name in sorted({r['panel'] for r in probes})},
                blind=summary,history=model(history),paired=paired(history,probes,by_config),
                by_blind_success={str(k):model([r for r in history
                    if (by_config[r['config']]['reward']==1)==k]) for k in (True,False)})


if __name__=='__main__':
    print(json.dumps(report(),indent=2,sort_keys=True))
