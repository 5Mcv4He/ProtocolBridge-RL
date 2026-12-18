"""Continue the original paired order past independently reconciled public timeouts.

Use an external receipt, never rewrite an interrupted directory or substitute a
completion seal. This entry shares the exact provider meter and episode engine.
"""
import argparse
from pathlib import Path
import time

from research import cross_model_interrupt as interrupt, cross_model_dispatch as dispatch, cross_model_rate as rate
from research.cross_model_v1 import campaign as c
from research import cross_model_compile_review as compile_review, cross_model_service_hold as hold, cross_model_rejoin as rejoin
from research.cross_model_v1.episode import read, sha, save
from research.cross_model_v1.transport import require, MODELS, digest


def code():
    return {Path(p).name:sha(p) for p in (__file__,interrupt.__file__,dispatch.__file__,rate.__file__,compile_review.__file__,hold.__file__,rejoin.__file__)}


def next_slot(root, matrix, policy_hash, reconciled, active=None):
    require(active in (None,'deepseek','rejoin'),'Unknown active service')
    pending=None
    inactive_pending=False
    pending_by_provider=set()
    found=set()
    known={s['trial'] for s in matrix}
    require(all(p.name in known for p in root.iterdir() if p.is_dir()),'Foreign trial')
    for slot in matrix:
        key=slot['trial']
        folder=root/key
        state=c.inspect_trial(folder,slot,policy_hash)
        if active=='rejoin':
            # Permit a gap across services only. Neither service may skip a slot
            # in its own frozen sequence, nor may an interruption be retried.
            if state=='pending':
                pending_by_provider.add(slot['provider'])
            else:
                require(slot['provider'] not in pending_by_provider,'Gap within service')
        inactive = active=='deepseek' and slot['provider']!=active
        if state=='pending':
            if inactive:
                inactive_pending=True
            else:
                pending=pending or slot
            continue
        require(active=='rejoin' or (not inactive_pending if inactive else pending is None),'Gap in paired queue')
        if state=='review_required':
            require(key in reconciled and reconciled[key]==digest(c.evidence_files(folder)),
                    'Unreviewed interruption or changed raw files')
            found.add(key)
    require(found==set(reconciled),'Extraneous interruption')
    return pending


def cost_anchor(extra):
    if extra is None:
        return {}
    anchors={'additional_receipts':digest(c.evidence_files(extra))}
    supplemental_files={}
    for name in ('validation','continuation','recovery','checker-retest'):
        trial_root=extra.parent/name
        if trial_root.exists():
            supplemental_files[name]=digest(c.evidence_files(trial_root))
    if supplemental_files:
        anchors['supplemental_files']=supplemental_files
    probe=extra.parent/'availability-01.json'
    if probe.exists():
        anchors['availability']=sha(probe)
    if (extra.parent/'availability-02.json').exists():
        proof=extra.parent/'checker-amendment.json'
        amendment=read(proof)
        require(amendment==hold.amendment(extra.parent),'Unverified provider hold')
        anchors['service_hold']=sha(proof)
        anchors['active_provider']=amendment['provider']
        link=extra.parent/'checker-rejoin.json'
        if link.exists():
            require(read(link)==rejoin.rejoin(extra.parent),'Different service resumption')
            anchors.update(active_provider='rejoin',rejoin=sha(link))
    return anchors


