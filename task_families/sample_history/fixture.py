"""Exercise both legal designs and the two defect mechanisms in one timed harness."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from research.phase_iv6.coverage import require, digest
from research.phase_v.edge_audit import separate
from task_families.clocked_services.score import pack
from task_families.frame_coverage import verify as coverage
from task_families.stream_ownership.fixture import simulate
from . import screen as design, verify


def bench(job, traces):
    d = job.device
    a,b = (design.rtl.Sample(d.FAMILY,k,False) for k in d.RULES)
    # Input and output pins are shared by both controller variants.
    inputs = ['input logic clk']+[design.rtl.decl('input',w,k) for w,k in d.INPUTS]
    wires = ['clk']+[k for _,k in d.INPUTS]
    units, instances, outputs = [], [], []
    for i,(device,kind) in enumerate(((a,'primary'),(b,'primary'),(a,'shared'),(a,'state'),
                                      (a,'alternate'),(b,'alternate'),(a,'rewrite'))):
        module = f'sample{i}'
        units.append(device.source(kind).replace('module target(',f'module {module}(',1))
        out = [(w,f'h{i}_{k}') for w,k in d.OUTPUTS]
        outputs.extend(out)
        instances.append(f"{module} m{i}({','.join(wires+[k for _,k in out])});")
    ports = inputs+[design.rtl.decl('output',w,k) for w,k in outputs]
    units.extend(['module target('+','.join(ports)+');',*instances,'endmodule'])
    drive, expected = [], []
    for words in traces:
        drive.append(d.RESET)
        expected.append((0,)*len(outputs))
        for j,out in zip(words,design.run(d,words),strict=True):
            drive.append(design.WORDS[d][j])
            expected.append(sum(out+out[:3],()))
    pins = SimpleNamespace(inputs=d.INPUTS,outputs=outputs,observer=False)
    return separate(pack(pins,drive,expected,0)), '\n'.join(units)+'\n'


class Grade(coverage.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        files = verify.Grade.identity()
        for src in (design.__file__, coverage.__file__, __file__, pack.__code__.co_filename,
                    separate.__code__.co_filename, simulate.__code__.co_filename):
            path = Path(src).resolve()
            files[str(path.relative_to(root))] = digest(path)
        return files

    def evaluate(self,path,role):
        require(role in verify.score.STAGES and self.files==self.identity(), 'Contract drift')
        raw = path.read_bytes()
        base = dict(source_sha256=sha256(raw).hexdigest(), task_id=self.c.name, verifier=self.files,
                    evaluation_role=role, method='sample-screen-1')
        try:
            words, labels = design.parse(self.c,raw)
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        facts = design.classify(self.c,words,labels)
        material, rtl = bench(self.c,[words])
        result = simulate(material,rtl,self.prefix)
        require(digest(path)==base['source_sha256'], 'Changed program')
        passed = all(facts.values())
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,coverage=facts,observation=result,
                    bench=sha256(material[0].encode()).hexdigest(),
                    vectors=sha256(material[1].encode()).hexdigest(),emitted=sha256(rtl.encode()).hexdigest())
