"""Derive a restricted repair from an interrupted proposal without changing its reward."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, sha, require, dump
from research.cross_model_v1.episode import save
from task_families.ahb_to_apb_v1 import generate

KEY = 'deepseek-56a45fe9630bc6a336f0-02'
DIGEST = '7b27b0580ec9b507178379bdbf0dbbd39bf35de080c47346b27825d2be22df84'
BENCH = Path(__file__).with_suffix('.sv')
CONTRACT = dict(task_id='a2p_r2_carry_small_lanes_v1',base=0x3ffc,size=60,
                transfer_bytes=[1,2,4],delivery='rtl_implementation')
SITES = {
    'reset': ('state <= ST_IDLE;', 'state <= ST_WRITE;'),
    'stall': ('state == ST_WRITE', 'state == ST_SETUP', 'state == ST_ACCESS',
              'state == ST_SETUP || state == ST_ACCESS'),
    'address': ("{lat_addr[31:2], 2'b00}", "lat_addr - 32'h0000_3ffc", "lat_addr & 32'h3f"),
}
ROLES = ('public', 'terminal', 'heldout')
OBSERVATIONS = set("""pass reset_output unexpected_setup no_accept bad_setup early_response
                   bad_access reissue local_address payload late_response response missing_completion""".split())
TASK = dict(task_id='ahb_first_transfer_repair_v1', deliverable='bridge.sv', public_tests=3)


def schedule(role):
    require(role in ROLES, 'Wrong role')
    return set(product(range(3), (1,3,5) if role=='heldout' else (0,1,7),
                       (0,1,14) if role=='public' else range(15), (0,1)))


def parent(root):
    record = read(root/'interruptions'/(KEY+'.json'))
    edit, = [r for r in record['trace'] if r['executed'] and r['action']['tool']=='edit']
    text = edit['action']['content']
    require(record['trial']==KEY and record['task']['task_id']==CONTRACT['task_id']
            and record['reward'] is None and record['category']=='test_timeout' and not record['submitted']
            and sha256(text.encode()).hexdigest()==record['candidate']==DIGEST
            and record['trace'][-1]['observation']['source_sha256']==DIGEST, 'Wrong proposal')
    return text


def render(text, choices):
    require(sha256(text.encode()).hexdigest()==DIGEST and set(choices)==set(SITES)
            and all(type(i) is int and 0<=i<len(SITES[k]) for k,i in choices.items()),'Invalid repair')
    for name,options in SITES.items():
        old, new = options[0], options[choices[name]]
        if name=='stall':
            old,new = [f"if ({value}) begin\n      hreadyout = 1'b0;" for value in (old,new)]
        require(text.count(old)==(2 if name=='address' else 1), 'Unexpected mutation site')
        text = text.replace(old,new)
    return text


def cases(log, role):
    expected = schedule(role)
    rows = {}
    for line in log.splitlines():
        if not line.startswith('CASE '):
            continue
        fields = line.split()
        require(len(fields)==6,'Malformed observation')
        key = tuple(map(int,fields[1:5]))
        require(key in expected and key not in rows and fields[5] in OBSERVATIONS,'Bad observation')
        rows[key]=fields[5]
    require(set(rows)==expected and log.splitlines().count('COMPLETE')==1
            and 'FATAL:' not in log and 'ERROR:' not in log, 'Incomplete execution')
    return rows


def exercise(text, compiler, runtime, role):
    with TemporaryDirectory() as d:
        rtl=Path(d)/'bridge.sv'
        rtl.write_text(text)
        subprocess.run([*compiler,'-g2012','-s','first_transfer','-o','sim',BENCH.resolve(),rtl],
                       cwd=d,timeout=30,check=True,capture_output=True)
        log=subprocess.run([*runtime,'sim',f'+mode={ROLES.index(role)}'],cwd=d,timeout=10,check=True,text=True,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT).stdout
        rows=cases(log,role)
        evidence = '\n'.join(line for line in log.splitlines() if line.startswith('CASE '))
        return dict(source=sha(rtl), evidence_sha256=sha256(evidence.encode()).hexdigest(), outcomes=Counter(rows.values()),
                    by_gap={str(gap):Counter(v for k,v in rows.items() if k[0]==gap) for gap in range(3)})


def variants(text):
    for indices in product(*(range(len(options)) for options in SITES.values())):
        edit = dict(zip(SITES, indices))
        yield edit, render(text, edit)


def material(root, out):
    out.mkdir()
    text = parent(root)
    (out/'bridge.sv').write_text(text)
    choices = '\n'.join(f'* {name} — '+', '.join(f"`{v}`" for v in options)
                        for name, options in SITES.items())
    (out/'spec.md').write_text("""# Repair the first transfer after reset

Edit bridge.sv only. Replace each first expression below with one option on
the same line, literally. The stall expression is the if condition that
drives hreadyout low in ST_WRITE. Apply the address choice at both PADDR
assignments. Keep every other byte unchanged.

"""+choices+"""

