"""Open edge checks for full modules using the qualified scan source subset."""
from pathlib import Path

from task_families.scan_shadow import verify as scan
from task_families.scan_shadow.verify import ports, v, require, challenge, fingerprint


class ModuleGrade(scan.Grader):
    def __init__(self,c,prefix=None):
        self.c,self.prefix = c,prefix
        self.files = self.identity()

    @classmethod
    def identity(cls):
        base = Path(cls.design.__file__).parent
        files = [Path(p.__file__) for p in (cls.design,cls.steps,ports,challenge,scan,scan.design)]
        files += [Path(__file__),base/'monitor.sv',base/'verify.py']
        return {str(p.relative_to(Path(__file__).parents[2])):v.sha(p) for p in files}

    @classmethod
    def policy(cls,text):
        if len(text)>24000 or not text.isascii():
            return 'size'
        clean = ports.strip_comments(text)
        if ports.compare(clean,cls.design.HEADER):
            return 'interface'
        return scan.policy(scan.design.HEADER+clean.split(';',1)[1])

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Changed evaluator')
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=v.sha(path),
                    method=self.method,verifier=self.files)
        text = path.read_bytes().decode('utf8')
        reason = self.policy(text)
        if reason:
            return dict(base,reward=None,category='invalid_submission',reason=reason,
                        verification_complete=False)
        material = self.steps.material(self.c,role)
        rtl = ports.strip_comments(text)
        obs = challenge.simulate(self.prefix,material,rtl)
        what = obs['status']
        require(what in ('pass','counterexample','compile_error'),'Inconclusive simulation')
        success = what=='pass'
        return dict(base,reward=int(success),verification_complete=success,observation=obs,
                    category='transition_mismatch' if what=='counterexample' else what,
                    bench=fingerprint(material[0]),vectors=fingerprint(material[1]),emitted=fingerprint(rtl))
