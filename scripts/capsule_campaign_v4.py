"""Replay original generated X2P suites, using only the module files pinned in each package."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_banked_admission_v1 import archive_check
from scripts.legacy_capsule_pins_v1 import describe, PAIRS
from scripts.legacy_family_v3 import COMMAND
from task_families.diagnostics_v3.pool import HOME as PREVIOUS, ROOT, read, require, sha

HOME = PREVIOUS.parent/'activity-v4'
MODULE = 'scripts.capsule_job_v4'
PLAN = HOME/'capsules-plan.json'


def description(source):
    spec = describe(source)
    return dict(task=spec['key'],manifest=PAIRS[spec['key']],key='002' if 'windows' in spec else '003',
                count=27 if 'windows' in spec else 25 if spec['ports']==3 else 23,
                controls=['reference',spec['negative']])


def plan(packages,config,transport,seeds):
    require(set(packages)==set(PAIRS)==set(read(seeds)), 'Missing package')
    files = ['scripts/capsule_campaign_v4.py','scripts/capsule_job_v4.py','scripts/legacy_family_v3.py',
             'scripts/legacy_capsule_pins_v1.py','environment/ahb_banked_admission_v1.py',
             'environment/durable_job.py','environment/frozen_eda_job_v1.py','environment/activity_feedback_v1.py',
             'task_families/package.py']
    data = [description(f) for f in packages.values()]
    return dict(cohorts=data,config=sha(config),transport=sha(transport),seeds=sha(seeds),
                sources={f:sha(ROOT/f) for f in files},window=sha(HOME/'window.json'),
                max_builds=2*len(data),max_simulations=2*sum(x['count'] for x in data),
                model_starts=0,scope='Fresh standalone AMBA suites for each original manifest, correct first, then '
                'one local fault until first failure. Replay every observation, require all reference bins. '
                'No solver qualification from these controls. Stop affected family on unexpected outcome.')


def bundle(source,config,transport,seeds,control):
    z = description(source)
    k = z['key']
    require(control in z['controls'],'Unapproved control')
    manifest = read(source/'family-manifest.json')['files']
    names = [n for n in manifest if n.startswith('verifier/task'+k+'/') and n.endswith(('.py','.sv'))]
    names += ['verifier/scenarios.py','environment/remote_backend.py','fixtures/task'+k+'/'+control+'.sv']
    files = {n:(source/n).read_bytes() for n in names}
    require(all(sha256(b).hexdigest()==manifest[n] for n,b in files.items()),'Changed source')
    files.update({n:(ROOT/n).read_bytes() for n in ('scripts/capsule_job_v4.py','environment/durable_job.py')})
    legacy = read(config)
    cfg = {n:legacy[n] for n in ('eda_env_script','vip_root','axi_vip_root','designware_home')}
    require(cfg['eda_env_script']==read(transport)['eda_env_script'],'Different environment')
    cfg['environment_entry_sha256'] = read(transport)['environment_entry_sha256']
    seed = read(seeds)[z['task']]
    require(type(seed)==int and 17<seed<2**31,'Invalid campaign seed')
    files['job-config.json'] = json.dumps(cfg,sort_keys=True).encode()
    files['selection.json'] = json.dumps(dict(key=k,control=control,count=z['count'],seed=seed)).encode()
    return files,dict(role='capsule',task=z['task'],control=control,manifest=z['manifest'],plan=sha(PLAN))


def execute(source,config,transport,seeds,control,out,before=None):
    design = read(PLAN)
    z = description(source)
    require(z in design['cohorts'] and sha(config)==design['config'] and sha(transport)==design['transport']
            and sha(seeds)==design['seeds'] and all(sha(ROOT/n)==h for n,h in design['sources'].items()),
            'Mismatched campaign')
    files,identity = bundle(source,config,transport,seeds,control)
    tr = ShortJob(transport)
    if before and not out.exists():
        before()
        out.mkdir(parents=True)
        tr.launch(files,MODULE,[],out,identity)
    if before and not (out/'evidence').exists():
        tr.collect(out,[*files,'actual.json','grade','elapsed.json'],identity,2200)
    e = out/'evidence'
    req = read(e/'request.json')
    require(archive_check(out)=={str(f.relative_to(e)) for f in e.rglob('*') if f.is_file()}
            and read(out/'job.json')['exit_code']==0 and req==read(out/'deployment.json')['request']
            and req['identity']==identity and req['module']==MODULE and req['args']==[]
            and req['files']=={n:sha256(b).hexdigest() for n,b in files.items()}
            and all((e/n).read_bytes()==b for n,b in files.items()),'Unbound run')
    work = read(out/'deployment.json')['release']+'/build'
    cfg = read(e/'job-config.json')
    cfg.pop('environment_entry_sha256')
    require(read(e/'actual.json')==dict(cfg,execution='local',remote_root=work),'Nonstandard execution')
    key = z['key']
    folder = e/'grade'
    r = read(folder/'result.json')
    inputs = {f.name:sha(f) for f in (e/('verifier/task'+key)).glob('*.sv')}
    inputs['candidate'] = sha(e/('fixtures/task'+key)/(control+'.sv'))
    require(r['source_sha256']==sha(folder/'bridge.sv')==inputs['candidate'] and not r['public']
            and r['suite_sha256']==sha(folder/'cases.json') and r['compile_exit']==0 and not r.get('compile_reused')
            and read(folder/'runtime.json')['inputs']==read(folder/'backend.json')['inputs']==inputs,
            'Missing standalone build')
    # Use a separately verified package for the interpreter, never the collected archive.
    command = COMMAND.replace("{'002':26,'003':21,'004':23}[key]",str(z['count']))
    args = [sys.executable,'-I','-B','-c',command,key,str(read(seeds)[z['task']]),control,
            str(folder.resolve()),'replay','']
    rows = json.loads(subprocess.check_output(args,cwd=source,timeout=50))
    complete = control=='reference'
    require(rows==r['cases'] and r['reward']==rows[-1]['reward']==int(complete),'Unequal replay')
    if complete:
        require(len(rows)==z['count'] and r['verification_complete'] and not r['functional_cross']['missing']
                and r['functional_cross']['required']==r['functional_cross']['observed']>0,
                'Missing coverage')
    else:
        require(rows[-1]['failures'] or rows[-1]['timing_failures'],'No observed functional defect')
    for row in rows:
        log = (folder/row['name']/'simulation.log').read_text()
        require(re.findall(r'Compiler version (\S+); Runtime version (\S+);',log)==[('O-2018.09-SP2_Full64',)*2],
                'Unmatched simulator')
    return dict(identity,archive=sha(out/'evidence.tgz'),source=inputs['candidate'],suite=r['suite_sha256'],
                cases=len(rows),checks=sum(x.get('scoreboard',{}).get('checked',0) for x in rows),
                bins=r.get('functional_cross',{}).get('observed'),reward=r['reward'],category=r['category'],
                failed_case=r.get('failed_case'),seconds=read(e/'elapsed.json')['seconds'])
