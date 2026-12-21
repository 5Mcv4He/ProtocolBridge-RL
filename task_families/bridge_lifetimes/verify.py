from task_families.clocked_services.verify import Grade as PeripheralGrade
from . import design,score


class Grade(PeripheralGrade):
    method = 'bridge-lifetimes-1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        return {**PeripheralGrade.identity(),**super().identity()}
