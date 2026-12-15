"""Recreate visible repair materials or independently review an existing bounded trial."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from research import bridge_patch as patch
from research.cross_model_v1 import episode
from scripts.legacy_score_v1 import read, require, sha

PARENT = Path('experiments/batch-study-001/text-v1-stopped/r05-test_diagnostic/submission')
BASE = patch.BASE


def source():
    original = PARENT/'bridge.sv'
    prior = read(PARENT/'grade/result.json')
    plan = read(BASE/'sequence-plan.json')
    results = read(BASE/'sequence-observations.json')
    history = BASE/'registry/history.jsonl'
    row = json.loads(history.read_text().splitlines()[patch.START-1])
    witness = results['results'][str(patch.START)]
    require(results['inputs']==sha(BASE/'sequence-plan.json') and sha(history)==plan['history']
            and sha(original)==prior['source_sha256']==plan['sources'][str(patch.START)]==witness['source']
            and prior['reward']==row['reward']==0 and row['spec']==sha('tasks/axil_to_apb4_001/spec.md')
            and row['episode'].endswith(':'+PARENT.parent.name)
            and row['category']==prior['category']=='protocol_timing_error'
            and witness['first_violation']=='orphan_apb' and witness['transaction']==0 and witness['cycle']==12
            and original.read_text().count(patch.SITE)==1,'Unmatched historical parent')
    return original.read_bytes()


def write_inputs(folder):
    raw = source()
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'bridge.sv').write_bytes(raw)
    (folder/'spec.md').write_bytes(patch.SPEC.encode()+Path('tasks/axil_to_apb4_001/spec.md').read_bytes())


def verify():
    """Public evidence checks. These cannot substitute for access to raw VCS logs."""
    raw = source()
    record = read(BASE/'access-repair.json')
    require(record['builder']==sha(patch.__file__) and record['observer']==sha(patch.bridge_observer.__file__)
            and record['sources']['source']==sha256(raw).hexdigest() and record['sources']['task_id']==patch.TASK,
            'Unmatched repair')
    candidates = dict(patch.variants(raw))
    require(len(set(candidates.values()))==16 and candidates['0']==raw
            and set(candidates)==set(record['controls']),'Wrong edit space')
    archives=set()
    costs=Counter()
    def check(r,body,role):
        require(r['task']==patch.TASK and r['evaluation_role']==role
                and r['source_sha256']==sha256(body).hexdigest(),'Detached artifact')
        if body not in candidates.values():
            require(r['category']=='invalid_submission' and r['reward'] is None
                    and not r['verification_complete'] and 'pins' not in r,'Unbounded source')
            return
        pin=r['pins']
        require(pin['source']==r['source_sha256'] and pin['role']==role and pin['compile_exit']==0
                and pin['simulation_exit']==0 and pin['vcs']=='O-2018.09-SP2_Full64' and not pin.get('unresolved')
                and r['verification_complete'] and pin['archive'] not in archives,'Missing new functional execution')
        archives.add(pin['archive'])
        if pin['first_violation']:
            require(r['reward']==0 and r['category']=='protocol_timing_error' and pin['cycle']>0,
                    'Invalid negative')
        else:
            require(r['category']=='pass' and r['reward']==1 and pin['write_cross']==48
                    and pin['end']=='CAPTURE_DONE' and pin['stats']==dict(completions=100,retired=98)
                    and pin['cancellations']==list(patch.bridge_observer.CUTS.values()),'Missing positive')
        for key in ['compile_seconds','simulation_seconds']:
            costs[key]+=r[key]
    for label,body in candidates.items():
        check(record['controls'][label],body,'public')
    counts=Counter(r['pins']['first_violation'] or 'pass' for r in record['controls'].values())
    require(counts['pass']==1,'Unexpected number of passing edits')
    session=record['scripted']
    receipts=session['receipts']
    require(session['public']==['FAIL','INVALID','PASS'] and len(receipts)==5
            and session['final']==sha256(candidates['15']).hexdigest(),'Unexpected scripted flow')
    for r,body,role in zip(receipts,[raw,raw+b'\n']+[candidates['15']]*3,['public']*3+['terminal','heldout']):
        check(r,body,role)
    suites = [r['independent'] for r in receipts[-2:]]
    require(len(archives)==20 and suites[0]['suite']!=suites[1]['suite']
            and all(s['cases']==22 and s['cross']==576 and s['source']==session['final'] and s['checked']>0
                    for s in suites),'Unverified final handoff')
    return dict(counts=counts,builds=len(archives)+len(suites),model_starts=0,intervals=costs)


def recheck(grader, manifest, folder):
    """Trusted side only. Re-read every execution, including the five model-facing exchanges."""
    expected=read(BASE/'access-repair.json')
    require(sha(folder/'plan.json')==expected['plan'] and (folder/'material').is_dir(),'Missing plan')
    meta,files=patch.material(manifest,folder/'material')
    require(meta==expected['sources'] and source()==files['bridge.sv'].read_bytes(),'Changed material')
    for label,raw in patch.variants(source()):
        require(patch.replay(grader,folder/'controls'/label,'public',sha256(raw).hexdigest())==
                expected['controls'][label],'Control mismatch')
    dest=folder/'episode'
    proof=episode.review(dest,meta,files,grader,'deepseek',patch.replay)
    receipts=[read(dest/n/'result.json') for n in
              ('session/public-03','session/public-05','session/public-07','session/terminal','reserved')]
    require(proof['submitted'] and proof['reward']==1 and proof['source']==expected['scripted']['final']
            and proof['actions']==expected['scripted']['actions'] and proof['server_models']==['fixture']
            and receipts==expected['scripted']['receipts'],'Scripted handoff mismatch')
    return verify()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--material',type=Path)
    args=cli.parse_args()
    if args.material:
        write_inputs(args.material)
    else:
        print(json.dumps(verify(),indent=2))
