"""Apply the clocked source policy and bind each device and monitor to the grade."""
from pathlib import Path
from task_families.transaction_paths import design as interface
from research.phase_iv6.coverage import digest
from task_families.stream_ownership import verify as shared
from . import design, score


class Grade(shared.Grade):
    method = 'sample-history-1'
    design, steps = design, score

    @classmethod
    def identity(cls):
        files = super().identity()
        for module in (shared, interface, *design.DEVICES):
            p = Path(module.__file__)
            files[str(p.relative_to(Path(__file__).parents[2]))] = digest(p)
        return files
