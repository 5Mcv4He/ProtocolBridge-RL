"""Always launch a fresh full frozen campaign for passing terminal pin probes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from environment.ahb_admission_v1 import write_new
from scripts.legacy_family_v3 import COMMAND, recover
from task_families.legacy_repair_v1.grade import intervals, release_build
from .sites import TARGETS, read, require, sha, accepts
from .pins import evaluate

FULL = """
import sys
from pathlib import Path
from importlib import import_module
sys.path.insert(0,str(Path.cwd()))
key,src,out,seed=sys.argv[1:]
module=import_module('verifier.task'+key+'.campaign')
module.grade(Path(src),Path(out),seed=int(seed))
"""


def run_full(key, workspace, config, seed, out, launch):
    src = recover(key,workspace)
    candidate = out/'bridge.sv'
    run = out/'grade'
    args = [sys.executable,'-I','-B','-c']
    require(accepts(key,candidate.read_bytes()) and type(seed)is int and 17<seed<2**31
            and not {'compile_cache','variant'} & read(config).keys(),'Unsafe full evaluation')
    if launch:
        with (out/'controller.log').open('xb') as stream:
            subprocess.run(args+[FULL,key,str(candidate),str(run),str(seed)],cwd=src,timeout=1000,check=True,
                           stdout=stream,stderr=subprocess.STDOUT,
                           env=dict(PATH=os.environ['PATH'],HOME=os.environ['HOME'],PB_CONFIG=str(config)))
    result = read(run/'result.json')
    inputs = {p.name:sha(p) for p in (src/f'verifier/task{key}').glob('*.sv')}
    require(sha(candidate)==sha(run/'bridge.sv')==result['source_sha256']
            and result['public'] is False and sha(run/'cases.json')==result['suite_sha256']
            and result['compile_exit']==0 and not result.get('compile_reused')
            and read(run/'runtime.json')['inputs']==read(run/'backend.json')['inputs']==dict(inputs,candidate=sha(candidate)),
            'Full build receipt mismatch')
    # The frozen replay command checks generated vectors, monitors and cross bins.
    scores = json.loads(subprocess.check_output(args+[COMMAND,key,str(seed),'reference',str(run),'replay',''],
                                                cwd=src,timeout=45))
    require(result['cases']==scores and result['reward']==scores[-1]['reward']==1
            and result['category']=='pass' and result['verification_complete']
            and not result['functional_cross']['missing'],'Pin and campaign verdict disagree')
    logs = []
    for row in scores:
        log = run/row['name']/'simulation.log'
        require(re.findall(r'Compiler version (\S+); Runtime version (\S+);', log.read_text())==
                [('O-2018.09-SP2_Full64',)*2],'Unqualified simulation')
        logs.append(sha(log))
    if launch:
        release_build(config,run)
    return dict(source=sha(candidate),suite=sha(run/'cases.json'),result=sha(run/'result.json'),
                logs=sha256(json.dumps(logs).encode()).hexdigest(),cases=len(scores),
                checked=result['checked'],aborted=result['aborted'],cross=result['functional_cross']['observed'],
                **intervals(run))


class Grader:
    def __init__(self, key, workspace, config, legacy_config, selector):
        self.key = key
        self.goal = TARGETS[key][1]
        self.workspace = Path(workspace).resolve()
        self.config = Path(config).resolve()
        self.legacy = Path(legacy_config).resolve()
        self.selector = selector
        self.files = {p:sha(p) for p in (self.config,self.legacy)}
        recover(key,self.workspace)

    def grade(self, source, out, role):
        tick = time.monotonic()
        folder = Path(out).resolve()
        folder.mkdir(parents=True)
        (folder/'bridge.sv').write_bytes(Path(source).read_bytes())
        digest = sha(source)
        grade = self.measure(folder,role,digest,True)
        require(sha(source)==digest==sha(folder/'bridge.sv'),'Changed source')
        grade.update(wall_seconds=time.monotonic()-tick)
        write_new(folder/'result.json',grade)
        return grade

    def measure(self, folder, role, digest, launch):
        raw = (folder/'bridge.sv').read_bytes()
        require(role in ('public','terminal','heldout') and sha256(raw).hexdigest()==digest
                and all(sha(p)==h for p,h in self.files.items()),'Changed grade basis')
        grade = dict(schema='bridge-site-v1',goal=self.goal,evaluation_role=role,source_sha256=digest,
                     verification_complete=False,reward=None,category='invalid_submission')
        if accepts(self.key,raw):
            pins = evaluate(self.key,raw,self.config,folder/'pins',role,self.selector['phases'],launch=launch)
            grade.update(verification_complete=True, handoff=pins,compile_calls=1,simulation_calls=1,
                         compile_seconds=pins['compile_seconds'],simulation_seconds=pins['simulation_seconds'],
                         reward=pins['reward'],category='pass' if pins['reward'] else 'transaction_functional_error')
            if role=='terminal' and pins['reward']:
                full = run_full(self.key,self.workspace,self.legacy,self.selector['seed'],folder,launch)
                grade.update(campaign=full,compile_calls=2,simulation_calls=1+full['cases'],
                             time_basis='pin_job_and_campaign_intervals_including_transfer',
                             compile_seconds=pins['compile_seconds']+full['compile_seconds'],
                             simulation_seconds=pins['simulation_seconds']+full['simulation_seconds'])
        require((folder/'pins').exists()==('handoff' in grade) and (folder/'grade').exists()==('campaign' in grade),
                'Unexpected evidence')
        return grade


def replay(grader, folder, role, digest):
    result = read(folder/'result.json')
    observed = grader.measure(folder.resolve(),role,digest,False)
    require(result['wall_seconds']>=0 and result==dict(observed,wall_seconds=result['wall_seconds']),
            'Submission or receipt changed')
    return result
