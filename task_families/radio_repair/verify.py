"""Check submitted readback pins under independent legal command schedules."""
from pathlib import Path
from task_families.scan_shadow.verify import Grader,ports,require,fingerprint,v,challenge
from verifier.independent_formal import campaign as policy
from verifier.rffe_register import campaign
from . import design


class Grade(Grader):
    def __init__(self,c,prefix=None):
        self.c,self.prefix,self.files = c,prefix,self.identity()

    @classmethod
    def identity(cls):
        files = [Path(p.__file__) for p in (design,design.radio,design.generate,ports,
                                           policy,campaign,challenge)]
        files.append(Path(__file__))
        return {str(p.relative_to(Path(__file__).parents[2])):v.sha(p) for p in files}

    def evaluate(self,path,role):
        require(self.identity()==self.files,'Radio verifier drift')
        base = dict(task_id=self.c.name,method='radio-pin-lab-1',source_sha256=v.sha(path),
                    evaluation_role=role,verifier=self.files)
        data = path.read_bytes()
        if len(data)>24000 or not data.isascii() or campaign.source_policy(data.decode()):
            return dict(base,reward=None,verification_complete=False,category='invalid_submission')
        src = ports.strip_comments(data.decode())
        if campaign.source_policy(src):
            return dict(base,reward=None,verification_complete=False,category='invalid_submission')
        mat = design.material(self.c,role)
        r = challenge.simulate(self.prefix,mat,src)
        require(r['status'] in ('counterexample','pass','compile_error'),'Inconclusive radio simulation')
        passed = r['status']=='pass'
        return dict(base,reward=int(passed),verification_complete=passed,observation=r,
                    category='transition_mismatch' if r['status']=='counterexample' else r['status'],
                    bench=fingerprint(mat[0]),emitted=fingerprint(src))
