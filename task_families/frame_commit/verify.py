from task_families.clocked_services.verify import Grade as PeripheralGrade
from . import design,score


class Grade(PeripheralGrade):
    method = 'frame-commit-1'
    design,steps = design,score

