"""Deterministic, stratified differential checks over revalidated terminal artifacts."""
from collections import defaultdict
from hashlib import sha256

from research.phase_iii.challenges import observation
from research.phase_ii import challenge
from research.phase_iv import boundary, page_path
from task_families.burst_audit import score, verify as burst
from task_families.scan_shadow import steps, verify as scan
from task_families.stereo_ingress import check as stereo
from task_families.pin_atpg import verify as pin
from verification_components.rtl_interface_v1.ports import strip_comments
from .coverage import require


def select(rows, per_stratum=2):
    """Select distinct submitted bytes inside each family and outcome, irrespective of length."""
    groups = defaultdict(list)
    for r in rows:
        if r['reward'] in (0,1) and r['category']!='compile_error':
            groups[r['family'],r['reward']].append(r)
    for key, group in sorted(groups.items()):
        seen = set()
        def rank(r):
            return sha256(('check-46:'+r['trial']).encode()).digest()
        for r in sorted(group,key=rank):
            if r['source'] not in seen and len(seen)<per_stratum:
                seen.add(r['source'])
                yield r


def reconstruct(family, grader, src, result):
    """Return only the authorized compiled artifact and its benchmark stimulus."""
    require(result['source_sha256']==challenge.fingerprint(src) and
            result['evaluation_role']=='terminal','Wrong input or verification role')
    p = grader.c
    if family=='pin_atpg':
        rows = pin.parse(p,src)
        what,wrong,mask = pin.evaluate(p,rows)
        require((wrong,mask,what)==(result['failed_patterns'],result['detected'],result['category'])
                and int(what=='pass')==result['reward'],'Fault coverage mismatch')
        return pin.bench(p,rows,'terminal'),pin.module(p)
    if family=='stereo_mailbox':
        return stereo.material(p,'terminal'),stereo.circuit(stereo.parse(src.encode()))
    check, engine = {'scan_shadow':(scan.policy,steps),
                     'display_boundary':(boundary.Grader.policy,boundary.Grader.steps),
                     'page_acyclic':(page_path.Grader.policy,page_path.Grader.steps),
                     'burst_audit':(burst.policy,score)}[family]
    require(not check(src), 'Rejected RTL')
    return engine.material(p,'terminal'),strip_comments(src)


def confirm(prefix, family, grader, src, result):
    mat, program = reconstruct(family,grader,src,result)
    pattern = family=='pin_atpg'
    for k,raw in [('implementation' if pattern else 'emitted',program),
                  ('inputs' if pattern else 'vectors',mat[1]),('bench',mat[0])]:
        require(challenge.fingerprint(raw)==result[k],'Compiled inputs changed')
    obs = observation(challenge.simulate(prefix,mat,program))
    require(obs==observation(result['observation']) and
            obs['status']==('pass' if pattern or result['reward']==1 else 'counterexample'),
            'Open simulation disagrees with receipt')
    return mat,program
