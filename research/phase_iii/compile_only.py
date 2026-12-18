"""Recheck a single-target AHB compiler rejection with no fictitious runtime banner."""
import re

from environment import task_pool_v13 as pool
from research.phase_ii.audit import require


def confirm(raw,checked,log,declared):
    stamps = re.findall(r'^\s*Version (\S+) -- ',log,re.M)
    require(len(stamps)==1 and re.sub(r'_Full64$','',stamps[0])==declared['vcs'],
            'Missing, ambiguous or different compiler')
    require(raw['category']=='compile_error' and raw['reward']==0 and
            raw['compile']['exit_code'] not in (0,124,137) and not raw['runs'] and
            raw['verification_complete'] is False and checked==dict(
                status='audited',reward=0,category='compile_error',
                actual_simulations=0,toolchain=None),'Unexpected activity or outcome')
    from task_families.ahb_to_apb_v1.grade_results import compile_result
    require(compile_result(log,raw['compile']['exit_code']).items()<=raw.items(),
            'Not a candidate compile failure')


def review(backend,folder,role,h):
    """Same deployment, input, archive and independent audit checks as v13."""
    from environment.ahb_semantic_v2 import SemanticBackend
    require(isinstance(backend,SemanticBackend),'Unexpected tool profile')
    backend.check()
    sha,read = pool.sha,pool.read
    root = folder/'evidence'
    require(h==sha(folder/'candidate.sv')==sha(root/'candidate.sv') and
            pool.consumer.source_policy((folder/'candidate.sv').read_text()) is None,
            'Unbound or inadmissible source')
    require(pool.archive_check(folder)=={str(f.relative_to(root)) for f in root.rglob('*')
                                        if f.is_file()},'Incomplete archive')
    req,job = read(root/'request.json'),read(folder/'job.json')
    require(job['status']=='finished' and job['exit_code']==0
            and req==read(folder/'deployment.json')['request']
            and req['identity']==backend.identity(role,h) and req['module']==pool.MODULE
            and all(req['files'][k]==backend.sources[k] for k in pool.EXECUTION_FILES+pool.EXTRA)
            and all(sha(root/n)==req['files'][n] for n in
                    ('config.json','input.json','candidate.sv','contract.json'))
            and sha(root/'input.json')==backend.input_sha256[role]
            and sha(root/'contract.json')==sha(backend.package/'contract.json')
            and read(root/'config.json')=={k:backend.cfg[k] for k in ('eda_env_script','ahb','apb')},
            'Changed grade provenance')
    raw = read(root/'grade/result.json')
    checked = pool.audit(root/'grade',backend.contract,read(backend.inputs[role]),h)
    confirm(raw,checked,(root/'grade/compile.log').read_text(errors='replace'),backend.cfg['toolchain'])
    result = dict(raw,package_manifest_sha256=backend.manifest_sha256,
                  input_sha256=backend.input_sha256[role],evidence_sha256=sha(folder/'evidence.tgz'),
                  audit=checked)
    require(result==read(folder/'result.json') and result['evaluation_role']==role
            and result['source_sha256']==h and raw['inputs']['environment_entry']
            ==backend.cfg['environment_entry_sha256'],'Changed receipt')
    return result
