"""Select review candidates from sealed public traces without opening reserved evaluations."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from research.cross_model_v1 import exchange, campaign, pairs
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.repair import KEY, PARENT
from research.cross_model_v1.transport import require, MODELS

HOME=Path('experiments/cross-model-v1')


def summary(paths,registry,history,excluded):
    require(sha(registry/'index.json')==history['registry'],'Changed history mapping')
    groups={key:rep for rep,group in history['keep_together'].items() for key in group}
    entries,_=campaign.inventory(registry)
    catalog={x['task_id']:x for x in entries.values()}
    original={key:entry['base'] for key,entry in catalog.items()}
    rows=[]
    totals=Counter()
    files=defaultdict(list)
    ids=set()
    for path,expected in paths:
        require(sha(path)==expected,'Changed public projection')
        row=read(path)
        info=exchange.analyze(row)
        trial=info['trial']
        require(trial not in ids and info['server_models']==[MODELS[info['provider']]],'Duplicate or foreign rollout')
        ids.add(trial)
        key=info['task']
        parent=PARENT.name if key==KEY else key
        require(parent in groups and parent in original,'Unknown lineage')
        if key!=KEY:
            entry=catalog[key]
            require(all(sha256(row['initial'][file].encode()).hexdigest()==entry[prop]
                        for file,prop in [('spec.md','spec'),(entry['file'],'initial')]),'Unmatched entry')
        trace=row['trace']
        seen=[e for e in trace if e['executed'] and e['action']['tool']=='test']
        events=[dict(action=e['action_index'],candidate=e['observation']['source_sha256'],
                     status=e['observation']['status'],delivered=e['observation_delivered']) for e in seen]
        matched=[v for v in events if v['candidate']==info['source']]
        raw=info['reward']
        uses=[]
        if key in excluded or parent in excluded or original[parent] in excluded or trial in excluded:
            uses.append('quality_review_only')
        elif raw is None:
            uses.append('unsubmitted' if not info['submitted'] else 'undetermined_or_invalid')
        elif raw==1 and info['submitted']:
            uses.append('correct_delivery_candidate')
            if info['verified_repair']:
                uses.append('public_retest_chain_candidate')
        elif raw==0 and info['submitted']:
            uses.append('confirmed_failure_analysis')
        else:
            raise ValueError('Unattributed outcome')
        if info['submitted_untested']:
            uses.append('untested_submission')
        if info['regression']:
            uses.append('regression_review')
        if any(v['status']=='INVALID' for v in events):
            uses.append('input_constraints')
        if info['source']:
            files[info['source']].append(trial)
        totals.update(uses)
        rows.append(dict(trial=trial,task=key,base=original[parent],keep_together=groups[parent],
                         provider=info['provider'],requested=row['requested'],public_record=expected,
                         events=events,final=info['source'],last_match=matched[-1] if matched else None,
                         raw_reward=raw,uses=uses,seconds=info['seconds'],tokens=info['reported_tokens']))
    return dict(scope='Overlapping review tags. No reserved results, optimizer fields or claims of training impact. '
                'Keep related sources together. Missing ancestry still requires review.',
                reviewed=len(rows),distinct_submissions=len(files),totals=totals,
                duplicate_sources={k:v for k,v in files.items() if len(v)>1},rows=rows)


def pilot():
    inv=read(HOME/'inventory.json')
    paths=[(HOME/'training'/k,h) for k,h in inv['direct_projection'].items()]
    return summary(paths,HOME/'registry',read(HOME/'history-map.json'),set())


def nominations(matrix,records,excluded):
    """Adaptive research questions only after three reviewed binary pairs. No automatic resampling."""
    by_condition=defaultdict(list)
    for slot in matrix:
        if slot['trial'] in records:
            by_condition[slot['condition']].append(slot)
    results={}
    for condition,slots in by_condition.items():
        groups=defaultdict(dict)
        for s in slots:
            uid=s['trial']
            item=records[uid]
            if s['task'] in excluded or uid in excluded or not item['reviewed'] or item['reward'] is None:
                continue
            groups[s['repeat']][s['provider']]=item
        if any(set(groups[i])!=set(MODELS) for i in (1,2,3)):
            continue
        questions=[]
        for i in range(1,4):
            a,b=(groups[i][p] for p in MODELS)
            if a['reward']!=b['reward']:
                questions.append('discordant_pair')
            if a['reward']==b['reward']==0:
                questions.append('joint_failure')
            if a['verified_repair'] or b['verified_repair']:
                questions.append('retest_chain')
        if any(len({groups[i][p]['reward'] for i in range(1,4)})>1 for p in MODELS):
            questions.append('within_model_variation')
        if questions:
            results[condition]=dict(reasons=Counter(questions),paired_repeats=3)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--primary',nargs=3,metavar=('ROOT','POLICY','EXCLUSIONS'),type=Path)
    args=p.parse_args()
    if not args.primary:
        result=pilot()
    else:
        root,policy,holds=args.primary
        exclusions=read(holds)
        require(isinstance(exclusions,list) and all(type(k) is str for k in exclusions),'Expected explicit exclusions')
        excluded=set(exclusions)
        registry=HOME/'registry'
        records=pairs.collect(registry,root,policy)['results']
        entries,matrix=campaign.inventory(registry)
        excluded.update(e['task_id'] for e in entries.values() if e['base'] in excluded)
        paths=[(root/k/'projection.json',read(root/k/'completion.json')['evidence_files']['projection.json'])
               for k,r in records.items() if r['reviewed']]
        result=summary(paths,registry,read(HOME/'history-map.json'),excluded)
        result.update(questions=nominations(matrix,records,excluded),policy=sha(policy),exclusions=sha(holds),
                      unresolved=[k for k,r in records.items() if not r['reviewed']])
    with args.output.open('x') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
