"""Exhaustive terminal check over the single changed bit at the first false alarm."""
from hashlib import sha256
from pathlib import Path
import re
from types import SimpleNamespace

from research.phase_ii import challenge, intervention as v
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require
from task_families.frame_coverage import verify as coverage
from task_families.transaction_paths.design import decl
from . import design

sim = design.study.sim


def rename(src,name):
    text = sim.ports.strip_comments(src)
    code,n = re.subn(r'\bmodule\s+target\b','module '+name,text)
    require(n==1,'Expected exactly one target')
    return code


def bench(job):
    """Legal transmitter & checker run beside the wrong checker on each prefix."""
    p = job.device
    legal = job.bank.engine.design.LEGAL
    suspect = job.codes[job.side]
    require(not job.bank.engine.Grade(job.observer).policy(suspect),'Ineligible monitor')
    units = [rename(p.source(legal[0]),'producer'),
             rename(job.observer.source(legal[1]),'reference_monitor'),
             rename(suspect,'suspect')]
    inputs = p.inputs+[(w,'got_'+k) for w,k in p.outputs]
    outputs = p.outputs+[(1,'correct_bad'),(1,'suspect_bad')]
    ports = ['input logic clk']+[decl('input',w,k) for w,k in inputs]
    ports += [decl('output',w,k) for w,k in outputs]
    signals = ','.join(['clk']+[k for w,k in inputs])
    producer = ','.join(['clk']+[k for w,k in p.inputs+p.outputs])
    units.extend(['module target('+','.join(ports)+');',
                  f'producer dut({producer});',
                  f'reference_monitor control({signals},correct_bad);',
                  f'suspect faulty({signals},suspect_bad);','endmodule'])
    target = job.answer()
    seq,want = [],[]
    end = target['cycle']
    for override in [None]+[('got_'+k,j) for w,k in p.outputs for j in range(w)]:
        for i,(stimulus,observed) in enumerate(job.base[:end+1]):
            fault = i==end and override is not None
            word = list(observed)
            if fault:
                index = next(n for n,(_,k) in enumerate(p.outputs) if 'got_'+k==override[0])
                word[index] ^= 1<<override[1]
            escape = override==(target['pin'],target['bit'])
            seq.append(stimulus+tuple(word))
            want.append(observed+(int(fault),int(i==end and not escape)))
    shape = SimpleNamespace(inputs=inputs,outputs=outputs,observer=False)
    return sim.edge_audit.separate(sim.pack(shape,seq,want,1)),'\n'.join(units)+'\n'


def jobs():
    for job in design.objects():
        mat,rtl = bench(job)
        r = job.parents[job.side]
        yield dict(task=job.name,control='escape',trial=r['trial'],delivery=r['source'],
                   source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                   length=mat[2],expect=dict(status='pass',observations=mat[2])),mat,rtl


def execute(mat,rtl,prefix):
    result = challenge.simulate(prefix,mat,rtl)
    require(observation(result)==dict(status='pass',observations=mat[2]),'Unresolved witness '+str(result))
    return result


class Grade(coverage.Grade):
    @classmethod
    def identity(cls):
        files = coverage.Grade.identity()
        for pair in design.pairs():
            files.update(pair.bank.engine.Grade(pair.observers[0]).files)
        root = Path(__file__).resolve().parents[2]
        for path in [Path(__file__),*(Path(m.__file__) for m in
                     (design,design.study,design.study.rp,sim,sim.edge_audit,coverage))]:
            files[str(path.relative_to(root))] = v.sha(path)
        return files

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Verifier drift')
        raw = path.read_bytes()
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=sha256(raw).hexdigest(),
                    method=design.VERSION,verifier=self.files)
        try:
            proposed = design.parse(self.c,raw)
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        mat,rtl = bench(self.c)
        result = execute(mat,rtl,self.prefix)
        require(v.sha(path)==base['source_sha256'],'Submission drift')
        passed = proposed==self.c.answer()
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,observation=result,vectors=fingerprint(mat[1]),
                    bench=fingerprint(mat[0]),emitted=fingerprint(rtl))
