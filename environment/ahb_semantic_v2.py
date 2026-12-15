"""Standalone repair profile. Retain frozen testbench, inputs and log audit."""
import hashlib
import json
import shlex
from pathlib import Path

from environment.ahb_backend_v1 import Backend, EXECUTION_FILES, ROOT, read, sha, save
from verification_components.ahb_source_v2 import source_policy
from task_families.repair_conditions_v2 import require

MODULE = 'verification_components.ahb_source_v2'
EXTRA = ['verification_components/ahb_source_v2.py','verification_components/rtl_interface_v1/ports.py']
PROFILE = EXTRA + ['environment/ahb_semantic_v2.py']


class SemanticBackend(Backend):
    def __init__(self, original):
        super().__init__(original.package, original.manifest_sha256, original.config,
                         original.inputs, original.seeds)
        require(self.input_sha256 == original.input_sha256 and self.sources == original.sources,
                'Changed base dependencies')
        self.sources.update({n:sha(ROOT/n) for n in PROFILE})

    def identity(self, role, source_hash):
        return dict(super().identity(role,source_hash), domain='ahb-repair-semantic-v2')

    def grade(self, source, out, phase):
        self.check()
        require(phase in self.inputs, 'Unknown role')
        out = Path(out).resolve()
        out.mkdir(parents=True, exist_ok=False)
        raw = Path(source).read_bytes()
        (out/'candidate.sv').write_bytes(raw)
        h = sha(out/'candidate.sv')
        try:
            reason = source_policy(raw.decode('utf-8'))
        except UnicodeDecodeError:
            reason = 'invalid_encoding'
        if reason:
            r = dict(reward=None, category='invalid_submission', verification_complete=False,
                     reason=reason, source_sha256=h, evaluation_role=phase)
            save(out/'result.json',r)
            return r
        entry = self.cfg['eda_env_script']
        require(self.transport.remote('sha256sum '+shlex.quote(entry)).decode().split()[0]
                == self.cfg['environment_entry_sha256'], 'Changed environment')
        files = {n:(ROOT/n).read_bytes() for n in EXECUTION_FILES+EXTRA}
        files.update({'candidate.sv':raw, 'contract.json':(self.package/'contract.json').read_bytes(),
                      'input.json':self.inputs[phase].read_bytes(),
                      'config.json':(json.dumps({k:self.cfg[k] for k in ('eda_env_script','ahb','apb')},indent=2)+'\n').encode()})
        require(all(hashlib.sha256(files[n]).hexdigest()==self.sources[n] for n in EXECUTION_FILES+EXTRA),
                'Execution bytes changed')
        args = ['--contract','contract.json','--source','candidate.sv','--input','input.json',
                '--config','config.json','--out','grade']
        self.transport.launch(files,MODULE,args,out,self.identity(phase,h))
        result = self.collect(out)
        require(sha(source)==h and result['source_sha256']==h, 'Candidate changed')
        return result

    def collect(self, out):
        req = read(Path(out)/'deployment.json')['request']
        require(req['module']==MODULE and all(req['files'][k]==self.sources[k] for k in EXECUTION_FILES+EXTRA),
                'Wrong evaluator')
        require(req['files']['input.json']==self.input_sha256[req['identity']['role']],
                'Changed evaluation input')
        result = super().collect(out)
        require(result['category']!='invalid_submission','Local and worker policies disagree')
        return result
