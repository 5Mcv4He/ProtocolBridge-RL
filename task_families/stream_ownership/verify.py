"""Inherit source restrictions, pin sampling and receipt schema."""
from pathlib import Path
from task_families.clocked_services import verify
from . import design, score


class Grade(verify.Grade):
    method = 'stream-ownership-1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        files = super().identity()
        for mod in (verify,score.pins):
            p = Path(mod.__file__)
            files[str(p.relative_to(Path(__file__).parents[2]))] = verify.shared.scan.v.sha(p)
        return files

    def evaluate(self,path,role):
        design.require(role in score.STAGES and self.files==self.identity(),'Changed evaluator')
        pin = verify.shared.scan.v.sha(path)
        if not path.read_bytes().isascii():
            design.require(pin==verify.shared.scan.v.sha(path),'Changed artifact')
            return dict(task_id=self.c.name,evaluation_role=role,source_sha256=pin,
                        method=self.method,verifier=self.files,reward=None,
                        category='invalid_submission',reason='encoding',verification_complete=False)
        result = super().evaluate(path,role)
        design.require(pin==result['source_sha256']==verify.shared.scan.v.sha(path),'Changed artifact')
        return result
