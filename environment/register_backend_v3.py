"""Semantic-interface APB register grading over the shared immutable-job transport.

Public, terminal and held-out inputs remain distinct. This adapter does not
establish admission: resource, runtime and concrete controls need receipts.
"""
import hashlib,json
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport,sha,save
from environment.register_inputs_v1 import derive
from task_families.apb_register_v2.generate import inputs as verify_materials,DEPENDENCIES
from verification_components.register_source_v3.policy import source_policy
from task_families.apb_register_v2.grade_audit import audit
from task_families.router_v3.toolchain import check as check_toolchain
ROOT=Path(__file__).resolve().parents[1]
SOURCE_GATE_FILES=['verification_components/rtl_interface_v1/__init__.py','verification_components/rtl_interface_v1/ports.py',
                  'verification_components/register_source_v3/__init__.py','verification_components/register_source_v3/policy.py',
                  'verification_components/register_source_v3/campaign.py']
EXECUTION_FILES=list(DEPENDENCIES)+SOURCE_GATE_FILES+['environment/durable_job.py']
ADAPTER_FILES=EXECUTION_FILES+['environment/register_backend_v3.py','environment/frozen_eda_job_v1.py',
    'environment/register_inputs_v1.py','task_families/apb_register_v2/grade_audit.py','task_families/router_v3/toolchain.py']
def read(p):return json.loads(Path(p).read_text())

class Backend:
    def __init__(self,package,manifest_sha256,config,inputs,seeds):
        self.package=Path(package).resolve();self.manifest_sha256=manifest_sha256
        self.transport=Transport(config);self.config=self.transport.config;self.cfg=self.transport.cfg;self.config_sha256=self.transport.config_sha256
        if not isinstance(inputs,dict) or set(inputs)!={'public','terminal','heldout'}:raise ValueError('Three distinct role files required')
        self.inputs={k:Path(v).resolve() for k,v in inputs.items()}
        if len(set(self.inputs.values()))!=3:raise ValueError('Separate role files required')
        self.input_sha256={k:sha(p) for k,p in self.inputs.items()};self.seeds=dict(seeds)
        self.sources={n:sha(ROOT/n) for n in ADAPTER_FILES}
        self.contract,meta=verify_materials(self.package);self.task=dict(meta,deliverable='bridge.sv');self.taskdir=self.package
        self.check()

    def check(self):
        self.transport.check()
        if sha(self.package/'manifest.json')!=self.manifest_sha256:raise ValueError('Material identity changed')
        contract,_=verify_materials(self.package)
        for name in ('eda_env_script','apb_vip_root'):
            v=self.cfg.get(name)
            if not isinstance(v,str) or not v.startswith('/') or any(x in v for x in '\x00\r\n'):raise ValueError('Trusted absolute tool location required')
        h=self.cfg.get('environment_entry_sha256')
        if not isinstance(h,str) or len(h)!=64 or any(x not in '0123456789abcdef' for x in h):raise ValueError('Frozen environment digest required')
        if 'variant' in self.cfg or self.cfg.get('compile_cache'):raise ValueError('No external cache or alternate control')
        expected=derive(contract,self.seeds)
        if any(sha(p)!=self.input_sha256[k] or read(p)!=expected[k] for k,p in self.inputs.items()):raise ValueError('Frozen role input changed')
        if any(sha(ROOT/n)!=h for n,h in self.sources.items()):raise ValueError('Execution or audit source changed')

    def identity(self,role,source_hash):
        return dict(domain='apb_register_v3',role=role,source_sha256=source_hash,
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
            result=dict(reward=None,category='invalid_submission',verification_complete=False,reason=reason,source_sha256=h,evaluation_role=phase)
            save(out/'result.json',result);return result
        files={n:(ROOT/n).read_bytes() for n in EXECUTION_FILES}
        files.update({'candidate.sv':raw,'contract.json':(self.package/'contract.json').read_bytes(),'input.json':self.inputs[phase].read_bytes(),
            'config.json':(json.dumps({k:self.cfg[k] for k in ('eda_env_script','apb_vip_root')},indent=2)+'\n').encode()})
        role_input=read(self.inputs[phase]);identity=self.identity(phase,h)
        args=['contract.json','candidate.sv','grade','config.json','--seed',str(role_input['seed']),'--random-count',str(role_input['random_count'])]
        self.transport.launch(files,'verification_components.register_source_v3.campaign',args,out,identity)
        result=self.collect(out)
        if sha(source)!=h:raise ValueError('Candidate changed during grading')
        return result

    def collect(self,out):
        self.check();out=Path(out);deployment=read(out/'deployment.json');given=deployment['request']['identity']
        role=given['role'];identity=self.identity(role,given['source_sha256'])
        if given!=identity:raise ValueError('Recovery dependencies changed')
        expected_files={n:sha(ROOT/n) for n in EXECUTION_FILES}
        expected_files.update({'candidate.sv':sha(out/'candidate.sv'),'contract.json':sha(self.package/'contract.json'),
            'input.json':self.input_sha256[role], 'config.json':hashlib.sha256((json.dumps(
                {k:self.cfg[k] for k in ('eda_env_script','apb_vip_root')},indent=2)+'\n').encode()).hexdigest()})
        request=deployment['request'];role_input=read(self.inputs[role])
        args=['contract.json','candidate.sv','grade','config.json','--seed',str(role_input['seed']),'--random-count',str(role_input['random_count'])]
        if (expected_files['candidate.sv']!=given['source_sha256'] or request.get('files')!=expected_files
                or request.get('module')!='verification_components.register_source_v3.campaign' or request.get('args')!=args):
            raise ValueError('Recovery execution request or complete dependency set differs')
        e,state,digest=self.transport.collect(out,['candidate.sv','contract.json','input.json','config.json','grade'],identity)
        for n in ('candidate.sv','contract.json','input.json','config.json'):
            if sha(e/n)!=deployment['request']['files'][n]:raise ValueError('Executed request bytes differ')
        if read(e/'input.json')!=read(self.inputs[role]) or read(e/'contract.json')!=self.contract:raise ValueError('Wrong role or contract')
        if state.get('exit_code')!=0:raise ValueError('Incomplete remote grading job; retain for investigation')
        result=read(e/'grade/result.json')
        expected_gate={'source_policy_version':'register-source-policy-v3','source_policy_sha256':sha(ROOT/'verification_components/register_source_v3/policy.py'),
            'interface_parser_sha256':sha(ROOT/'verification_components/rtl_interface_v1/ports.py'),
            'source_gate_wrapper_sha256':sha(ROOT/'verification_components/register_source_v3/campaign.py')}
        if any(result.get(k)!=v for k,v in expected_gate.items()):raise ValueError('Executed source gate identity differs')
        checked=audit(e/'grade',self.contract,read(self.inputs[role]),identity['source_sha256'],sha(e/'config.json'),self.cfg['environment_entry_sha256'])
        if checked.get('toolchain'):check_toolchain(checked['toolchain'],self.cfg['toolchain'])
        result=dict(result,evaluation_role=role,input_seed=self.seeds[role],frozen_input_sha256=self.input_sha256[role],
            package_manifest_sha256=self.manifest_sha256,evidence_sha256=digest,audit=checked)
        self.check()
        if (out/'result.json').exists() and read(out/'result.json')!=result:raise ValueError('Recovery cannot replace earlier grade')
        save(out/'result.json',result);return result
