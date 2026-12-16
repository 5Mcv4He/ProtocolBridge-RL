"""Read queue lifecycle repair. Only four typed decisions enter the archived RTL."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research import cross_model_queue as q

SOURCE = Path('experiments/task003-v1/repair/r03-test_diagnostic/submission/bridge.sv')
MOVES = ('select_with_write', 'select_alone', 'retire', 'balance_simultaneous')
SCHEDULES = (8, 9, 10, 11)
OUTPUT = q.HOME/'paired-study/read-credit.json'
START = dict(zip(MOVES, (True, True, False, False)))
SPEC = """Repair the two-entry read queue in the supplied bridge. A read keeps
its slot from an AR handshake until the corresponding R handshake. Responses
may stall. Preserve FIFO ordering, including late arrival of the next address,
simultaneous AR acceptance and R retirement, and the case where a complete
write is also waiting when the arbiter chooses the read. Reset cancels both slots.
Do not change arbitration, bus timing or write handling. Deliver credit.json
with exactly four Boolean fields. select_with_write and select_alone toggle
ar_head on read selection with and without an eligible write respectively.
retire toggles it when the read response is consumed. balance_simultaneous
retains the count when accepting and retiring together. If false, retirement
overrides the increment. All other updates remain as supplied.
Only the read-credit slice of the bridge is under repair.
"""


def render(patch):
    q.require(type(patch) is dict and set(patch)==set(MOVES)
              and all(type(v) is bool for v in patch.values()), 'Invalid credit choices')
    original = SOURCE.read_bytes()
    q.require(sha256(original).hexdigest()==q.PARENT, 'Changed predecessor')
    move = 'ar_head   <= ~ar_head;'
    pop = "ar_count <= ar_count - 2'd1;"
    prefix, middle, suffix = original.decode().split(move)
    update = ("ar_count <= (s_arvalid && s_arready) ? ar_count : ar_count - 2'd1;"
              if patch['balance_simultaneous'] else pop)
    return (prefix + move*patch['select_with_write'] + middle + move*patch['select_alone']
            + suffix.replace(pop, update + (' '+move)*patch['retire'])).encode()


def decode(raw):
    def unique(pairs):
        q.require(len(pairs)==len(dict(pairs)), 'Duplicate decision')
        return dict(pairs)
    q.require(type(raw) is bytes and len(raw)<=512, 'Invalid file')
    return render(json.loads(raw.decode(),object_pairs_hook=unique))


def bench():
    trigger = 'if(variant>=8 && epoch<3 && age<68)begin'
    src = q.BENCH.read_text()
    q.require(src.count(trigger)==1,'Unexpected fixture')
    return src.replace(trigger,trigger+"""
          // First read wins a real tie. Its successor arrives while R stalls.
          if (variant>=10 && epoch==1 && age==3) begin
            s_awvalid=1; s_wvalid=1;
          end
    """).encode()


def evaluate(raw, compiler=('iverilog',), runtime=('vvp',)):
    source = decode(raw)
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'bridge.sv').write_bytes(source)
        (Path(tmp)/'tb.sv').write_bytes(bench())
        subprocess.run([*compiler,'-g2012','-s','tb','-o','sim','bridge.sv','tb.sv'],
                       cwd=tmp,check=True,capture_output=True,timeout=20)
        rows = []
        for v in SCHEDULES:
            text = subprocess.run([*runtime,'sim',f'+variant={v}'],cwd=tmp,check=True,
                                  text=True,capture_output=True,timeout=15).stdout
            obs = q.observe(text)
            rows.append(obs)
    return dict(file=sha256(raw).hexdigest(), source=sha256(source).hexdigest(), runs=rows,
                binding=bind(raw,rows))


def bind(raw,rows):
    payload = json.dumps(rows,sort_keys=True,separators=(',',':')).encode()
    return sha256(raw+b'\0'+decode(raw)+b'\0'+bench()+payload).hexdigest()


def choices():
    for values in product((False,True),repeat=len(MOVES)):
        yield ''.join(str(int(v)) for v in values), json.dumps(dict(zip(MOVES,values))).encode()


def metadata():
    return dict(schema='queue-read-credit-lab-v1', parent=q.PARENT, adapter=q.sha(__file__),
                observer=q.sha(q.__file__), bench=sha256(bench()).hexdigest(),
                schedules=list(SCHEDULES), moves=list(MOVES), model_starts=0, new_rewards=0)


def build(*tools):
    return dict(**metadata(), records={k:evaluate(raw,*tools) for k,raw in choices()})


def verify(report):
    q.require(report==dict(**metadata(),records=report['records']), 'Changed scope')
    records = report['records']
    q.require(set(records)==dict(choices()).keys() and render(START)==SOURCE.read_bytes(),
              'Changed panel')
    for k, raw in choices():
        row = records[k]
        expected = sha256(decode(raw)).hexdigest()
        q.require(row['file']==sha256(raw).hexdigest() and row['source']==expected
                  and row['binding']==bind(raw,row['runs']) and len(row['runs'])==len(SCHEDULES), 'Unbound execution')
        for v,r in zip(SCHEDULES,row['runs']):
            q.require(r['first'] in ('phase','read_address',None), 'Unexpected failure')
            if not r['first']:
                q.require(r['edge']==1103 and (v==9 or r['observed'].get('late_ar',0)>0) and all(r['observed'][f]>0 for f in
                         ('tie_read','same_edge_ar','read_error','response_stall')),
                         'Incomplete exercise')
    ok = [k for k,row in records.items() if not any(r['first'] for r in row['runs'])]
    q.require(ok==['0011'], 'Changed solutions')
    return dict(compiles=len(records), simulations=len(records)*len(SCHEDULES), solutions=len(ok))


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    args = parser.parse_args()
    panel = q.read(OUTPUT)
    if args.simulate:
        q.require(build()==panel,'Simulation differs from archived panel')
    print(verify(panel))
