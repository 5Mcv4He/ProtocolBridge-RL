"""Grade predicted control signatures only after simulating the submitted stimulus."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_v.edge_audit import separate
from task_families.clocked_services import score as common
from task_families.frame_coverage import verify as coverage
from . import probes as design,verify


def bench(job,traces):
    first = job.profiles[0]
    width = 3 if job.family==design.FORK else 2
    ports = ['input logic clk']+[design.rtl.decl('input',w,k) for w,k in first.inputs]
    inputs = ['clk']+[k for w,k in first.inputs]
    units,instances,outputs = [],[],[]
    for j,arm in enumerate(design.rtl.LEGAL):
        for i,profile in enumerate([*job.profiles,first]):
            idx = 4*j+i
            unit = f'policy{idx}'
            sig = f'sig{idx}'
            start = arm if i<3 else ('shared','rewrite')[j]
            units.append(profile.source(start).replace('module target(',f'module {unit}(',1))
            outputs.append((width,sig))
            ports.append(design.rtl.decl('output',width,sig))
            wires = [f'w{idx}_{k}' for w,k in first.outputs]
            instances.extend(design.rtl.decl('',w,n).strip()+';'
                             for (w,_),n in zip(first.outputs,wires,strict=True))
            instances.append(f"{unit} d{idx}({','.join(inputs+wires)});")
            signal = '{'+','.join(wires[:2])+'}' if width==3 else wires[0]
            instances.append(f'assign {sig} = {signal};')
    units.extend(['module target('+','.join(ports)+');',*instances,'endmodule'])
    seq,want = [],[]
    for trace in traces:
        seq.extend([verify.score.reset(),*trace])
        want.append((0,)*8)
        want.extend(row*2 for row in zip(*design.signatures(job.family,trace),strict=True))
    shape = SimpleNamespace(inputs=first.inputs,outputs=outputs,observer=False)
    return separate(common.pack(shape,seq,want,0)),'\n'.join(units)+'\n'


def simulate(material,rtl,prefix):
    result = challenge.simulate(prefix,material,rtl)
    require(observation(result)==dict(status='pass',observations=material[2]),
            'Inconclusive simulator or oracle disagreement')
    return result


class Grade(coverage.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        files = verify.Grade.identity()
        for mod in (design,common,coverage):
            path = Path(mod.__file__)
            files[str(path.relative_to(root))] = coverage.v.sha(path)
        for path in (Path(__file__),root/'research/phase_v/edge_audit.py'):
            files[str(path.relative_to(root))] = coverage.v.sha(path)
        return files

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Contract drift')
        raw = path.read_bytes()
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=sha256(raw).hexdigest(),
                    method='control-signatures-1',verifier=self.files)
        try:
            rows,labels = design.parse(self.c,raw)
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        facts = design.classify(self.c,rows,labels)
        material,rtl = bench(self.c,[rows])
        result = simulate(material,rtl,self.prefix)
        require(coverage.v.sha(path)==base['source_sha256'],'Changed stimulus')
        passed = all(facts.values())
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,coverage=facts,observation=result,
                    bench=fingerprint(material[0]),vectors=fingerprint(material[1]),emitted=fingerprint(rtl))