Only the first aligned 32-bit NONSEQ after reset is in scope. Keep APB idle
and HREADYOUT high in reset. After 0–2 idle cycles accept the request within
three rising edges. Issue exactly one APB Setup, then Access until PREADY,
without early AHB completion. Translate 0x3ffc through 0x4037 to byte offsets
from 0x3ffc. Preserve direction and write data from the data phase throughout
Setup and Access. Drive all strobes on writes and none on reads. Complete
without error within 32 cycles of acceptance and return the sampled read
word. No reissue during the next three cycles. Waits range from 0 to 7.
No narrow, out-of-window, slave-error or back-to-back traffic is assessed.
""")
    return dict(task=TASK, visible={f:sha(out/f) for f in ('spec.md','bridge.sv')})


class Grader:
    def __init__(self, root, compiler, runtime):
        self.compiler, self.runtime = compiler, runtime
        self.allowed = {src.encode():src for _,src in variants(parent(root))}
        require(len(self.allowed)==24, 'Duplicate edits')

    def grade(self, src, out, role):
        require(role in ROLES, 'Wrong role')
        data = src.read_bytes()
        h = sha256(data).hexdigest()
        result = dict(source_sha256=h, evaluation_role=role, category='invalid_submission',
                      verification_complete=False, reward=None)
        if data in self.allowed:
            record = exercise(self.allowed[data], self.compiler, self.runtime, role)
            require(record['source']==h, 'Wrong simulation input')
            count = len(schedule(role))
            ok = record['outcomes']=={'pass':count}
            result.update(record, verification_complete=True, checked=count, reward=int(ok),
                          category='pass' if ok else 'transaction_mismatch')
        require(sha(src)==h, 'Changed during grading')
        out.mkdir()
        save(out/'result.json', result)
        return result


def study(root, compiler, runtime):
    text = parent(root)
    with TemporaryDirectory() as temp:
        starter = material(root, Path(temp)/'starter')
    groups = {}
    for role in ROLES:
        controls = {name:exercise(generate.reference(CONTRACT,alt), compiler,runtime,role)
                    for name,alt in [('standard',False),('alternate',True)]}
        rows = [dict(edit=edit, **exercise(src,compiler,runtime,role)) for edit,src in variants(text)]
        groups[role] = dict(controls=controls, rows=rows)
    return dict(schema='ahb-first-transfer-v1', trial=KEY, parent=sha(root/'interruptions'/(KEY+'.json')),
                producer=sha(__file__), bench=sha(BENCH), materials=starter, groups=groups,
                model_starts=0, reward=None)


def verify(root, data):
    text = parent(root)
    require(data['trial']==KEY and data['parent']==sha(root/'interruptions'/(KEY+'.json'))
            and data['producer']==sha(__file__) and data['bench']==sha(BENCH)
            and data['reward'] is None and data['model_starts']==0 and set(data['groups'])==set(ROLES),
            'Wrong evidence or scope')
    with TemporaryDirectory() as temp:
        require(material(root,Path(temp)/'starter')==data['materials'], 'Changed material')
    for role, group in data['groups'].items():
        n = len(schedule(role))
        controls, rows = group['controls'], group['rows']
        expected = [(edit,sha256(src.encode()).hexdigest()) for edit,src in variants(text)]
        require([(r['edit'],r['source']) for r in rows]==expected and set(controls)=={'standard','alternate'},
                'Wrong variants')
        for name in controls:
            ref = generate.reference(CONTRACT,name=='alternate')
            require(controls[name]['source']==sha256(ref.encode()).hexdigest()
                    and controls[name]['outcomes']=={'pass':n}, 'Rejected reference')
        all_runs = rows+list(controls.values())
        require(len({r['source'] for r in all_runs})==26, 'Repeated source')
        for run in all_runs:
            gaps = run['by_gap']
            require(set(gaps)=={'0','1','2'} and all(sum(g.values())==n//3 and
                    set(g)<=OBSERVATIONS and all(type(x) is int and x>0 for x in g.values())
                    for g in gaps.values()) and sum((Counter(g) for g in gaps.values()), Counter())
                    ==run['outcomes'], 'Lost cases')
        require(rows[0]['source']==DIGEST and rows[0]['by_gap']=={
            '0':{'late_response':n//3},'1':{'no_accept':n//3},'2':{'no_accept':n//3}},
            'Parent failure changed')
        require([r['edit'] for r in rows if r['outcomes']=={'pass':n}]
                ==[dict(reset=1,stall=3,address=1)], 'Changed repair solution')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,default=HOME/'paired-study')
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--material',type=Path)
    args = parser.parse_args()
    path = args.directory/'first-transfer.json'
    if args.material:
        print(material(args.directory,args.material))
    else:
        report = study(args.directory,['iverilog'],['vvp']) if args.simulate else read(path)
        verify(args.directory,report)
        if args.simulate:
            dump(path,report)
        print({role:group['rows'][0]['by_gap'] for role,group in report['groups'].items()})
