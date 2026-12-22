import sys
from pathlib import Path
from task_families.stream_ownership import verify as engine
from . import design, score


class Grade(engine.Grade):
    method = 'edge-capture-v1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        # The shared parent verifier obtains its file set from transaction_paths.
        files = engine.verify.Grade.identity()
        for mod in (engine,engine.verify,score.packing,design,score,sys.modules[__name__]):
            path = Path(mod.__file__)
            files[str(path.relative_to(Path(__file__).parents[2]))] = engine.verify.shared.scan.v.sha(path)
        return files
