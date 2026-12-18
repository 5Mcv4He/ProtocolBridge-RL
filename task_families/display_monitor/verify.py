from research.phase_iv.module_grade import ModuleGrade, ports
from . import score as steps, design


class Grader(ModuleGrade):
    method = 'display-monitor-1'
    steps = steps
    design = design


identity = Grader.identity
policy = Grader.policy
