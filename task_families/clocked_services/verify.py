import sys
from pathlib import Path
from task_families.transaction_paths import verify as shared
from . import design,score


class Grade(shared.Grade):
    method = 'clocked-services-1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        files = shared.Grade.identity()
        for mod in (cls.design,cls.steps,sys.modules[cls.__module__]):
            p = Path(mod.__file__)
            files[str(p.relative_to(Path(__file__).parents[2]))] = shared.scan.v.sha(p)
        return files
