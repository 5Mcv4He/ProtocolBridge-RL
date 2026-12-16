"""Seal a submitted but unrateable AHB trace only after independent role-specific replay."""
from pathlib import Path

from research import cross_model_resume as resume, cross_model_checkpoint as ck
from research.cross_model_v1 import campaign as c
from research.cross_model_v1.episode import read,sha,save
from research.cross_model_v1.transport import require,MODELS,digest


def check_terminal(r,source):
    require(r['submitted'] is True and r['stop']=='submitted' and r['source']==source
            and r['category'] in ('infrastructure_timeout','test_timeout') and r['reward'] is None,
            'Expected a submitted timeout without a verdict')


def seal(home,trial,amendment):
    policy=home/'paired-policy.json'
    bundle=home/'bundle.json'
    root=home/'primary'
    cfg=read(policy)
    registry=ck.HOME/'registry'
    entries,matrix=c.inventory(registry)
    slot,=[s for s in matrix if s['trial']==trial]
    d=root/trial
    row=entries[slot['condition']]
    provider=slot['provider']
    fingerprint=sha(policy)
    configs=read(bundle)
    with c.exclusive(root):
        require(cfg==read(root/'policy.json') and Path(cfg['root']).resolve()==root.resolve()
                and cfg['source_files']==c.code() and c.unchanged(cfg)
                and sha(bundle)==cfg['bindings'] and sha(registry/'index.json')==cfg['index']
                and read(amendment)==dict(policy=fingerprint,code=resume.code(),
                    **resume.cost_anchor(home/'read-phase'),
                    receipts={p.name:sha(p) for p in (home/'interruptions').glob('*.json')}),
                'Resume provenance differs')
        require(c.inspect_trial(d,slot,fingerprint)=='review_required' and row['domain']=='ahb_to_apb_v1'
                and read(d/'slot.json')==dict(slot=slot,policy=fingerprint)
                and read(d/'plan.json')==dict(inputs=row,profile=sha(bundle),budget=cfg['providers'][provider])
                and read(d/'review-required.json')['error']=='ValueError'
                and all(not (d/name).exists() for name in ('result.json','projection.json','evaluation.json')),
                'Not an interrupted AHB review')
        before=c.evidence_files(d)
        task,files,grader,ordinary=c.adapters.select(row,configs,c.adapters.qualify(configs))
        verify=resume.compile_review.adapter(row,ordinary)
        timeouts=[]
        def replay(g,path,role,source):
            raw=read(path/'result.json')
            if role in ('terminal','heldout') and raw['category'] in ('infrastructure_timeout','test_timeout'):
                require(raw['source_sha256']==source and raw['evaluation_role']==role,'Foreign timeout')
                timeouts.append(role)
                return resume.interrupt.timeout_receipt(path,g,role)
            return verify(g,path,role,source)
        result=c.episode.review(d,task,files,grader,provider,replay)
        held=read(d/'reserved.json')
        check_terminal(result,sha(d/'session/submission'/task['deliverable']))
        require('terminal' in timeouts and held['source_sha256']==result['source']
                and result['server_models']==[MODELS[provider]], 'Incomplete role binding')
        projection=c.exchange.project(d,trial,task,provider,result,starter=files[task['deliverable']])
        ck.validate(projection,slot,row)
        require(c.evidence_files(d)==before, 'Trial changed during independent replay')
        save(d/'timeout-audit.json',dict(schema='submitted-timeout-v1',raw=digest(before),
             reviewer=sha(__file__),amendment=sha(amendment),roles=timeouts))
        save(d/'result.json',result)
        save(d/'projection.json',projection)
        save(d/'evaluation.json',dict(trial=trial,receipt=sha(d/'reserved.json'),
             source=result['source'],category=held['category'],reward=held['reward']))
        save(d/'completion.json',dict(result_sha256=sha(d/'result.json'),evidence_files=c.evidence_files(d)))
        require(c.inspect_trial(d,slot,fingerprint)=='sealed','Failed to seal audit')
        return result
