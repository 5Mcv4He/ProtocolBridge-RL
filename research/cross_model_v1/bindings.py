"""Trusted operator bindings for package, finite and activity trials."""
from pathlib import Path

from environment import task_pool_v13
from environment.artifact_task.dispatch_v12 import graders
from environment.artifact_task.session_v6 import project_measurement
from environment.task_pool_v13 import replay_grade
from scripts.material_grade_audit_v3 import audit_grade
from scripts.composed_grade_audit import audit
from verification_components.ahb_source_v2 import source_policy as single_policy
from task_families.ahb_router_v1.policy import source_policy as routed_policy
from research.evaluation_inventory import finite
from .episode import read,sha
from .registry import generated,visible
from .transport import require
from .material import REGISTER,SINGLE,ROUTED,ROUTER,COMPOSED,bind_material


def review_material(row,b,frozen,d,role,source):
    r = read(d/'result.json')
    profile = row['runner']
    require(r['source_sha256']==source and b.input_sha256==frozen['input_sha256'],'Candidate or inputs changed')
    b.check()
    if profile in (ROUTER,COMPOSED):
        adapter = read(d/'adapter-provenance.json')
        require(adapter['evaluation_role']==role and adapter['input_seed']==b.seeds[role]
                and adapter['package_manifest_sha256']==b.manifest_sha256
                and adapter['frozen_input_sha256']==b.input_sha256[role],'Capsule role mismatch')
        if profile==COMPOSED:
            audit(b.package,d,b.config,read(b.inputs[role]),role,source)
        else:
            require(r['public']==(role=='public'),'Wrong router role')
            if r['category']!='invalid_submission':
                from .router_audit import review
                review(b,d,role,source)
            else:
                require(r['reward'] is None and not (d/'runtime.json').exists(),'Invalid router ran')
        return dict(r,**adapter)
    require(sha(d/'candidate.sv')==source and r['evaluation_role']==role,'Role mismatch')
    if profile==REGISTER:
        audit_grade(d,b.package,frozen,role,'apb_register_v3',b.config)
    elif r['category']=='invalid_submission':
        try:
            sv = (d/'candidate.sv').read_text()
            reason = single_policy(sv) if profile==SINGLE else routed_policy(sv,b.contract)
        except UnicodeDecodeError:
            reason = 'invalid_encoding'
        require(reason and reason==r['reason'] and r['reward'] is None
                and not (d/'deployment.json').exists(),'Incorrect rejection')
    elif profile==SINGLE:
        require(replay_grade(d,b,role)==r,'Bad ANSI receipt')
    elif profile==ROUTED:
        require(r==dict(read(d/'evidence/grade/result.json'),audit=b.replay(d,role),
                        package_manifest_sha256=b.manifest_sha256,
                        input_sha256=b.input_sha256[role],evidence_sha256=sha(d/'evidence.tgz')),
                'Changed routed evidence')
    else:
        raise ValueError('Unsupported grade adapter')
    return r


def rtl_binding(row, checked, frozen):
    source, = [q for q in checked['tasks'] if q['task_id']==row['task_id']]
    require(generated(source).items()<=row.items(),'Stale RTL admission')
    backend = bind_material(source,frozen)
    def replay(b,path,role,h):
        return review_material(source,b,frozen,path,role,h)
    files = {'spec.md':backend.taskdir/'spec.md',row['file']:backend.taskdir/'workspace'/row['file']}
    meta = dict(task_id=row['task_id'],deliverable=row['file'],profile='package',public_tests=2)
    return meta,files,backend,replay


class Finite:
    """Run the registered independent anchor, preserving its original evaluation role."""
    def __init__(self,key):
        self.key = key
        self.main,self.anchor = graders(key)

    def grade(self,src,dest,role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        result = self.anchor(src,dest) if role=='heldout' else self.main(src,dest,role)
        require(result==self.replay(dest,role,sha(src)),'Finite result differs from recorded verdict')
        return result

    def replay(self,dest,role,h):
        # Evidence identity only. Not a fresh simulation nor a reimplementation of the oracle.
        r = read(dest/'result.json')
        require(r.get('task_id')==self.key and r['source_sha256']==h,'Finite grade unbound')
        if 'phase' in r:
            require(r['phase']==('evaluation' if role=='heldout' else role),'Changed finite phase')
        if 'resource_measurement' in r:
            project_measurement(r['resource_measurement'])
        return r


def finite_binding(row):
    key = row['task_id']
    source, = [e for e in finite() if e['task_id']==key]
    require(sha(source['quality_evidence'])==row['gate'] and source['effective_verifier']==row['verifier']
            and visible(Path('tasks')/key,source['deliverable']).items()<=row.items(),'Changed finite task')
    files = {'spec.md':Path(source['spec']),row['file']:Path(source['initial_artifact'])}
    meta = dict(task_id=key,deliverable=row['file'],profile='finite')
    return meta,files,Finite(key),Finite.replay


def select(row,configs,checked):
    if row['kind']=='finite':
        return finite_binding(row)
    if row['kind']=='generated':
        return rtl_binding(row,checked,configs['roles'][row['task_id']])
    from .campaign import resolve
    return resolve(row,configs['activities'][row['task_id']])


def qualify(configs):
    return task_pool_v13.query(Path(configs['index']),read(Path(configs['profiles'])))