def supplemental_usage(extra, freeze, h):
    """Rejoin is a queue state. Both providers' earlier branches still count."""
    active=freeze.get('active_provider')
    require(active in (None,'deepseek','rejoin'),'Unknown service accounting mode')
    additional={k:c.meter(extra,k) if extra else c.Counter() for k in MODELS}
    if extra:
        require(read(extra/'scope.json')['policy']==h and cost_anchor(extra)['additional_receipts']
                ==freeze['additional_receipts'],'Changed secondary charges')
        for name in freeze.get('supplemental_files',{}):
            require(name in ('validation','continuation','recovery','checker-retest'),'Unknown branch')
            branch=extra.parent/name
            plan=read(branch/'plan.json')
            require(plan['policy']==h,'Different branch policy')
            if name=='checker-retest' and active:
                for slot in read(extra.parent/'checker-amendment.json')['schedule']:
                    require(hold.status(branch,slot,sha(branch/'plan.json'))=='sealed','Unsealed checker trial')
            if name=='checker-retest' and active=='rejoin':
                for slot in read(extra.parent/'checker-rejoin.json')['schedule']:
                    require(hold.status(branch,slot,sha(branch/'plan.json'))=='sealed','Unsealed resumed checker')
                additional['qwen'].update(rejoin.checker_meter(extra.parent))
                additional['qwen'].update(rejoin.service(extra.parent,True))
                additional['deepseek'].update(c.meter(branch,'deepseek'))
                continue
            for key in MODELS:
                # An interrupted service is closed to all requests. Its unknown
                # charges must be reconciled before enabling it on a future plan.
                if active!='deepseek' or key==active:
                    additional[key].update(c.meter(branch,key))
    if 'availability' in freeze:
        additional['qwen'].update(rate.probe_cost(extra.parent/'availability-01.json'))
    if extra:
        # Cross-check *all* start directories independently of branch dispatch.
        for key in MODELS:
            if active=='deepseek' and key!=active:
                continue
            recorded=sum(p.is_dir() for name in ('read-phase','validation','continuation','recovery','checker-retest')
                         for p in (extra.parent/name).glob(key+'-*'))
            require(recorded==additional[key]['starts'],'Incomplete supplemental start accounting')
    return additional


def suffix_caps(addendum, policy_hash, matrix, additional):
    """Authorize only the frozen remainder. Original prices and request guards stay in force."""
    ids=[s['trial'] for s in matrix]
    start=addendum['completed']
    require(type(start) is int and 0<start<len(ids) and len(set(ids))==len(ids)
            and set(addendum)=={'schema','policy','completed','remaining','max_starts','prefix'}
            and addendum['schema']=='paired-remainder-v1' and addendum['policy']==policy_hash
            and addendum['remaining']==ids[start:] and addendum['prefix']==digest(ids[:start]),
            'Different approved remainder')
    caps=addendum['max_starts']
    require(set(caps)==set(MODELS) and all(type(caps[k]) is int and
            caps[k]==additional[k]['starts']+sum(s['provider']==k for s in matrix)
            for k in MODELS),'Start approval exceeds or misses matrix')
    return caps


