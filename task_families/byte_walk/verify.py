"""Use the same bounded RTL delivery and replay policy as the display monitor."""
from research.phase_iv.module_grade import ModuleGrade
from . import score, design as contract


class Grader(ModuleGrade):
    method = 'byte-walk-1'
    steps = score
    design = contract
