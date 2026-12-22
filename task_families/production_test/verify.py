"""Replay the submitted instructions on every HDL fault hypothesis before scoring."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_v import edge_audit
from task_families.clocked_services import score as packer
from research.phase_ii import intervention as v
from task_families.sampled_cell import session
from task_families.transaction_paths import score as fields
from . import design,search,retest


def hardware(model,paths):
    n = len(model.FAULTS)
    calls = [f'device #({i}) d{i}(clk,rst,cmd,q[{i}]);' for i in range(n)]
    rtl = model.RTL+f'module target(input clk,rst,input [3:0] cmd,output [{n-1}:0] q);\n'
    rtl += '\n'.join(calls)+'\nendmodule\n'
    io = SimpleNamespace(inputs=[(1,'rst'),(4,'cmd')],outputs=[(n,'q')],observer=False)
    seq,want = [],[]
    for ops in paths:
        _,states = search.initial(model)
        seq.append((1,0))
        want.append((0,))
        for op in ops:
            for cmd in model.pins(op):
                states,values = search.micro(model,states,cmd)
                seq.append((0,cmd))
                want.append((sum((bit or 0)<<i for i,bit in enumerate(values)),))
    return edge_audit.separate(packer.pack(io,seq,want,0)),rtl


def simulate(mat,rtl,prefix):
    result = challenge.simulate(prefix,mat,rtl)
    require(observation(result)==dict(status='pass',observations=mat[2]),
            'Simulator unavailable or test oracle disagreement')
    return result


class Grade:
    def __init__(self,job,prefix=None):
        self.c,self.prefix,self.files = job,prefix,self.identity()
        self.filename = 'diagnosis.json' if isinstance(job,retest.Log) else 'stimulus.json'

    def grade(self,path,dest,role):
        dest.mkdir()
        saved = dest/self.filename
        saved.write_bytes(path.read_bytes())
        result = self.evaluate(saved,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        result = v.read(dest/'result.json')
        require(result['source_sha256']==h and result['evaluation_role']==role and
                session.stable(result)==session.stable(self.evaluate(dest/self.filename,role)),
                'Test program or receipt changed')
        return result


    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        paths = [Path(m.__file__) for m in (design,design.memory,design.retention,search,retest,packer,
                 fields,edge_audit,challenge)]
        paths.extend([Path(__file__),Path(session.__file__),
                      Path(fields.__file__).with_name('monitor.sv')])
        return {str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in paths}

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Verifier drift')
        raw = path.read_bytes()
        base = dict(task_id=self.c.name,source_sha256=sha256(raw).hexdigest(),verifier=self.files,
                    evaluation_role=role,method='production-test-v1')
        try:
            if isinstance(self.c,retest.Log):
                groups,ops = self.c.parse(raw)
                facts = self.c.classify(groups,ops)
                paths = self.c.paths(ops)
            else:
                ops,samples = design.parse(self.c,raw)
                facts = design.classify(self.c,ops,samples)
                paths = [ops]
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        mat,rtl = hardware(self.c.model,paths)
        result = simulate(mat,rtl,self.prefix)
        require(raw==path.read_bytes(),'Changed candidate')
        passed = (facts['separated']==facts['required'] and facts['within_budget']
                  and facts.get('groups_match',True))
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,coverage=facts,observation=result,
                    vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),emitted=fingerprint(rtl))
