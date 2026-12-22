"""Finite-program oracle. Both final reads are deterministic checks on the same domain."""
from pathlib import Path
from research.phase_ii.audit import require
from research.phase_iv6.coverage import digest
from task_families.production_test import verify as base
from . import boundary_search as design


class Grade(base.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        files = [Path(m.__file__) for m in (design,base,base.session)]+[Path(__file__)]
        return {str(p.relative_to(root)):digest(p) for p in files}

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Verifier drift')
        raw = path.read_bytes()
        score,code = (design.evaluate(self.c,raw.decode('ascii')) if raw.isascii() and len(raw)<=128
                      else (None,'invalid'))
        require(path.read_bytes()==raw,'Stimulus changed')
        return dict(task_id=self.c.name,source_sha256=base.sha256(raw).hexdigest(),verifier=self.files,
                    evaluation_role=role,method='boundary-search-v1',reward=score,
                    verification_complete=score==1,category=('invalid_submission' if score is None
                    else 'pass' if score else 'insufficient_detection' if role=='public' else code))
