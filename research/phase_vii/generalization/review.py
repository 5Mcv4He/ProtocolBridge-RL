"""Reconstruct training and scoring inputs, score each stage and account for dependence."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
import json
import math
import os
import sys
from research.phase_vi.assets import require
from research.phase_vi.pipeline import read
from ..archive import digest,load
from . import paired,judge,systems,curriculum,adaptive,reporting,execution,probes,holdout
from .holdout import REPORT


def signature(data):
    return sha256((json.dumps(data,sort_keys=True,ensure_ascii=False)+'\n').encode()).hexdigest()


def stable(data):
    if isinstance(data,list):
        return [stable(row) for row in data]
    if isinstance(data,dict):
        return {k:stable(v) for k,v in data.items() if k!='seconds'}
    return data


def check_scores(qs,logits):
    require(len(logits)==len(qs),'Node mismatch')
    require(all(len(row)==2 and all(math.isfinite(x) for x in row) for row in logits),'Invalid probabilities')
    return [r['truth']==int(a<b) for r,(a,b) in zip(qs,logits,strict=True)]


def model(r,inputs,program):
    x=r['result']
    cfg=x.get('config',x.get('plan'))
    paths={name:signature(data) for name,data in inputs.items()}
    if 'scores' in x:
        require(cfg['sha']==paths[cfg['dataset']] and set(cfg['eval'])==set(x['scores']),'Wrong panel')
        if 'trainer' in cfg:
            require(cfg['trainer']==digest(Path(__file__).parents[1]/'learn.py'),'Trainer drift')
    else:
        require(cfg['files']==paths and x['steps']==len(inputs[cfg['train']].get(cfg['arm'],[])),
                'Training exposure changed')
        require(sum(v['tokens'] for v in x['rows'])==x['generated'],'Token mismatch')
    require(digest(Path(__file__).with_name(program+'.py'))==cfg['code'],'Runner mismatch')
    return x


def arms(prefix,conditions):
    return {prefix+'-base'}|{f'{prefix}-{s}-{a}' for s in (712,942) for a in conditions}


def paired_difference(rows,left,right):
    by=defaultdict(list)
    require(len(rows)==len(left)==len(right),'Unmatched contrast')
    for row,x,y in zip(rows,left,right,strict=True):
        by[row['group']].append(int(y)-int(x))
    means={k:sum(v)/len(v) for k,v in by.items()}
    loo=[sum(v for j,v in means.items() if j!=k)/(len(by)-1) for k in means]
    return dict(won=sum(not x and y for x,y in zip(left,right)),
                lost=sum(x and not y for x,y in zip(left,right)),
                families=means,macro=sum(means.values())/len(by),omit_one=[min(loo),max(loo)])


def patch_results(runs,dual,validate,controls):
    input_name,test_name=('joint.json','two.json') if dual else ('train.json','systems.json')
    panel=paired.pairs(validate) if dual else systems.panel(validate)
    if validate:
        require(controls==panel['controls'],'Changed control')
    panel['controls']=controls
    train=paired.joint() if dual else curriculum.training()
    inputs={input_name:train,test_name:panel}
    tests=panel['test']
    contrast={}
    summaries={}
    outcomes={}
    modes=['system','guided','slice','located'] if dual else ['system','note']
    prefix='twin' if dual else 'rtl'
    compare=['constant','joint'] if dual else ['last','varied','mixed']
    require(len(runs)==len(arms(prefix,compare)) and {r['run'] for r in runs}==arms(prefix,compare),
            'Unexpected run list')
    for r in runs:
        name=r['run']
        result=model(r,inputs,'sft')
        cfg=result['plan']
        expect=prefix+'-'+('base' if cfg['arm']=='base' else f"{cfg['seed']}-{cfg['arm']}")
        require(name==expect and cfg['size']=='15' and cfg['lr']==5e-5 and
                cfg['max_tokens']==(96 if dual else 48),'Different conditions')
        require([x['id'] for x in result['rows']]==[x['id'] for x in tests],'Wrong prompts')
        grade=r['grade']
        if validate:
            replay=paired.grade(tests,result['rows']) if dual else judge.assess(panel,result)
            require(stable(replay)==stable(grade),'Regrade disagreement')
        yy=grade['rows' if dual else 'single']
        require([x['id'] for x in yy]==[x['id'] for x in tests],'Wrong grades')
        summaries[name]={}
        for mode in modes:
            ids=[i for i,t in enumerate(tests) if t.get('mode',t.get('rule'))==mode]
            rows=[yy[i] for i in ids]
            y=[v['passed'] if dual else v['reward']==1 for v in rows]
            outcomes[name,mode]=y
            details=defaultdict(list)
            for i,passed in zip(ids,y):
                details[tests[i]['object']].append(passed)
            require(len(details)==12 and all(len(xs)==4 for xs in details.values()),'Uneven panel')
            report=dict(n=len(y),success=sum(y),by_object={k:sum(v) for k,v in details.items()},
                 all_starts=sum(all(v) for v in details.values()),categories=dict(Counter(t['category'] for t in rows)))
            if dual:
                report.update(partial=sum(sum(t.get('local',[])) for t in rows),
                    unchanged=sum(sum(t.get('unchanged',[])) for t in rows),
                    masked=sum(t['passed'] and not all(t['local']) for t in rows))
            else:
                report.update(exact=sum(t['exact'] for t in rows),unchanged=sum(t['unchanged'] for t in rows),
                    by_locus={k:sum(x['reward']==1 and x['locus']==k for x in rows) for k in ('front','back')},
                    merged=sum(x['reward']==1 and x['info']==mode for x in grade['merged']))
            summaries[name][mode]=report
    for seed in [712,942]:
        for mode in modes:
            cohort=[t for t in tests if t.get('mode',t.get('rule'))==mode]
            base=outcomes[f'{prefix}-{seed}-{compare[0]}',mode]
            for arm in compare[1:]:
                key=f'{prefix}-{seed}-{arm}'
                contrast[key+'/'+mode]=paired_difference(cohort,base,outcomes[key,mode])
    return dict(by_run=summaries,contrasts=contrast)


def tree_results(runs,archive,validate):
    trees,checks=archive['trees'],archive['checks']
    if validate:
        fresh=json.loads(json.dumps(probes.build()))
        require(stable(fresh)==stable(trees),'Changed public probes')
        require(stable(execution.validate(trees))==stable(checks),'Changed design verdicts')
    expected=arms('tree',['fixed','balanced'])
    require({x['run'] for x in runs}==expected and len(runs)==len(expected),'Tree jobs')
    data=adaptive.corpus(trees)
    results={}
    for r in runs:
        x=model(r,{'active.json':data},'decision')
        test=data['test']
        for mode,qs in test.items():
            check_scores(qs,x['scores'][mode])
        scores=adaptive.outcomes(test,x['scores'])
        out={}
        for mode,blocks in scores.items():
            receipts=list(execution.replay(trees,checks,test,x['scores'],mode))
            require(all(x['passed']==x['exact'] for x in receipts),'Masked repair')
            details={}
            for record in trees:
                name=record['object']
                sub=[v for k,v in blocks.items() if k.split('/')[0]==name]
                totals=Counter()
                for b in sub:
                    totals.update(b)
                chosen=[e for e in receipts if e['key'].split('/')[0]==name]
                details[name]=dict(totals,delivered=sum(e['passed'] for e in chosen),
                    resolved=sum(e['selected'] is not None for e in chosen),trees=len(sub))
            total=Counter()
            for v in details.values():
                total.update(v)
            out[mode]=dict(total=dict(total),objects=details)
        results[r['run']]=out
    return results


def field_results(runs,source):
    data=reporting.reports(source['panel'])
    results={}
    require(len(runs)==6 and {r['run'] for r in runs}==
        {f'field-{s}-{a}' for s in (712,942) for a in ('old','plain','separate')},'Field jobs')
    for r in runs:
        old=r['run'].endswith('old')
        x=model(r,{'reports.json':data},'reread' if old else 'decision')
        hits={}
        if old:
            cfg=x['config']
            prev,=[d for d in source['runs'] if d['plan']['parent']==cfg['parent']]
            require(cfg['adapter']==prev['plan']['adapter'],'Wrong adapter')
        for mode,logits in x['scores'].items():
            flags=check_scores(data['test'][mode],logits)
            hits[mode]=sum(flags)
            if old and mode in ('direct','0','15'):
                target={'direct':'direct','0':'reverse','15':'field'}[mode]
                require(flags==check_scores(data['test'][mode],prev['logp'][target]),'Frozen score changed')
        results[r['run']]=hits
    return results


def priority_results(runs,controls,validate,name="prio"):
    from . import priority
    inputs={'precedence.json':priority.curriculum(),'arbitration2.json':priority.tasks()}
    if validate:
        require(stable(controls)==stable(priority.qualification()),'Policy control changed')
    from .follow import check_schedule
    check_schedule(name,runs)
    out={}
    for r in runs:
        result=model(r,inputs,'sft')
        if validate:
            require(priority.grade(result['rows'])==r['grade'],'Policy score drift')
        grouped=defaultdict(dict)
        for t,y in zip(inputs['arbitration2.json']['test'],r['grade']['rows'],strict=True):
            require(t['id']==y['id'],'Unmatched rule')
            grouped[t['mode']][t['object'],t['priority'],t['order']]=y
        out[r['run']]={}
        for mode,d in grouped.items():
            keep=Counter(t['category'] for t in d.values())
            hits={c.name:sum(v['passed'] for k,v in d.items() if k[0]==c.name) for c in priority.CIRCUITS}
            out[r['run']][mode]=dict(n=len(d),by_object=hits,success=sum(hits.values()),
                first=sum(v['passed'] for (_,i,j),v in d.items() if i==j),
                second=sum(v['passed'] for (_,i,j),v in d.items() if i!=j),
                opposite=keep['opposite'],robust=sum(x==4 for x in hits.values()),categories=dict(keep))
    return out


def changes(runs,record,dual,validate,external=False):
    if validate:
        from .changes import recheck
        require(stable(recheck(runs,dual,external))==stable(record),'Behavior deltas changed')
    rows=record['records']
    expected={(r['run'],v['id']) for r in runs for v in r['grade']['rows' if dual else 'single']
              if v['category'] in ('pass','transition_mismatch','grid_disagreement','disagreement')}
    require({(v['run'],v['id']) for v in rows}==expected and len(rows)==len(expected),'Lost transition')
    stats=defaultdict(Counter)
    for x in rows:
        require(x['before']-x['removed']+x['added']==x['after'],'Inconsistent changes')
        mode=x['id'].split('/' if dual else '-')[-1]
        for k in ('all',mode,x['run']+'/'+mode):
            stats[k].update(n=1,first=x['first_fixed'],new_errors=x['added']>0,complete=x['after']==0,
                 regressions=x['first_fixed'] and x['added']>0,unchanged=x['previous']==x['current'])
    return {k:dict(v) for k,v in stats.items()}


def cost(runs):
    docs=[r['result'] for r in runs]
    return dict(jobs=len(runs),updates=sum(r.get('updates',0) for r in runs),
        fit_examples=sum(x.get('trained',x.get('steps',0)) for x in docs),
        fit_context=sum(x.get('context',x.get('fit_prompt',0)) for x in docs),
        answer_tokens=sum(x.get('labels',x.get('trained',0)) for x in docs),
        evaluation_context=sum(x.get('prompt',x.get('evaluation_tokens',x.get('tokens',0))) for x in docs),
        generated=sum(x.get('generated',0) for x in docs),seconds=round(sum(x['seconds'] for x in docs),3),
        evaluations=sum(len(x['rows']) if 'rows' in x else 2*len(x['decisions']) if 'decisions' in x else sum(map(len,x.get('scores',x.get('logp',{})).values()))
                        for x in docs))


def report(studies,validate=False):
    import gzip
    from . import analysis,follow
    lock=read(REPORT/'integrity.json')
    def get(name):
        path=REPORT/name
        require(path.parent==REPORT and digest(path)==lock[name],'Digest mismatch '+name)
        if path.suffix=='.gz':
            return [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
        return read(path)
    def control(study,role='control'):
        item,=get(study+'-'+role+'.ndjson.gz')
        return item
    data=get('sources.json')
    results={}
    for name in studies:
        if name=='sources':
            results[name]=dict(models=holdout.audit(data,validate),
                 cost=cost([dict(result=x) for x in data['runs']]))
            continue
        runs=get(name+'.ndjson.gz')
        if name=='tree':
            score=tree_results(runs,control(name),validate)
        elif name=='field':
            score=field_results(runs,data)
        elif name=='other':
            score=analysis.external(runs,control('other'),get('twin.ndjson.gz'),validate)
            delta=control(name,'changes')
            score['behavior']=changes(runs,delta,True,validate,True)
            if name+'-vcs.ndjson.gz' in lock:
                score['vcs']=analysis.vcs(runs,delta,get(name+'-vcs.ndjson.gz'),True,validate,True)
        elif name=='mask':
            score=analysis.windows(runs,control('mask'),get('rtl.ndjson.gz'),validate)
        elif name=='filter':
            score=analysis.filtered(runs,get('tree.ndjson.gz'),control('tree'))
        elif name in ('whole','big','mini'):
            follow.check_schedule(name,runs)
            score=analysis.modules(runs,control('whole'),validate)
        elif name in ('prio','smallp','largep'):
            score=priority_results(runs,control('prio'),validate,name)
        elif name=='lang':
            score=follow.language_results(runs,get('whole.ndjson.gz'),control(name),validate)
        elif name=='back':
            score=analysis.modules(runs,control('whole'),validate,get('lang.ndjson.gz'))
        elif name=='novel':
            score=follow.novel_results(runs,control('novel'),get,validate)
        elif name=='context':
            from . import distance
            score=distance.analysis(runs,control('mask')['mine']['parents'],get('mask.ndjson.gz'),validate)
        elif name in ('layout','placement'):
            from . import layout
            score=layout.analysis(name,runs,get,validate)
        elif name in ('different','revised'):
            from . import two_fields
            score=two_fields.analysis(name,runs,get,validate)
        elif name in ('reorder','vary','permute','endpoint'):
            from . import reorder
            score=reorder.analysis(runs,get,validate,name)
        elif name in ('05scale','3scale'):
            from . import scale
            score=scale.analysis(name,runs,get,validate)
        elif name in ('compound','coupled'):
            from . import compound
            score=compound.analysis(runs,get,validate,name)
        elif name=='inline':
            from . import inline
            score=inline.analysis(runs,get,validate)
        elif name=='native':
            from . import native
            score=native.analysis(runs,get,validate)
        elif name=='emphasis':
            from . import emphasis
            score=emphasis.analysis(runs,get,validate)
        elif name=='duality':
            from . import duality
            score=duality.analysis(runs,get,validate)
        elif name in ('applied','appliedfull'):
            from . import applied
            full=name=='appliedfull'
            score=applied.analysis(runs,control('applied'),get(('returnrtl' if full else 'interval')+'.ndjson.gz'),full,validate)
        elif name=='aliases':
            from . import aliases
            score=aliases.analysis(runs,control(name),validate)
        elif name=='holdpins':
            from . import holdpins,wiring
            score=holdpins.analysis(runs,control(name),get('wiring.ndjson.gz'),wiring.dataset()[0],validate)
        elif name=='transferpin':
            from . import wiring
            score=wiring.analysis(runs,control('wiring'),validate,get('rebuild.ndjson.gz'))
        elif name=='wiring':
            from . import wiring
            score=wiring.analysis(runs,control(name),validate)
        elif name=='returnrtl':
            from . import returnrtl
            score=returnrtl.analysis(runs,control(name),validate)
        elif name=='bounds':
            from . import bounds
            score=bounds.analysis(runs,control(name),get('interval.ndjson.gz'),validate)
        elif name=='driver':
            from . import driver
            score=driver.analysis(runs,control(name),validate)
        elif name=='locate':
            from . import localize
            score=localize.analysis(runs,get('order-diagnostics.ndjson.gz'),control(name),validate)
            score['paired_diagnostics']=localize.diagnostic_slice(get('order-diagnostics.ndjson.gz'),runs)
        elif name=='holes':
            from . import completion
            score=completion.analysis(runs,control('rebuild'),control(name),validate)
        elif name=='rebuild':
            from . import rebuild
            score=rebuild.analysis(runs,control(name),validate)
        elif name=='bind':
            from . import binding
            score=binding.analysis(runs,control('block'),get('block.ndjson.gz'),validate)
        elif name=='interval':
            from . import interval
            score=interval.analysis(runs,control(name),validate)
        elif name=='encode':
            from . import encoding
            panels={k:get(k+'-panel.ndjson.gz') for k in ['twin','other']}
            origins={k:get(k+'.ndjson.gz') for k in panels}
            score=encoding.audit(runs,get('field.ndjson.gz'),panels,origins)
        elif name=='select':
            from . import selection
            panels={k:get(k+'-panel.ndjson.gz') for k in ['twin','other']}
            origins={k:get(k+'.ndjson.gz') for k in panels}
            score=selection.evaluate(runs,panels,control(name),get('field.ndjson.gz'),origins,validate)
        elif name=='repeat':
            score=follow.repeat(runs)
        elif name=='choose':
            score=follow.decide(runs,get,validate)
        elif name=='assembly':
            score=follow.tasks(name,runs,control(name),validate)
        elif name=='block':
            from . import policy_v2
            v2,=get('block-v2.ndjson.gz')
            original=follow.tasks(name,runs,control(name),validate)
            revised,deltas=policy_v2.audit(runs,v2,control(name),validate)
            score=dict(version='policy-v2',changes=deltas,legacy=original,checks=v2['gate'],
                       current=follow.tasks(name,revised,control(name),False))
        elif name in ('rtl','twin'):
            score=patch_results(runs,name=='twin',validate,control(name))
            if name+'-vcs.ndjson.gz' in lock:
                score['vcs']=analysis.vcs(runs,control(name,'changes'),get(name+'-vcs.ndjson.gz'),name=='twin',validate)
            score['behavior']=changes(runs,control(name,'changes'),name=='twin',validate)
        else:
            raise ValueError(name)
        results[name]=dict(models=score,cost=cost(runs))
        if name in ('rebuild','wiring','transferpin'):
            from . import polarity
            results[name]['edits']=polarity.changes(runs,control(name) if name=='rebuild' else None)
            if name=='rebuild':
                results[name]['lin']=polarity.lin(runs,control(name))
        if name=="driver" and "owner-reviewed.ndjson.gz" in lock:
            from . import owner_tool
            results[name]["public_tool"]=owner_tool.audit(get,validate)
        if name in ('native','inline','compound','coupled'):
            from . import paired_sites
            results[name]['paired']=paired_sites.effects(name,runs)
        if name=="revised" and "history-audit.ndjson.gz" in lock:
            from . import history_events
            results[name]["history"]=history_events.audit(get,validate,"history-vcs.ndjson.gz" in lock)
        if name=="coupled" and "double-audit.ndjson.gz" in lock:
            from . import double_review
            results[name]["stress"]=double_review.audit(get,validate)
        if name in ('native','inline') and name+"-system.ndjson.gz" in lock:
            from . import file_review
            results[name]["system"]=file_review.audit(runs,get(name+"-system.ndjson.gz"),validate)
        if name in ('reorder','vary','permute','endpoint') and name+'-rules.ndjson.gz' in lock:
            from . import action_binding
            results[name]['binding']=action_binding.audit(runs,get(name+'-rules.ndjson.gz'),validate)
        if name=="native":
            from . import masked_range
            results[name]["proofs"]=masked_range.audit(get,validate)
        if name=="appliedfull" and "endpoint-audit.ndjson.gz" in lock:
            from . import endpoint_audit
            results[name]["stress"]=endpoint_audit.audit(get,validate)
        if name in {"bounds","driver","returnrtl","wiring","holdpins","aliases"}:
            from . import contrasts
            results[name]["paired_effect"]=contrasts.report(name,runs)
        if name=="bounds" and "window-vcs.ndjson.gz" in lock and "window-net.ndjson.gz" in lock:
            from . import window_replay
            results[name]["window_replay"]=window_replay.audit(get,validate)
        if name=="returnrtl" and "splice.ndjson.gz" in lock:
            from . import splice
            results[name]["splice"]=splice.audit(runs,get,validate)
        if name=="holdpins":
            from . import splice
            results[name]["shortcut"]=splice.shortcut()
        if name=="returnrtl" and "returnrtl-ranges.ndjson.gz" in lock:
            results[name]["ranges"]=returnrtl.boundary_summary(runs,get,validate)
        if name in {"wiring","transferpin","holdpins","aliases"}:
            from . import response_map
            results[name]["responses"]=response_map.report(name,runs)
        if name in ("wiring","holdpins") and name+"-vcs.ndjson.gz" in lock:
            from . import pin_replay
            results[name]["pin_replay"]=pin_replay.audit(name,get,validate)
        if name in ('rebuild','driver','returnrtl') and name+'-retention.ndjson.gz' in lock:
            from . import sustain
            results[name]['retention']=sustain.audit(name,get,validate)
        if name=='holes' and 'loop-scan.ndjson.gz' in lock:
            from . import loop_scan
            results[name]['stability']=loop_scan.audit(get,validate)
            if 'loop-vcs.ndjson.gz' in lock:
                results[name]['cut_industrial']=loop_scan.compare(get('loop-vcs.ndjson.gz'),validate)
        if name=='interval' and 'literals.ndjson.gz' in lock:
            from . import literals,parity_relation
            current=literals.audit(runs,get('literals.ndjson.gz'),control('literals'),validate)
            current['industrial']=literals.compare(current['changed'],get('literal-vcs.ndjson.gz'),validate)
            query=get('parity-relation.ndjson.gz')
            require([r['proven'] for r in query]==[True,True,True,False],'Missing negative')
            if validate and os.environ.get('YS'):
                for prev,new in zip(query,parity_relation.proof(),strict=True):
                    require(all(prev[k]==v for k,v in new.items() if k!='seconds'),'Proof drift')
            current['relation']=[r['proven'] for r in query]
            results[name]['literal_review']=current
        if name in ('assembly','holes') and name+'-sites.ndjson.gz' in lock:
            from . import surgery
            results[name]['transplant']=surgery.audit(runs,'frame' if name=='assembly' else 'all',
                                                       get(name+'-sites.ndjson.gz'),validate)
        if name+'-fences.ndjson.gz' in lock:
            results[name]['unwrap']=analysis.fences(runs,get(name+'-fences.ndjson.gz'),validate)
    if 'choose' in results and 'search.ndjson.gz' in lock:
        from . import search
        results['choose']['grammar']=search.audit(get('search.ndjson.gz'),get,validate)
    if 'choose' in results and 'return.ndjson.gz' in lock:
        from . import wait_audit,coverage_bits
        case,=get('return.ndjson.gz')
        basis,=get('parity.ndjson.gz')
        if validate:
            outputs={v['run']:v['result']['rows'] for v in get('twin.ndjson.gz')}
            require(wait_audit.study(get('search.ndjson.gz'),outputs)==case,'SWD audit drift')
            require(coverage_bits.study(case['history'])==basis,'Bit campaign drift')
        results['choose']['return_audit']=wait_audit.report(case)
        results['choose']['parity']=basis['interventions']
        if 'parity-vcs.ndjson.gz' in lock:
            results['choose']['parity_vcs']=coverage_bits.compare(case['history'],get('parity-vcs.ndjson.gz'),validate)
    if 'assembly' in results and 'scc.ndjson.gz' in lock:
        from . import feedback,qualification
        results['assembly']['feedback']=feedback.results(get,validate)
        results['assembly']['qualification']=qualification.audit(get,validate)
        if 'additional-vcs.ndjson.gz' in lock:
            from . import portability
            results['assembly']['extra']=portability.audit(get,validate)
        if 'owner-vcs.ndjson.gz' in lock:
            from . import ownership
            results['assembly']['driver_controls']=ownership.review(get,validate)
    if 'prio' in results and 'live.ndjson.gz' in lock:
        cuts,=get('cuts.ndjson.gz')
        live,=get('live.ndjson.gz')
        results['prio']['sat']=analysis.proof(get('prio.ndjson.gz'),cuts,live,validate)
    return results


if __name__=='__main__':
    from argparse import ArgumentParser
    parser=ArgumentParser()
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--json',action='store_true')
    parser.add_argument('names',nargs='*')
    args=parser.parse_args()
    frozen=read(REPORT/'summary.json')
    from contextlib import redirect_stdout
    with redirect_stdout(sys.stderr):
        observed=report(args.names or list(frozen),args.simulate)
    for name,value in observed.items():
        require(value==frozen[name],'Summary drift '+name)
    print(json.dumps(observed if args.json else {k:v['cost'] for k,v in observed.items()},indent=2))
