"""Review compile-only AHB failures without claiming a simulator ran.

Preserve the v13 archive, contract and material checks. A compile failure has
a compiler banner and candidate diagnostics, but no runtime or UVM banner.
"""
import re
from environment.task_pool_v13 import (consumer, archive_check, MODULE, EXECUTION_FILES, EXTRA, audit)
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require


def banner(log,expected):
    versions=re.findall(r'^\s*Version (\S+) -- ',log,re.M)
    require(len(versions)==1 and versions[0].removesuffix('_Full64')==expected,'Unknown compiler')
    lines=log.splitlines()
    positions=[i for i,line in enumerate(lines) if line.startswith('Error-')]
    require(positions and all('candidate.sv' in '\n'.join(lines[i:i+3]) for i in positions),
            'Not exclusively candidate diagnostics')
    return len(positions)


def compile_only(folder,backend,role,source):
    backend.check()
    evidence=folder/'evidence'
    require(sha(folder/'candidate.sv')==source and consumer.source_policy((folder/'candidate.sv').read_text()) is None,
            'Rejected or changed source')
    archived=archive_check(folder)
    required={str(f.relative_to(evidence)) for f in evidence.rglob('*') if f.is_file()}
    request=read(evidence/'request.json')
    job=read(folder/'job.json')
    require(required==archived and job['status']=='finished' and job['exit_code']==0
            and request==read(folder/'deployment.json')['request']
            and request['identity']==backend.identity(role,source) and request['module']==MODULE
            and all(request['files'][k]==backend.sources[k] for k in EXECUTION_FILES+EXTRA)
            and all(sha(evidence/n)==request['files'][n] for n in
                    ('config.json','input.json','candidate.sv','contract.json'))
            and sha(evidence/'candidate.sv')==source
            and sha(evidence/'input.json')==backend.input_sha256[role]
            and sha(evidence/'contract.json')==sha(backend.package/'contract.json')
            and read(evidence/'config.json')=={k:backend.cfg[k] for k in ('eda_env_script','ahb','apb')},
            'Grade provenance changed')
    raw=read(evidence/'grade/result.json')
    checked=audit(evidence/'grade',backend.contract,read(backend.inputs[role]),source)
    require(checked==dict(status='audited',reward=0,category='compile_error',actual_simulations=0,toolchain=None)
            and not raw['runs'] and raw['compile']['exit_code'] not in (0,124,137)
            and raw['inputs']['environment_entry']==backend.cfg['environment_entry_sha256'],
            'Not a candidate compile error')
    banner((evidence/'grade/compile.log').read_text(errors='replace'),backend.cfg['toolchain']['vcs'])
    replay=dict(raw,package_manifest_sha256=backend.manifest_sha256,
                input_sha256=backend.input_sha256[role],evidence_sha256=sha(folder/'evidence.tgz'),audit=checked)
    require(replay==read(folder/'result.json'),'Changed adapter result')
    return replay


def adapter(row,review):
    if row.get('domain')!='ahb_to_apb_v1':
        return review
    def check(backend,path,role,source):
        r=read(path/'result.json')
        if r.get('category')=='compile_error' and r.get('schema')=='ahb-independent-grade-v1':
            return compile_only(path,backend,role,source)
        return review(backend,path,role,source)
    return check
