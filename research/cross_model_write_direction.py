"""Does changing HWRITE in the following IDLE reveal a data-phase error?"""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research import cross_model_first_transfer as first
from research.cross_model_ready import ROOT, read, sha, require

TRIAL = 'qwen-7bd8a82145a8ce69098b-03'
SOURCE = '9900af9570b1e51587978cfe3a62ae1beea2b48703f3b94cbfc42e6b38ee7776'
CONTRACT = dict(first.CONTRACT, task_id='a2p_r2_carry_small_word_v1', transfer_bytes=[4])


def variants(record):
    last = record['trace'][-1]
    edits = [r['action']['content'] for r in record['trace']
             if r['executed'] and r['action']['tool']=='edit']
    require(record['trial']==TRIAL and record['task']['task_id']==CONTRACT['task_id']
            and record['reward'] is None and record['submitted'] is False
            and len(edits)==1 and sha256(edits[0].encode()).hexdigest()==SOURCE==record['candidate']
            and last['executed'] and not last['observation_delivered'] and last['action']['tool']=='test'
            and last['observation']['source_sha256']==SOURCE
            and last['observation']['category']==record['category']=='infrastructure_timeout',
            'Wrong source for direction experiment')
    # Keep the original untouched. Break both IDLE feedback paths for every local derivative.
    source = edits[0]
    a,b = source.index('S_IDLE: begin'),source.index('S_SETUP: begin')
    low = "hreadyout = 1'b0;"
    require(source[a:b].count(low)==2 and source.count('hwrite ? lane_strb')==1
            and source.count('if (hwrite) begin')==1, 'Mutation scope changed')
    stable = source[:a]+source[a:b].replace(low,"hreadyout = 1'b1;")+source[b:]
    full = stable.replace('hwrite ? lane_strb',"hwrite ? 4'hf")
    return dict(stable=stable, strobe=full,
                direction=stable.replace('if (hwrite) begin','if (write_q) begin'),
                both=full.replace('if (hwrite) begin','if (write_q) begin'))


def perturb(text):
    original = "if(phase>0) begin htrans=0; haddr='0; hwdata=payload; end"
    require(text.count(original)==1, 'Address acceptance boundary changed')
    return text.replace(original, original.replace('htrans=0;', 'htrans=0; hwrite=!wr;'))


def execute(text, bench, role, compiler, runtime):
    with TemporaryDirectory() as d:
        rtl, tb = Path(d)/'bridge.sv', Path(d)/'bench.sv'
        rtl.write_text(text)
        tb.write_text(bench)
        subprocess.run([*compiler, '-g2012','-s','first_transfer','-o','sim',tb,rtl],
                       cwd=d,timeout=15,check=True,capture_output=True)
        log = subprocess.run([*runtime,'sim',f'+mode={first.ROLES.index(role)}'],
                             cwd=d,timeout=10,check=True,text=True,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT).stdout
        return first.cases(log,role)


def run(root, compiler, runtime):
    path = root/'interruptions'/(TRIAL+'.json')
    sources = variants(read(path))
    sources.update(standard=first.generate.reference(CONTRACT),
                   registered=first.generate.reference(CONTRACT,True))
    original = first.BENCH.read_text()
    changed = perturb(original)
    rows = {}
    for name, text in sources.items():
        outcomes = {}
        for role in first.ROLES:
            held = execute(text,original,role,compiler,runtime)
            flipped = execute(text,changed,role,compiler,runtime)
            # Require exactly the predicted outcomes for every read and write.
            for key in first.schedule(role):
                write = key[-1]
                expected = 'payload' if write and name in ('stable','direction') else 'pass'
                after = 'payload' if write and name=='strobe' else expected
                require((held[key],flipped[key])==(expected,after), 'Unexpected transfer outcome')
            evidence = ''.join(f'{k} {held[k]} {flipped[k]}\n' for k in sorted(held))
            outcomes[role] = dict(pairs=len(held), changed=sum(held[k]!=flipped[k] for k in held),
                                  held_pass=sum(s=='pass' for s in held.values()),
                                  flipped_pass=sum(s=='pass' for s in flipped.values()),
                                  paired_sha256=sha256(evidence.encode()).hexdigest())
        rows[name] = dict(source=sha256(text.encode()).hexdigest(), outcomes=outcomes)
    return dict(interruption=sha(path), bench=sha(first.BENCH),
                changed_bench=sha256(changed.encode()).hexdigest(),
                groups=rows, original_reward=None, new_model_calls=0)


if __name__=='__main__':
    require(run(ROOT,['iverilog'],['vvp'])==read(ROOT/'write-direction.json'), 'Probe changed')
    print('Two reference structures and four local derivatives, three schedules')
