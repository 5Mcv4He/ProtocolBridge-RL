"""Replay post-sampling industrial receipts without starting tools or invoking a model."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from task_families.bridge_sites_v2 import task as ending
from task_families.fifo_identity_v1 import gate as change, task as identity, acceptance as edits
from task_families.fifo_subset_v1 import scope_v2 as subset, acceptance as deletions
from task_families.io_patch_v1 import task as timing, acceptance as delta, patch
from task_families.swd_turnaround_v1 import gate as swd, task as prop, acceptance as assertion
from task_families.diagnostics_v3.pool import ROOT, read, require, sha

HOME = patch.HOME


def receipt(path,actual):
    require(read(path)==actual,'Receipt mismatch: '+path.name)
    return sha(path)


def native(folder,sdk,replay):
    require(read(folder.parent/'installed-source-hashes.json')==[
        sha(ROOT/'environment/native_tools'/name)
        for name in ('worker_v3.py','tools_v3.mjs','launch_v3.sh')],'Worker sources differ')
    row = replay()
    require(row['model_inference_requests']==row['observations_exposed_to_model']==0 and
            row['accepted'] and row['submitted'],'Expected SDK-only evidence')
    return receipt(sdk,row)


def artifact(folder,sdk,worker,g):
    with TemporaryDirectory() as temp:
        calls = worker.prepare(Path(temp))['mechanism_calls']
        return native(folder,sdk,lambda:worker.verify(folder,calls,g))


def timing_controls(root):
    config = read(root/'I/av4-i-00.json')['config']
    result = dict(gate=receipt(patch.PROOF,patch.execute(config,root/'patch')))
    for eid,_,_ in patch.origins():
        timing.eligible(eid)
        g = patch.Grader(config,eid)
        folder = root/('patchsdk-'+eid[-2:])/('patch'+eid[-2:])
        result[eid] = artifact(folder,timing.SDK/(eid+'.json'),delta.engine(eid),g)
    return result


def change_control(root):
    key = read(identity.GATE)['episode']
    orig = read(root/'D'/(key+'.json'))
    config,sel = orig['config'],orig['selector_file']
    from task_families.fifo_identity_v1 import exhaust
    z,_,_,_,rows = identity.parent(key)
    g = identity.Repair(z,rows,config,read(sel)['bit'])
    folder = root/'id-sdk'/('seq'+key.replace('-',''))
    return dict(scan=receipt(exhaust.REPORT,exhaust.run(config,root/'identity')),
                gate=receipt(identity.RECEIPT,change.execute(config,sel,root/'id-control')),
                sdk=native(folder,identity.SDK,lambda:edits.verify(folder,key,g)))


def subset_controls(root):
    orig = read(root.parent/'activity-v3/D'/(subset.sweep.EID+'.json'))
    cfg,sel = orig['config'],orig['selector_file']
    for k,roles in read(subset.PROOF)['scope'].items():
        for role in roles:
            require((root/'scope-v2'/k/role/'result.json').is_file(),'Missing local scope audit')
    result = dict(scan=receipt(subset.sweep.PROOF,subset.sweep.execute(cfg,root/'masks')),
                  gate=receipt(subset.PROOF,subset.execute(cfg,sel,root/'subset')))
    for goal in subset.GOALS:
        subset.eligible(goal)
        z,_,_,_,rows = subset.parent(goal)
        g = subset.Reduction(goal,z,rows,cfg,read(sel)['bit'])
        folder = root/'subset-sdk'/('seq'+goal)
        result[goal] = native(folder,subset.SDK/(goal+'.json'),lambda:deletions.verify(folder,goal,g))
    return result


def direction(root):
    config = read(root/'B/av4-b-00.json')['legacy_config']
    tr = read(root/'I/av4-i-00.json')['config']
    sel = root/'swd-stratified.json'
    info,_ = swd.capture.execute(config,tr,root/'swd')
    gate = swd.execute(tr,root/'swd',sel,root/'swd-gate')
    g = prop.Grader(tr,root/'swd',sel)
    prop.eligible()
    return dict(capture=receipt(swd.capture.PROOF,info), gate=receipt(swd.PROOF,gate),
                sdk=artifact(root/'sdk-swd-oe/swdturn',prop.SDK,assertion,g))


def formats(root):
    config = read(root/'B/av4-b-00.json')['config']
    design = read(ending.PLAN)
    selectors = {}
    result = {}
    for key in ending.KEYS:
        ending.eligible(key)
        sample = design['controls'][key]
        old = read(root/'B'/(sample['trial']+'.json'))
        selectors[key] = old['selector_file']
        original = ending.old.bind(old)
        require(original.key==key,'Wrong historical origin')
        g = ending.engine.Grader(key,old['snapshot'],config,old['legacy_config'],original.selector)
        folder = root/('format-sdk-'+key)/('lf'+key)
        sdk = native(folder,ending.SDK/(key+'.json'),
                     lambda:ending.worker.verify(folder,ending.worker.script(key),g))
        job = ending.replay(g,root/'format'/key/'terminal','terminal',sample['h'])
        proof = dict(plan=sha(ending.PLAN),key=key,job=job)
        result[key] = dict(terminal=receipt(ending.FULL/(key+'.json'),proof),sdk=sdk)
    result['pins'] = receipt(ending.PIN,ending.probe.execute(config,selectors,root/'newline'))
    return result


GROUPS = dict(patch=timing_controls,identity=change_control,subset=subset_controls,
              direction=direction,formats=formats)


def audit(root,groups):
    require(sha(root/'window.json')==sha(HOME/'window.json') and len(set(groups))==len(groups),
            'Unmatched study or repeated group')
    return dict(source=sha(__file__),new_jobs=0,model_starts=0,
                verified={name:GROUPS[name](root) for name in groups})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('groups',nargs='*')
    args = parser.parse_args()
    print(json.dumps(audit(args.private.resolve(),args.groups or list(GROUPS)),indent=2))
