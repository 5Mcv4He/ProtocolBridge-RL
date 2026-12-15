"""Use the archived shape, never the archived score, for the submitted bridge."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from task_families.bridge_sites_v1.campaign import Grader as Parent, replay
from .pins import full, exercise, variants, require, read, sha, ROLES, PLAN


def campaign(package,config,transport,seeds,raw,folder,launch):
    """Reuse only immutable package files. Bind the candidate before building."""
    shape = full.description(package)
    files, identity = full.bundle(package,config,transport,seeds,'reference')
    sub = 'task'+shape['key']
    name = 'fixtures/'+sub+'/reference.sv'
    require(sha256(files[name]).hexdigest()==read(package/'family-manifest.json')['files'][name],
            'Expected frozen parent')
    del files[name]
    selection = json.loads(files['selection.json'])
    selection['control'] = 'submission'
    files['selection.json'] = json.dumps(selection).encode()
    files['fixtures/'+sub+'/submission.sv'] = raw
    identity.update(control='submission',source=sha256(raw).hexdigest(),pin_plan=sha(PLAN))
    worker = full.ShortJob(transport)
    if launch:
        folder.mkdir()
        worker.launch(files,full.MODULE,[],folder,identity)
        worker.collect(folder,[*files,'actual.json','grade','elapsed.json'],identity,2200)
    root = folder/'evidence'
    request = read(root/'request.json')
    require(full.archive_check(folder)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
            and read(folder/'job.json')['exit_code']==0 and request==read(folder/'deployment.json')['request']
            and request['identity']==identity and request['module']==full.MODULE and request['args']==[]
            and request['files']=={n:sha256(b).hexdigest() for n,b in files.items()}
            and all((root/n).read_bytes()==b for n,b in files.items()),'Campaign evidence mismatch')
    cfg = json.loads(files['job-config.json'])
    cfg.pop('environment_entry_sha256')
    require(read(root/'actual.json')==dict(cfg,execution='local',
            remote_root=read(folder/'deployment.json')['release']+'/build'),'Foreign campaign')
    grade = root/'grade'
    result = read(grade/'result.json')
    expected = {p.name:sha(p) for p in (root/'verifier'/sub).glob('*.sv')}
    expected['candidate'] = identity['source']
    require(result['source_sha256']==identity['source']==sha(grade/'bridge.sv')
            and read(grade/'runtime.json')['inputs']==read(grade/'backend.json')['inputs']==expected
            and result['suite_sha256']==sha(grade/'cases.json') and result['public'] is False
            and result['compile_exit']==0 and not result.get('compile_reused'),'Unbound candidate')
    cmd = full.COMMAND.replace("{'002':26,'003':21,'004':23}[key]", str(shape['count']))
    args = [sys.executable,'-I','-B','-c',cmd,shape['key'],str(selection['seed']),'submission',
            str(grade.resolve()),'replay','']
    cases = json.loads(subprocess.check_output(args,cwd=package,timeout=50))
    require(cases==result['cases'] and len(cases)==shape['count'] and result['verification_complete']
            and result['reward']==cases[-1]['reward']==1 and not result['functional_cross']['missing']
            and result['functional_cross']['observed']==result['functional_cross']['required']>0,
            'Campaign and pins disagree, suspend this profile')
    for case in cases:
        log = (grade/case['name']/'simulation.log').read_text()
        require(re.findall(r'Compiler version (\S+); Runtime version (\S+);',log)==[('O-2018.09-SP2_Full64',)*2],
                'Unverified simulator')
    return dict(source=identity['source'],archive=sha(folder/'evidence.tgz'),suite=result['suite_sha256'],
                cases=len(cases),bins=result['functional_cross']['observed'],
                grade_seconds=read(root/'elapsed.json')['seconds'])


class Grader(Parent):
    def __init__(self,package,config,transport,seeds,selector):
        self.spec,options = variants(package)
        self.key = self.spec['key']
        self.goal = self.spec['negative']
        self.allowed = {b for raw in options.values() for b in (raw,raw[:-1])}
        self.package = package
        self.config = transport
        self.args = package,config,transport,seeds
        self.files = {Path(f):sha(f) for f in (config,transport,seeds,selector)}
        self.phases = read(selector)
        frozen = read(full.PLAN)
        require(sha(selector)==read(PLAN)['selector'] and self.phases in ([0,1,2],[0,2,1])
                and [sha(f) for f in (config,transport,seeds)]==[frozen[k] for k in ('config','transport','seeds')]
                and all(sha(full.ROOT/n)==h for n,h in read(PLAN)['sources'].items()), 'Changed inputs')

    def measure(self,folder,role,digest,launch):
        raw = (folder/'bridge.sv').read_bytes()
        require(role in ROLES and digest==sha256(raw).hexdigest()
                and all(sha(f)==h for f,h in self.files.items()), 'Source or role mismatch')
        result = dict(schema='bridge-site-v1',goal=self.goal,evaluation_role=role,
                      source_sha256=digest,verification_complete=False,reward=None,category='invalid_submission')
        if raw in self.allowed:
            pin = exercise(self.spec,raw,self.config,folder/'pins',self.phases[ROLES.index(role)],launch)
            result.update(verification_complete=True,handoff=pin,reward=pin['reward'],
                          category='pass' if pin['reward'] else 'transaction_functional_error',
                          compile_calls=1,simulation_calls=1,compile_seconds=pin['compile_seconds'],
                          simulation_seconds=pin['simulation_seconds'])
            if role=='terminal' and pin['reward']:
                receipt = campaign(*self.args,raw,folder/'suite',launch)
                result.update(campaign=receipt,compile_calls=2,simulation_calls=1+receipt['cases'],
                              time_basis='pin_process_seconds_and_separate_campaign_wall')
        require((folder/'pins').exists()==('handoff' in result) and
                (folder/'suite').exists()==('campaign' in result),'Unexpected evidence')
        return result
