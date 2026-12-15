"""Conservative retest map. Preserve original denominators and do not import historic rewards."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from .registry import INVENTORY, inventories, load_training, digest, require
from .campaign import inventory, lines
from .episode import read, sha


def partition(rows, entries):
    """Connected components prevent splitting shared parents and repeated source bytes.

    Deliberately conservative. Unknown ancestry still needs manual exclusion.
    """
    owner={}
    parent={r['task_id']:r['task_id'] for r in entries.values()}
    def rep(k):
        parent.setdefault(k,k)
        while parent[k]!=k:
            parent[k]=parent[parent[k]]
            k=parent[k]
        return k
    def join(task,kind,identity):
        if identity is None:
            return
        key=kind,identity
        a,b=rep(task),rep(owner.setdefault(key,task))
        parent[max(a,b)]=min(a,b)
    for e in entries.values():
        key=e['task_id']
        join(key,'family',e['family'])
        join(key,'parent',e['base'])
        join(e['base'],'parent',e['base'])
        join(key,'artifact',e['initial'])
        join(key,'specification',e['spec'])
    for r in rows:
        for field in ('initial','final'):
            join(r['task'],'artifact',r[field])
        join(r['task'],'specification',r['spec'])
    groups=defaultdict(list)
    for key in sorted(parent):
        groups[rep(key)].append(key)
    return dict(groups)


def mapping(path,manifest):
    entries,_=inventory(path)
    originals=lines(path/'history.jsonl')
    index=read(path/'index.json')
    by_key={e['task_id']:e for e in entries.values()}
    strata_path=INVENTORY.parents[1]/'strata.json'
    require(sha(strata_path)==index['sources'][str(strata_path)],'Changed activity study')
    strata={t:g['key'] for g in read(strata_path)['groups'].values() for t in g['trials']}
    records=[]
    groups={}
    for file,h in inventories(Path('.'),INVENTORY,manifest):
        for n,r in enumerate(load_training(file,h),1):
            i=len(records)
            old=originals[i]
            require((old['manifest'],old['line'],old['episode'],old['versions_sha256'])==
                    (h,n,r['episode_id'],digest(r.get('versions') or {})),'Unmatched historical row')
            cohort=r.get('cohort') or {}
            study=cohort.get('study',r.get('study'))
            task=old['task']
            current=by_key.get(task)
            t=old['episode'].split(':')[-1]
            arm=strata.get(t)
            if arm:
                require((arm['task_id'],arm['spec_sha256'],arm['initial_sha256'])==
                        (task,old['spec'],old['initial']),'Unmatched study arm')
            q=r.get('quality_review') or {}
            scope='no_matching_task'
            if current:
                if not old['initial'] or not old['spec']:
                    scope='unknown_input'
                elif old['initial']!=current['initial'] or old['spec']!=current['spec']:
                    scope='changed_input'
                elif current.get('alias'):
                    scope='equivalent_goal'
                else:
                    scope='same_visible_inputs'
            # Never assume an identical model draw, prompt, runner or hidden suite.
            key=dict(study=study,model=cohort.get('model',r.get('model')),protocol=old['protocol'],
                     task=task,policy=old['policy'],budget=[old[k] for k in ('actions','requests','tests')],
                     reasoning=old['reasoning'],feedback=arm['feedback'] if arm else None,
                     start=arm['start_condition'] if arm else None,
                     tools=digest(r['native_tool_schemas']) if r.get('native_tool_schemas') else None,
                     input_bytes=scope,matching_condition=current['condition'] if current else None)
            fingerprint=digest([key,old['versions_sha256'],old['prompt'],old['spec'],old['initial']])
            group=groups.setdefault(fingerprint,dict(**key,history_lines=[],raw=Counter()))
            group['history_lines'].append(i+1)
            group['raw']['null' if old['reward'] is None else str(int(old['reward']))]+=1
            cost=r.get('resources') or {}
            tokens=cost.get('reported_tokens',cost.get('tokens'))
            if isinstance(tokens,dict):
                tokens=tokens.get('totalTokens')
            require(tokens is None or type(tokens) is int and tokens>=0,'Unrecognized usage')
            records.append(dict(line=i+1,group=fingerprint,task=task,spec=old['spec'],initial=old['initial'],
                        final=(r.get('final_submission') or {}).get('sha256'),tokens=tokens,
                        seconds=cost.get('wall_seconds'),trajectory=old['trajectory'],
                        quality_hold=bool(q['active_holds']) if 'active_holds' in q else None))
    require(len(records)==len(originals),'Truncated historical inventory')
    totals=Counter(groups[r['group']]['input_bytes'] for r in records)
    return dict(scope='Historic descriptive strata only. No training selection, current qualification or strict replication. '
                'Line numbers refer to registry/history.jsonl. Group keys also bind historical versions, prompt and files.',
                registry=sha(path/'index.json'),history=sha(path/'history.jsonl'),totals=totals,
                research_only_count=len(index['research_only']),groups=groups,
                resources=[{k:r[k] for k in ('line','final','tokens','seconds','quality_hold')} for r in records],
                keep_together=partition(records,entries))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('registry','early_manifest','out'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    result=mapping(args.registry,args.early_manifest)
    print(result['totals'],len(result['groups']),len(result['keep_together']))
    with args.out.open('x') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write('\n')
