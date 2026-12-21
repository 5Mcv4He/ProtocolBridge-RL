"""Validate all four execution traces before assigning a coverage result."""
from pathlib import Path
from types import SimpleNamespace
from research.phase_ii import intervention as v,challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from task_families.transaction_paths import design as pins,score as vectors
from task_families.clocked_services import score as streams
from . import stimulus as design
from .stimulus import score


def bench(job,seq):
    profiles = [job.device,*job.peers()]
    inputs = job.device.inputs
    ports = ['input logic clk']+[pins.decl('input',w,k) for w,k in inputs]
    outputs,units,instances = [],[],[]
    for i,p in enumerate(profiles):
        outs = [(w,f'o{i}_{k}') for w,k in p.outputs]
        outputs.extend(outs)
        ports.extend(pins.decl('output',w,k) for w,k in outs)
        units.append(p.source('reverse').replace('module target(',f'module receiver{i}(',1))
        args = ','.join(['clk',*(k for w,k in inputs+outs)])
        instances.append(f'receiver{i} d{i}({args});')
    units.extend(['module target('+','.join(ports)+');',*instances,'endmodule'])
    predictions = zip(*(score.predict(c,seq) for c in profiles),strict=True)
    expected = [tuple(x for part in group for x in part) for group in predictions]
    shape = SimpleNamespace(inputs=inputs,outputs=outputs,observer=False)
    return streams.pack(shape,seq,expected,0),'\n'.join(units)+'\n'


class Grade:
    def __init__(self,c,prefix=None):
        self.c,self.prefix,self.files = c,prefix,self.identity()

    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        files = [Path(m.__file__) for m in (design,design.design,score,streams,pins,vectors,challenge)]
        files.extend([Path(__file__),Path(vectors.__file__).with_name('monitor.sv')])
        return {str(p.relative_to(root)):v.sha(p) for p in files}

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Contract changed')
        base = dict(task_id=self.c.name,source_sha256=v.sha(path),verifier=self.files,
                    evaluation_role=role,method='framed-coverage-2')
        try:
            rows = design.parse(self.c,path.read_bytes())
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        seq = list(design.expand(self.c,rows))
        coverage = design.classify(self.c,seq)
        mat,rtl = bench(self.c,seq)
        result = challenge.simulate(self.prefix,mat,rtl)
        require(observation(result)==dict(status='pass',observations=len(seq)),'Receiver or simulator mismatch')
        passed = coverage['covered']
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,coverage=coverage,observation=result,
                    vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),emitted=fingerprint(rtl))

    def grade(self,path,dest,role):
        dest.mkdir()
        saved = dest/'stimulus.json'
        saved.write_bytes(path.read_bytes())
        result = self.evaluate(saved,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        from task_families.sampled_cell.session import stable
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'stimulus.json',role)),
                'Coverage replay mismatch')
        return r
