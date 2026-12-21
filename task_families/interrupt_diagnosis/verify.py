"""Replay proposed waveforms through independently implemented RTL fault channels."""
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii import intervention as v,challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from task_families.frame_coverage import verify as coverage
from task_families.event_supervision import verify as supervisor
from task_families.clocked_services.score import pack
from . import design


def controls(job):
    p = job.target
    for k in design.FAULT:
        code = p.source({'priority':'acknowledge','threshold':'threshold',
                         'compound':'acknowledge'}.get(k,'binary'))
        if k in ('early','compound'):
            lhs = 'assign irq = pending && !mask;'
            require(code.count(lhs)==1,'Missing interrupt equation')
            code = code.replace(lhs,lhs[:-1]+' && !ack;')
        yield code


def bench(job,rows):
    p = job.target
    inputs,outputs = p.inputs,[]
    decl = coverage.pins.decl
    ports = ['input logic clk']+[decl('input',w,k) for w,k in inputs]
    units,instances = [],[]
    for i,source in enumerate(controls(job)):
        outs = [(w,f'q{i}_{k}') for w,k in p.outputs]
        outputs.extend(outs)
        ports.extend(decl('output',w,k) for w,k in outs)
        units.append(source.replace('module target(',f'module monitor{i}(',1))
        args = ','.join(['clk',*(k for w,k in inputs+outs)])
        instances.append(f'monitor{i} d{i}({args});')
    units.extend(['module target('+','.join(ports)+');',*instances,'endmodule'])
    states = design.initial(job)[0]
    expected = []
    for row in rows:
        states,values = zip(*(design.simulate(p,k,s,row)
                              for k,s in zip(design.FAULT,states,strict=True)))
        expected.append(tuple(bit for part in values for bit in part))
    shape = SimpleNamespace(inputs=inputs,outputs=outputs,observer=False)
    return pack(shape,rows,expected,0),'\n'.join(units)+'\n'


def expand(seq):
    return [design.ZERO]+list(map(design.drive,seq))


class Grade(coverage.Grade):
    @classmethod
    def identity(cls):
        files = supervisor.Grade.identity()
        for path in [Path(__file__),Path(design.__file__),Path(coverage.__file__)]:
            files[str(path.relative_to(Path(__file__).parents[2]))] = v.sha(path)
        return files

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Changed test')
        base = dict(task_id=self.c.name,source_sha256=v.sha(path),verifier=self.files,
                    evaluation_role=role,method='interrupt-diagnosis-1')
        try:
            seq = design.parse(self.c,path.read_bytes())
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        mat,rtl = bench(self.c,expand(seq))
        result = challenge.simulate(self.prefix,mat,rtl)
        require(observation(result)==dict(status='pass',observations=mat[2]),'Pin history mismatch')
        passed = design.complete(self.c,seq)
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,observation=result,vectors=fingerprint(mat[1]),
                    bench=fingerprint(mat[0]),emitted=fingerprint(rtl))
