from pathlib import Path
import sys
from task_families.stream_ownership import verify as engine
from research.phase_v import edge_audit
from . import design,score


class Grade(engine.Grade):
    method = 'read-collector-v1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        files = engine.verify.Grade.identity()
        for mod in (engine,engine.verify,score.packing,edge_audit,design,score,sys.modules[__name__]):
            path = Path(mod.__file__)
            files[str(path.relative_to(Path(__file__).parents[2]))] = engine.verify.shared.scan.v.sha(path)
        return files
