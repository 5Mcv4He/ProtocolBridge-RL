from task_families.clocked_services.verify import Grade as PeripheralGrade
from . import design,score


class Grade(PeripheralGrade):
    method = 'event-supervision-1'
    design,steps = design,score

    @classmethod
    def identity(cls):
        from task_families.clocked_services.verify import Grade as Shared
        return {**Shared.identity(),**super().identity()}
