"""Finite AHB/APB grading adapter over a reusable frozen-job transport.

The native Session consumes only spec.md and bridge.sv. This trusted adapter
binds complete role inputs and the exact generated package, and exposes no
candidate-selected module, checker, private input, or command.
"""
import json
import tempfile
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport, sha, save
from task_families.ahb_to_apb_v1.generate import generate
from task_families.ahb_to_apb_v1.grade import SOURCES, source_policy
from task_families.ahb_to_apb_v1.grade_inputs import derive
from task_families.ahb_to_apb_v1.grade_audit import audit
from task_families.router_v3.toolchain import check as check_toolchain

ROOT=Path(__file__).resolve().parents[1]
EXECUTION_FILES=['task_families/ahb_to_apb_v1/'+n for n in SOURCES]+['environment/durable_job.py']
ADAPTER_FILES=EXECUTION_FILES+['environment/ahb_backend_v1.py','environment/frozen_eda_job_v1.py',
    'task_families/ahb_to_apb_v1/grade_audit.py','task_families/router_v3/toolchain.py']


def read(path):return json.loads(Path(path).read_text())


def verify_package(package,manifest_sha256):
    package=Path(package)
    if sha(package/'manifest.json')!=manifest_sha256:raise ValueError('Package identity changed')
    contract=read(package/'contract.json');manifest=read(package/'manifest.json')
    # Regeneration binds the semantic specification, initial file, complete
    # control set, oracle and producer, not just the manifest's listed entries.
    with tempfile.TemporaryDirectory() as tmp:
        expected=generate(contract,Path(tmp)/'expected')
    if expected!=manifest or any(sha(package/n)!=h for n,h in expected['files'].items()):
        raise ValueError('Package is not the complete source-matched generated contract')
    return contract


class Backend:
    def __init__(self,package,manifest_sha256,config,inputs,seeds):
        self.package=Path(package).resolve();self.manifest_sha256=manifest_sha256
        self.transport=Transport(config);self.config=self.transport.config;self.config_sha256=self.transport.config_sha256;self.cfg=self.transport.cfg
        if not isinstance(inputs,dict) or set(inputs)!={'public','terminal','heldout'}:raise ValueError('Three separate input roles required')
        self.inputs={k:Path(v).resolve() for k,v in inputs.items()}
        if len(set(self.inputs.values()))!=3:raise ValueError('Distinct role files required')
        self.input_sha256={k:sha(v) for k,v in self.inputs.items()};self.seeds=dict(seeds)
        self.sources={n:sha(ROOT/n) for n in ADAPTER_FILES}
        self.contract=verify_package(self.package,self.manifest_sha256)
        self.task=dict(task_id=self.contract['task_id'],family='finite_ahb_apb_v1',deliverable='bridge.sv')
        self.taskdir=self.package;self.check()

    def check(self):
        self.transport.check();verify_package(self.package,self.manifest_sha256)
        for name in ('eda_env_script','ahb','apb'):
            v=self.cfg.get(name)
            if not isinstance(v,str) or not v.startswith('/') or any(c in v for c in '\x00\n\r'):raise ValueError('Trusted absolute tool location required')
        h=self.cfg.get('environment_entry_sha256')
        if not isinstance(h,str) or len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise ValueError('Environment identity required')
        if self.cfg.get('compile_cache') or 'variant' in self.cfg:raise ValueError('No unqualified cache or control selection')
        expected=derive(self.contract,self.seeds)
        if any(sha(v)!=self.input_sha256[k] or read(v)!=expected[k] for k,v in self.inputs.items()):raise ValueError('Frozen role input changed')
        if any(sha(ROOT/n)!=h for n,h in self.sources.items()):raise ValueError('Execution or audit source changed')

    def identity(self,role,source_hash):
        return dict(domain='finite_ahb_apb_v1',role=role,source_sha256=source_hash,
                    package_manifest_sha256=self.manifest_sha256,config_sha256=self.config_sha256,
                    input_sha256=self.input_sha256[role],sources=self.sources)

    def grade(self,source,out,phase):
        self.check()
        if phase not in self.inputs:raise ValueError('Unknown evaluation role')
        out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
        raw=Path(source).read_bytes();(out/'candidate.sv').write_bytes(raw);h=sha(out/'candidate.sv')
        try:reason=source_policy(raw.decode('utf-8'))
        except UnicodeDecodeError:reason='invalid_encoding'
        if reason:
            r=dict(reward=None,category='invalid_submission',verification_complete=False,reason=reason,source_sha256=h,evaluation_role=phase)
            save(out/'result.json',r);return r
        entry=self.cfg['eda_env_script']
        # Bind the actual unified tool entry before any candidate deployment.
        import shlex
        value=self.transport.remote('sha256sum '+shlex.quote(entry)).decode().split()[0]
        if value!=self.cfg['environment_entry_sha256']:raise ValueError('Qualified environment changed')
        files={n:(ROOT/n).read_bytes() for n in EXECUTION_FILES}
        files.update({'candidate.sv':raw,'contract.json':(self.package/'contract.json').read_bytes(),
                      'input.json':self.inputs[phase].read_bytes(),
                      'config.json':(json.dumps({k:self.cfg[k] for k in ('eda_env_script','ahb','apb')},indent=2)+'\n').encode()})
        identity=self.identity(phase,h)
        args=['--contract','contract.json','--source','candidate.sv','--input','input.json','--config','config.json','--out','grade']
        self.transport.launch(files,'task_families.ahb_to_apb_v1.grade',args,out,identity)
        result=self.collect(out)
        if sha(source)!=h:raise ValueError('Candidate changed while grading')
        return result

    def collect(self,out):
        self.check();out=Path(out);deployment=read(out/'deployment.json')
        given=deployment['request']['identity'];role=given['role'];identity=self.identity(role,given['source_sha256'])
        if given!=identity:raise ValueError('Recovery source differs')
        e,state,digest=self.transport.collect(out,['candidate.sv','contract.json','input.json','config.json','grade'],identity)
        for n in ('candidate.sv','contract.json','input.json','config.json'):
            if sha(e/n)!=deployment['request']['files'][n]:raise ValueError('Executed request bytes changed')
        result=read(e/'grade/result.json')
        checked=audit(e/'grade',self.contract,read(self.inputs[role]),identity['source_sha256'])
        expected_exit=0 if result['category'] in ('pass','compile_error','transaction_functional_error','protocol_timing_error','invalid_submission') else 2
        if state.get('exit_code')!=expected_exit:raise ValueError('Remote process status differs from semantic result; evidence retained')
        if result['inputs']['environment_entry']!=self.cfg['environment_entry_sha256']:raise ValueError('Executed environment differs')
        if checked.get('toolchain'):check_toolchain(checked['toolchain'],self.cfg['toolchain'])
        result=dict(result,package_manifest_sha256=self.manifest_sha256,input_sha256=self.input_sha256[role],evidence_sha256=digest,audit=checked)
        self.check()
        if (out/'result.json').exists() and read(out/'result.json')!=result:raise ValueError('Recovery would replace an earlier result')
        save(out/'result.json',result)
        return result
