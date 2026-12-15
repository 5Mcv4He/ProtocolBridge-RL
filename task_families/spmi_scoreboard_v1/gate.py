"""Measure whole-scoreboard controls, including unknown bytes and repeated writes."""
from hashlib import sha256
from pathlib import Path
from environment.ahb_admission_v1 import write_new
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha
from task_families.serial_assertions_v1.captures import ROLES, token
from verification_resources.spmi_capture_v1.readback import acquire
from .bank import Grader, GOAL, dependencies, replay, DIR

CAPTURE = HOME/'readback.json'
PLAN = HOME/'scoreboard-plan.json'
RECEIPT = HOME/'scoreboard.json'


def capture(workspace):
    origin = HOME/'readback-plan.json'
    plan = read(origin)
    seeds = read(workspace/'wire-seeds.json')
    require(plan['seeds']==sha(workspace/'wire-seeds.json') and len(set(seeds.values()))==3
            and plan['window']==sha(HOME/'window.json')
            and all(sha(ROOT/n)==h for n,h in plan['sources'].items()), 'Different captures')
    bank, receipts = {}, {}
    for role in ROLES:
        folder = workspace/('wire-'+role)
        require(read(folder/'evidence/config.json')['seed']==seeds[role],'Unplanned sampling')
        bank[role],receipts[role] = acquire(folder)
    return bank,dict(plan=sha(origin),campaigns=receipts,bank=token(bank),sources=dependencies())


def controls():
    slot = '{target, base_addr + offset}'
    alarm = 'reading && known && observed != expected'
    for label,role,key,expr,result in [
        ('reference','public',slot,alarm,'pass'),
        ('reversed','terminal','{target, offset + base_addr}','known && expected != observed && reading','pass'),
        ('alias','terminal',"{4'h0, base_addr + offset}",alarm,'slot_errors'),
        ('base','public','{target, base_addr}',alarm,'slot_errors'),
        ('offset','terminal','{target, offset}',alarm,'slot_errors'),
        ('unknown','terminal',slot,'reading && observed != expected','false_alarms'),
        ('rewrite','public',slot,'known && observed != expected','false_alarms'),
        ('constant','public',slot,"1'b1",'false_alarms'),
        ('silent','terminal',slot,"1'b0",'missed'),
        ('heldout','heldout',slot,alarm,'pass'),
        ('injection','terminal',slot,alarm+'; endmodule','invalid')]:
        yield label,role,f'assign slot = {key};\nassign alarm = {expr};\n'.encode(),result


def plan(config_hash):
    origin = read(CAPTURE)
    require(origin['sources']==dependencies() and origin['plan']==sha(HOME/'readback-plan.json'),
            'Capture version mismatch')
    return dict(capture=sha(CAPTURE),config=config_hash,gate=sha(__file__),
                expected=[dict(control=k,role=r,source=sha256(b).hexdigest(),target=t) for k,r,b,t in controls()],
                scope='One build and simulation per valid source. Stop on missing activity, incorrect rejection '
                      'or unexpected success. Held-out legal check for runner health only.')


def qualify(z, jobs):
    require(z==plan(z['config']) and len(jobs)==len(z['expected']), 'Incomplete readback control set')
    seen = set()
    for j,exp in zip(jobs,z['expected']):
        target = exp['target']
        require(j['source_sha256']==exp['source'] and j['evaluation_role']==exp['role'] and j['goal']==GOAL,
                'Unmatched checker')
        if target=='invalid':
            require(not j['verification_complete'] and j['reward'] is None and j['category']=='invalid_submission',
                    'Code injection accepted')
            continue
        receipt = read(CAPTURE)['campaigns'][exp['role']]
        require(j['verification_complete'] and j['compile_exit']==j['simulation_exit']==0
                and j['archive'] not in seen and j['capture']==receipt['archive']
                and j['checked']==receipt['written']+2*(receipt['unknown']+receipt['known'])
                and j['corruptions']==j['known_good_reads']==receipt['known']
                and j['unknown_reads']==2*receipt['unknown'] and j['rewrites']==receipt['overwrites']
                and j['reward']==int(target=='pass') and
                (not any(j[n] for n in ('slot_errors','known_errors','false_alarms','missed'))
                 if target=='pass' else j[target]>0), 'Missing control effect for '+exp['control'])
        seen.add(j['archive'])


def execute(workspace,config,before):
    bank,receipts = capture(workspace)
    path = workspace/'readback-private.json'
    for f,value in [(path,bank),(CAPTURE,receipts)]:
        if not f.exists():
            write_new(f,value)
        require(token(read(f))==token(value),'Changed acquisition')
    z = plan(sha(config))
    if not PLAN.exists():
        write_new(PLAN,z)
    require(z==read(PLAN),'Changed plan')
    grader = Grader(config,bank,receipts['campaigns'])
    out = workspace/'scoreboard'
    out.mkdir(exist_ok=True)
    jobs = []
    for label,role,raw,target in controls():
        file = out/(label+'.sv')
        if not file.exists():
            file.write_bytes(raw)
        require(file.read_bytes()==raw, 'Control drift')
        if not (out/label).exists():
            before()
            grader.grade(file,out/label,role)
        row = replay(grader,out/label,role,sha(file))
        require(row['reward']==(None if target=='invalid' else int(target=='pass'))
                and (target in ('pass','invalid') or row[target]>0), 'Incorrect outcome for '+label)
        jobs.append(row)
    qualify(z,jobs)
    receipt = dict(plan=sha(PLAN),jobs=jobs)
    if not RECEIPT.exists():
        write_new(RECEIPT,receipt)
    require(receipt==read(RECEIPT),'Changed evidence')
