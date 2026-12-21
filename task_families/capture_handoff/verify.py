from task_families.clocked_services.verify import Grade as PeripheralGrade
from . import design,score


class Grade(PeripheralGrade):
    method = 'capture-handoff-1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        from pathlib import Path
        from research.phase_iii import settling
        from research.phase_ii.intervention import sha
        p = Path(settling.__file__)
        return {str(p.relative_to(Path(__file__).parents[2])):sha(p),**PeripheralGrade.identity(),**super().identity()}
