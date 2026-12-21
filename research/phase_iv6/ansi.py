"""Review compile-only single-target AHB receipts without inventing a simulation banner."""
import re

from environment import task_pool_v13 as original
from .coverage import require


def compiler(log,declared):
    banners = re.findall(r'^\s*Version\s+(\S+)\s+--',log,re.M)
    require(len(banners)==1 and re.sub('_Full64$','',banners[0])==declared['vcs'],
            'Missing or ambiguous compiler identity')


def review(previous,backend,folder,role,source):
    read,sha = original.read,original.sha
    r = read(folder/'result.json')
    if r['category']!='compile_error' or not hasattr(backend,'contract'):
        return previous(backend,folder,role,source)
    evidence = folder/'evidence'
    if not (evidence/'request.json').is_file() or read(evidence/'request.json')['module']!=original.MODULE:
        return previous(backend,folder,role,source)
    backend.check()
    request = read(evidence/'request.json')
    job = read(folder/'job.json')
    require(sha(folder/'candidate.sv')==source and
            original.consumer.source_policy((folder/'candidate.sv').read_text()) is None and
            original.archive_check(folder)=={str(p.relative_to(evidence)) for p in evidence.rglob('*') if p.is_file()}
            and job['status']=='finished' and job['exit_code']==0
            and request==read(folder/'deployment.json')['request']
            and request['identity']==backend.identity(role,source)
            and all(request['files'][k]==backend.sources[k] for k in original.EXECUTION_FILES+original.EXTRA)
            and all(sha(evidence/n)==request['files'][n] for n in
                    ('config.json','input.json','candidate.sv','contract.json'))
            and sha(evidence/'candidate.sv')==source and sha(evidence/'input.json')==backend.input_sha256[role]
            and sha(evidence/'contract.json')==sha(backend.package/'contract.json')
            and read(evidence/'config.json')=={k:backend.cfg[k] for k in ('eda_env_script','ahb','apb')},
            'Invalid compile-only deployment')
    grade = evidence/'grade'
    raw = read(grade/'result.json')
    checked = original.audit(grade,backend.contract,read(backend.inputs[role]),source)
    compiler((grade/'compile.log').read_text(errors='replace'),backend.cfg['toolchain'])
    require(raw['compile']['exit_code']!=0 and not raw['runs'] and not raw.get('binary_sha256')
            and not list(grade.glob('sim*.log'))
            and checked==dict(status='audited',reward=0,category='compile_error',actual_simulations=0,toolchain=None)
            and raw['inputs']['environment_entry']==backend.cfg['environment_entry_sha256']
            and r['evaluation_role']==role and r['source_sha256']==source
            and r==dict(raw,package_manifest_sha256=backend.manifest_sha256,
                        input_sha256=backend.input_sha256[role],evidence_sha256=sha(folder/'evidence.tgz'),
                        audit=checked),'Inconsistent compile-only evidence')
    return r
