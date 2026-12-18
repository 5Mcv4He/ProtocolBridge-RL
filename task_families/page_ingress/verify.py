from pathlib import Path
from research.phase_iv.module_grade import ModuleGrade, ports, v
from . import score as steps, design


class Grader(ModuleGrade):
    method = 'page-ingress-1'
    steps = steps
    design = design

    @classmethod
    def identity(cls):
        file = Path(design.flash_wire.__file__)
        return {**super().identity(),str(file.relative_to(Path(__file__).parents[2])):v.sha(file)}


identity = Grader.identity
policy = Grader.policy
