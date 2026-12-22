"""Two independent DUT structures, each checked against both observer rules."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii import challenge,intervention as v
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from task_families.frame_coverage import verify as coverage
from task_families.transaction_paths.design import decl
from . import design


def bench(pair,fragments):
    ports = ['input logic clk']+[decl('input',w,k) for w,k in pair.inputs]
    units,instances,outputs = [],[],[]
    inputs = ['clk']+[name for _,name in pair.inputs]

    def emit(signals):
        ports.extend(decl('output',w,k) for w,k in signals)
        outputs.extend(signals)
        return [name for _,name in signals]

    def instance(unit,label,wires):
        instances.append(unit+' '+label+'('+','.join(wires)+');')

    def define(unit,source):
        require(source.count('module target(')==1,'Unexpected module')
        units.append(source.replace('module target(','module '+unit+'(',1))

    variants = pair.bank.engine.design.LEGAL
    require(len(variants)==2,'Two structures required')
    for k,variant in enumerate(variants):
        for i,(device,observer) in enumerate(zip(pair.devices,pair.observers,strict=True)):
            define(f'design{k}_{i}',device.source(variant))
            define(f'check{k}_{i}',observer.source(variants[1-k]))
    for k in range(2):
        for i in range(2):
            data = emit([(w,f'pin{k}_{i}_{name}') for w,name in pair.outputs])
            instance(f'design{k}_{i}',f'd{k}_{i}',inputs+data)
            for j in range(2):
                alarm = emit([(1,f'alarm{k}_{i}_{j}')])
                instance(f'check{k}_{j}',f'c{k}_{i}_{j}',inputs+data+alarm)
    units.extend(['module target('+','.join(ports)+');',*instances,'endmodule'])
    seq,want = [],[]
    for fragment in fragments:
        require(fragment[0]==pair.reset(),'Missing reset')
        seq.extend(fragment)
        for a,b in zip(*pair.traces(fragment),strict=True):
            different = int(a!=b)
            want.append((a+(0,different)+b+(different,0))*2)
    shape = SimpleNamespace(inputs=pair.inputs,outputs=outputs,observer=False)
    material = design.rp.sim.pack(shape,seq,want,0)
    return design.rp.sim.edge_audit.separate(material),'\n'.join(units)+'\n'


def simulate(mat,rtl,prefix):
    obs = challenge.simulate(prefix,mat,rtl)
    require(observation(obs)==dict(status='pass',observations=mat[2]),'Unresolved disagreement: '+str(obs))
    return obs


class Grade(coverage.Grade):
    @classmethod
    def identity(cls):
        files = coverage.Grade.identity()
        for pair in design.pairs():
            files.update(pair.bank.engine.Grade(pair.devices[0]).files)
        root = Path(__file__).resolve().parents[2]
        for path in map(Path,(__file__,design.__file__,design.rp.__file__,
                              design.rp.sim.edge_audit.__file__,coverage.__file__)):
            files[str(path.relative_to(root))] = v.sha(path)
        return files

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Contract drift')
        raw = path.read_bytes()
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=sha256(raw).hexdigest(),
                    method=design.VERSION,verifier=self.files)
        try:
            parsed = design.parse(self.c,raw)
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        facts,fragments = design.classify(self.c,parsed)
        mat,rtl = bench(self.c.pair,fragments)
        result = simulate(mat,rtl,self.prefix)
        require(v.sha(path)==base['source_sha256'],'Changed submission')
        passed = all(facts.values())
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,coverage=facts,observation=result,
                    vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),emitted=fingerprint(rtl))