def run(registry,bundle,root,policy,monitor,interruptions,amendment,extra=None,
        start_addendum=None,start_sha256=None):
    cfg=read(policy)
    sibling=root.parent/'read-phase'
    if any((root.parent/name).exists() for name in ('read-phase','validation','continuation','recovery','checker-retest')):
        require(extra is not None and extra.resolve()==sibling.resolve(),'Missing supplemental accounting')
    h=sha(policy)
    pin=sha(amendment)
    freeze=read(amendment)
    active=freeze.get('active_provider')
    configs=read(bundle)
    entries,matrix=c.inventory(registry)
    require(freeze==dict(policy=h,code=code(),**cost_anchor(extra),receipts={p.name:sha(p) for p in interruptions.glob('*.json')})
            and freeze['receipts'] and cfg['mode']=='paired' and read(root/'policy.json')==cfg
            and set(cfg['providers'])==set(MODELS) and Path(cfg['root']).resolve()==root.resolve()
            and cfg['index']==sha(registry/'index.json') and cfg['bindings']==sha(bundle)
            and set(cfg['enabled'])=={s['task'] for s in matrix}
            and c.unchanged(cfg) and cfg['source_files']==c.code(),'Unmatched resumption scope')
    capacity=c.resource_check(monitor,cfg)
    for provider in MODELS:
        proof=cfg['compatibility'][provider]
        require(c.compatibility(provider,proof['folder'],entries,configs)==proof['seal'],'Changed pilot')
    accepted={v['task_id']:v for v in c.pool.catalog(compact=True)}
    checked=c.adapters.qualify(configs)
    with c.exclusive(root):
        additional=supplemental_usage(extra,freeze,h)
        caps={k:v['max_starts'] for k,v in cfg['providers'].items()}
        require((start_addendum is None)==(start_sha256 is None),'Missing approval or digest')
        def approval_intact():
            return start_addendum is None or sha(start_addendum)==start_sha256
        if start_addendum is not None:
            require(active=='rejoin' and approval_intact(),'Unmatched start approval')
            approval=read(start_addendum)
            caps=suffix_caps(approval,h,matrix,additional)
        refused={}
        reconciled={}
        for s in matrix:
            k=s['trial']
            receipt=interruptions/(k+'.json')
            if receipt.name not in freeze['receipts']:
                continue
            log=None
            if rate.notice(read(receipt)) is not None:
                log=interruptions.parent/'rate-logs'/(k+'.log')
            outcome=interrupt.audit(root/k,s,entries[s['condition']],policy,bundle,checked,log)
            if log:
                refused[k]=rate.notice(outcome)
            require(read(receipt)==outcome and sha(receipt)==freeze['receipts'][receipt.name],
                    'Unaudited interruption')
            reconciled[k]=outcome['receipt']
        require(len(reconciled)==len(freeze['receipts']),'Unknown interruption')
        while (slot:=next_slot(root,matrix,h,reconciled,active)) is not None:
            require(approval_intact() and (start_addendum is None or slot['trial'] in approval['remaining']),
                    'Slot outside approved remainder')
            # Only pause between complete trials, before opening any new position.
            if (root.parent/'pause-before-next').exists():
                print('Paused before',slot['trial'],flush=True)
                return
            for key,limits in cfg['providers'].items():
                if active=='deepseek' and key!=active:
                    continue
                peer=slot['trial'].replace(slot['provider']+'-',key+'-',1)
                if not (root/peer).exists():
                    c.endpoint(key)
                    combined=rate.meter(root,key,refused)+additional[key]
                    require(combined['starts']<caps[key],'Joint start cap')
                    c.reserve(limits,combined,dict(max_tokens=c.LIMITS['output_per_response']))
            provider=slot['provider']
            require(active!='deepseek' or provider==active,'Paused provider')
            budget=cfg['providers'][provider]
            row=entries[slot['condition']]
            if row['kind']=='generated':
                checked=c.adapters.qualify(configs)
            if row['kind']=='activity':
                require(accepted[row['task_id']].items()<=row.items(),'Stale activity')
            task,files,grader,check=c.adapters.select(row,configs,checked)
            check=compile_review.adapter(row,check)
            config=configs['activities'][row['task_id']] if row['kind']=='activity' else cfg
            require(sha(files[task['deliverable']])==row['initial'] and sha(files['spec.md'])==row['spec']
                    and task['task_id']==row['task_id'] and task.get('public_tests',4)==row['public_tests'],
                    'Unbound visible inputs')
            def pinned():
                require(approval_intact() and sha(policy)==h and sha(bundle)==cfg['bindings'] and sha(amendment)==pin
                        and read(root/'policy.json')==cfg and freeze['code']==code()
                        and c.unchanged(cfg) and c.code()==cfg['source_files'] and c.unchanged(config),
                        'Continuation drift')
            pinned()
            capacity(dict(row,kind='generated') if row.get('domain')=='x2p' else row)
            d=root/slot['trial']
            d.mkdir()
            save(d/'slot.json',dict(slot=slot,policy=h))
            save(d/'plan.json',dict(inputs=row,profile=sha(bundle),budget=budget))
            def guard(body):
                require(approval_intact() and sha(policy)==h and sha(bundle)==cfg['bindings'] and sha(amendment)==pin,
                        'Policy or bundle changed')
                require(cost_anchor(extra).items()<=freeze.items(),'Changed supplemental receipts')
                c.reserve(budget,rate.meter(root,provider,refused)+additional[provider],body)
            try:
                c.episode.run(d,task,files,grader,provider,c.live(d,provider,guard))
                result=c.episode.review(d,task,files,grader,provider,check)
                pinned()
                require(result['server_models']==[MODELS[provider]] and
                        (result['reward'] in (0,1) or result['category'] in ('agent_incomplete','invalid_submission')),
                        'Review provider identity or rating')
                save(d/'result.json',result)
                projection=c.exchange.project(d,slot['trial'],task,provider,result,starter=files[task['deliverable']])
                save(d/'projection.json',projection)
                if result['submitted']:
                    held=read(d/'reserved.json')
                    require(held['source_sha256']==result['source'],'Wrong reserved submission')
                    save(d/'evaluation.json',dict(trial=slot['trial'],receipt=sha(d/'reserved.json'),
                        source=result['source'],category=held['category'],reward=held['reward']))
                save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=c.evidence_files(d)))
            except Exception as exc:
                save(d/'review-required.json',dict(error=type(exc).__name__,time=time.time()))
                raise
            print(slot['trial'],result['category'],result['reported_tokens'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('registry','bundle','root','policy','monitor','interruptions','amendment'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--extra',type=Path)
    parser.add_argument('--start-addendum',type=Path)
    parser.add_argument('--start-sha256')
    run(**vars(parser.parse_args()))
