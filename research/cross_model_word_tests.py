"""Derive a three-transaction fault-isolation exercise from two observed write errors."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_word import STARTS, ROOT, BENCH, variants, observe, dump
from research.bridge_phase.checker import unique
from research.cross_model_v1.episode import save,sha,read
from research.cross_model_v1.transport import require

TASK=dict(task_id='word_write_signature_v1',deliverable='writes.json',public_tests=3)
SPEC="""# Diagnose a word write using only pass and fail

Deliver only `writes.json`. Give at most three independent aligned 32-bit write probes.
The instrument applies each probe after reset to both read/write bridges, at byte
offset 4 in their respective address windows. During the AHB address phase HWDATA
is zero. From the next cycle onward the requested word is held stable. The APB
peripheral accepts the write after the requested number of Access wait cycles.

For each probe you see one bit of evidence per design, pass or fail. A passing
design must assert all four byte enables and drive the requested word from APB
Setup through the final Access cycle. Both signals must remain stable. The target
behaviors are the following.

* A correct word path.
* A path that drives old reset data in Setup and switches to the correct word in Access.
* A path that selects only the least significant byte on an aligned word write.
* A path that selects every byte but keeps only the least significant data byte.

Give each behavior a distinct sequence of pass/fail results. Do not rely on
which failure was observed first. At least one probe must exercise a nonzero
wait and at least one must exercise immediate completion.

Use a JSON array. Each row is [unsigned 32-bit decimal integer, number of waits].
Use only 0 or 2 waits, and no repeated data values. UTF-8, maximum 512 bytes.
The public test reports whether the plan works. Call submit to deliver your file.
"""


def parse(raw):
    require(len(raw)<=512,'Input too large')
    rows=json.loads(raw.decode(),object_pairs_hook=unique)
    require(type(rows) is list and 1<=len(rows)<=3 and
            all(type(r) is list and len(r)==2 and type(r[0]) is int and 0<=r[0]<2**32
                and type(r[1]) is int and r[1] in (0,2) for r in rows)
            and len({r[0] for r in rows})==len(rows),'Invalid writes')
    return rows


def predict(value):
    # Independent algebraic model. The four predicates describe equality of
    # all required output bits, not hashes of simulator diagnostics.
    return (True, value==0, False, value<256)


def signatures(rows):
    return len(set(zip(*rows)))


def qualify_minimum():
    # Partition by zero and by whether any high byte is nonzero. Repeating
    # a class cannot add a distinction. Allow repeats for the lower bound.
    classes=(0,1,256)
    maxima=[max(signatures([predict(v) for v in case]) for case in product(classes,repeat=n))
            for n in (1,2,3)]
    require(maxima==[2,3,4],'Unexpected lower bound')
    return maxima


def material(directory):
    directory.mkdir(parents=True,exist_ok=False)
    (directory/'spec.md').write_text(SPEC)
    save(directory/'writes.json',[[1,0]])
    return dict(task=TASK,visible={k:sha(directory/k) for k in ('spec.md','writes.json')},
                parent_sources=[h for _,h in STARTS.values()],probe=sha(BENCH))


def simulate(compiler,runtime,sources,rows,role):
    require(role in ('public','terminal','heldout'),'Unexpected role')
    all_out=[]
    logs=[]
    for trial,(base,_) in STARTS.items():
        for name,src in sources[trial].items():
            with TemporaryDirectory() as temp:
                root=Path(temp)
                code=root/'bridge.sv'
                code.write_text(src)
                subprocess.run([*compiler,'-g2012','-s','word_probe','-o',root/'image',code,BENCH],
                               check=True,timeout=15,capture_output=True)
                observed=[]
                for value,wait in rows:
                    waits=2-wait if role=='heldout' else wait
                    result=subprocess.run([*runtime,root/'image','+addr=%08x'%(base+4),
                                           '+data=%08x'%value,'+waits=%d'%waits],
                                           timeout=5,check=True,capture_output=True,text=True)
                    pins=observe(result.stdout,value,waits)
                    observed.append(pins['stable'] and pins['correct_data'] and pins['full_word'])
                    edges=[s for s in result.stdout.splitlines() if s.startswith('WORD ')]
                    logs.append(sha256(('\n'.join(edges)+'\n').encode()).hexdigest())
                all_out.append((name,observed))
    # Check both local positive controls. Two implementations with a bad
    # strobe are indistinguishable by this instrument, regardless of data.
    require([n for n,_ in all_out]==['model','setup_forward','model','strobe','payload','both'],
            'Changed mutation set')
    bits=[a for _,a in all_out]
    require(all(bits[1]) and bits[1]==bits[5] and bits[2]==bits[4],'Control disagreement')
    actual=list(zip(bits[1],bits[0],bits[2],bits[3]))
    require(actual==[predict(v) for v,_ in rows],'Independent predicate disagreement')
    return dict(distinct_signatures=signatures(actual),compiles=len(bits),simulations=len(logs),
                evidence_sha256=sha256(json.dumps(logs).encode()).hexdigest())


class Grader:
    def __init__(self,compiler,runtime):
        self.compiler,self.runtime=compiler,runtime
        self.sources={k:variants(k) for k in STARTS}
        proof=read(ROOT/'word-probes.json')
        require(proof['bench']==sha(BENCH) and all(
            sha256(src.encode()).hexdigest()==proof['results'][trial][label]['source']
            for trial,group in self.sources.items() for label,src in group.items()),'Changed RTL bank')

    def grade(self,src,out,role):
        require(role in ('public','terminal','heldout'),'Unexpected role')
        h=sha(src)
        r=dict(source_sha256=h,evaluation_role=role,category='invalid_submission',
               verification_complete=False,reward=None)
        try:
            rows=parse(src.read_bytes())
        except (ValueError,RecursionError):
            pass
        else:
            result=simulate(self.compiler,self.runtime,self.sources,rows,role)
            ok=result['distinct_signatures']==4 and {w for v,w in rows}=={0,2}
            r.update(result,verification_complete=True,reward=int(ok),checked=len(rows),
                     category='pass' if ok else 'insufficient_detection')
        require(sha(src)==h,'Changed plan')
        out.mkdir()
        save(out/'result.json',r)
        return r


def controls(compiler,runtime):
    cases={'both_delays':[[0,0],[11,2],[256,0]],'alternate':[[2**32-1,2],[255,2],[0,0]],
           'no_zero':[[1,0],[2,2],[256,0]],'no_high':[[0,0],[1,2],[255,0]],
           'no_low':[[0,0],[512,2],[256,0]],'no_wait':[[0,0],[20,0],[0xffff,0]],
           'invalid':[[1,0],[1,2]]}
    results={}
    grader=Grader(compiler,runtime)
    with TemporaryDirectory() as temp:
        root=Path(temp)
        meta=material(root/'starter')
        for n,plan in cases.items():
            file=root/'writes.json'
            save(file,plan)
            results[n]={}
            for role in ('public','terminal','heldout'):
                r=grader.grade(file,root/(n+'-'+role),role)
                want=None if n=='invalid' else int(n in ('both_delays','alternate'))
                require(r['reward']==want and r['verification_complete']==(want is not None),'Wrong control')
                results[n][role]=r
    return dict(schema='write-signatures-v1',producer=sha(__file__),materials=meta,
                maximum_signatures_by_length=qualify_minimum(),results=results,model_starts=0,
                heldout_scope='Wait schedule robustness only')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    p.add_argument('--materials',action='store_true')
    args=p.parse_args()
    if args.materials:
        print(json.dumps(material(args.path)))
    else:
        dump(args.path,controls(['iverilog'],['vvp']))
