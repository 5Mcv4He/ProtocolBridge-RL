"""Qualify several objectives per fixed RTL bank. Never used to grade submissions."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_admission_v1 import write_new
from environment.ahb_banked_admission_v1 import archive_check
from scripts.diagnostic_candidates_v1 import candidate
from scripts.diagnostic_gate_v1 import challenges
from task_families.diagnostics_v1.bank import ROOT, read, sha, implementations, sources
from task_families.diagnostics_v1.bench import render
from task_families.diagnostics_v1.objects import controls, parse
from task_families.diagnostics_v1.oracle import audit, reserve, witness
from task_families.repair_conditions_v2 import require

OLD=ROOT/'experiments/activity-v1'
HOME=ROOT/'experiments/activity-v2'
JOB='task_families.diagnostics_v2.job'
FILES=('environment/durable_job.py',JOB.replace('.','/')+'.py')
RUNNER='task_families.diagnostics_v2.pool'


def manifest(c,goal):
    meta,_=candidate(c,goal)
    h=sha256((json.dumps(meta,indent=2)+'\n').encode()).hexdigest()
    row,=[x for x in read(OLD/'candidates.json')['attempts'] if x['base']==c['task_id'] and x['goal']==goal]
    require(row.get('manifest_sha256')==h,'Changed or inapplicable candidate')
    return h


def design(c,config_hash,commitment):
    require(c in read(OLD/'objects.json'),'Unregistered object')
    goals=['detect','isolate']+(['shortest_exchange'] if 'depth' in c else [])
    deps=sources(c)
    for f in [*FILES,'task_families/diagnostics_v2/batch.py','scripts/diagnostic_gate_v1.py',
              'environment/activity_feedback_v1.py','task_families/ahb_to_apb_v1/bridge.sv.in']:
        deps[f]=sha(ROOT/f)
    return dict(contract=c,manifests={g:manifest(c,g) for g in goals},sources=deps,
                implementations=implementations(c),config_sha256=config_hash,reserved_commitment=commitment)


def schedule(c,private):
    if private:
        return [('extra','isolate',1),('blind','isolate',0)]
    tests=[(name,g,y) for g in ('detect','isolate') for name,y in [('split',1),('miss',0)]]
    if 'depth' in c:
        tests.extend([('minimum','shortest_exchange',1),('long','shortest_exchange',0)])
    return tests


def suite(c,bit,private):
    cases={k:(role,r) for k,role,r in challenges(c,bit) if (role=='heldout')==private}
    if not private and 'depth' in c:
        cases['long']=('terminal',witness(c,'shortest_exchange')+[[0,0,0]])
    # Preserve the exact v1 RTL, pin driver and reset schedule. Only select
    # which initial stimulus block executes at process startup.
    prefix=None
    blocks=[]
    for i,(role,rows) in enumerate(cases.values()):
        require(parse(c,json.dumps(rows).encode())==rows,'Invalid stimulus')
        extra=reserve(c,rows,bit)[0] if private else None
        text=render(c,rows,role,extra).decode()
        head,body=text.rsplit('initial begin repeat(',1)
        require(body.endswith('end endmodule\n') and prefix in (None,head),'Different fixed banks')
        prefix=head
        blocks.append('initial if ($test$plusargs("slot%d")) begin repeat('%i+
                      body.removesuffix(' endmodule\n'))
    slots=[list(cases).index(k) for k,_,_ in schedule(c,private)]
    return cases,slots,(prefix+'\n'.join(blocks)+'\nendmodule\n').encode()


def execute(plan,config,secret,out,private,launch=False):
    start=time.monotonic()
    c=plan['contract']
    require(plan==design(c,sha(config),sha(secret)),'Unmatched gate plan')
    tr=ShortJob(config)
    bit=read(secret)['bit']
    cases,slots,sv=suite(c,bit,private)
    cfg={k:tr.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    files={n:(ROOT/n).read_bytes() for n in FILES}
    files.update({'bank.sv':sv,'config.json':json.dumps(dict(cfg,slots=slots),sort_keys=True).encode()})
    identity=dict(base=c['task_id'],reserved=private,manifests=plan['manifests'],sources=plan['sources'])
    if launch:
        out.mkdir(parents=True)
        tr.launch(files,JOB,[],out,identity)
        tr.collect(out,[*files,'grade'],identity)
        write_new(out/'time.json',dict(seconds=time.monotonic()-start))
    root=out/'evidence'
    req=read(root/'request.json')
    require(archive_check(out)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
            and req==read(out/'deployment.json')['request'] and req['identity']==identity
            and req['module']==JOB and req['args']==[] and read(out/'job.json')['exit_code']==0
            and req['files']=={k:sha256(v).hexdigest() for k,v in files.items()}
            and all((root/n).read_bytes()==v for n,v in files.items()),'Unbound batch')
    folder=root/'grade'
    run=read(folder/'run.json')
    require(run['compile_exit']==0,'No circuit')
    jobs=[]
    vcs=tr.cfg['toolchain']['vcs']+'_Full64'
    for i,(name,goal,y) in enumerate(schedule(c,private)):
        role,rows=cases[name]
        key='sim%d'%i
        log=(folder/(key+'.log')).read_text()
        require(run[key+'_exit']==0 and re.findall(r'Compiler version (\S+); Runtime version (\S+);',log)==[(vcs,vcs)],
                'Incomplete simulation')
        result=audit(c,goal,rows,log,bit if private else None)
        require(result['reward']==y,'Control did not demonstrate objective')
        if private:
            for k in ['detected','distinct_signatures']:
                result.pop(k)
        jobs.append(dict(result,step=key,role=role,challenge=name,goal=goal,
                         simulation_seconds=run[key+'_seconds'],simulation_exit=run[key+'_exit']))
    return dict(jobs=jobs,wall_seconds=read(out/'time.json')['seconds'],vcs=vcs,
                compile_seconds=run['compile_seconds'],compile_exit=run['compile_exit'],
                evidence_sha256=sha(out/'evidence.tgz'))


def qualify(plan,receipt):
    c=plan['contract']
    require(plan==design(c,plan['config_sha256'],plan['reserved_commitment']),'Unmatched gate dependencies')
    n=len(controls(c))+2
    lengths=dict(split=len(witness(c,'isolate')),miss=1,extra=2 if 'depth' in c else 1,
                 blind=1,minimum=c.get('depth',0)+1,long=c.get('depth',0)+2)
    seen=set()
    for key in ('fixed','reserved'):
        bank=receipt[key]
        private=key=='reserved'
        tests=schedule(c,private)
        digest=bank['evidence_sha256']
        require(re.fullmatch('[a-f0-9]{64}',digest) and digest not in seen and bank['compile_exit']==0
                and len(bank['jobs'])==len(tests) and bank['vcs']=='O-2018.09-SP2_Full64','Invalid build')
        seen.add(digest)
        for i,((k,g,y),job) in enumerate(zip(tests,bank['jobs'])):
            role='heldout' if private else ('public' if k=='split' else 'terminal')
            require((k,g,y,role,'sim%d'%i)==tuple(job[f] for f in ('challenge','goal','reward','role','step'))
                    and job['verification_complete'] is True and job['simulation_exit']==0
                    and job['category']==('pass' if y else 'insufficient_detection')
                    and job['checked']==lengths[k]*(n+int(private))
                    and (k!='split' or (job['detected'],job['distinct_signatures'])==(n-2,n-1))
                    and (k!='miss' or job['detected']<n-2),'Unverified gate row')
