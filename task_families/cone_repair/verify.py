"""The public grader measures output equivalence. Synthesis is a separate witness."""
import re
from task_families.clocked_services.verify import Grade as PeripheralGrade
from task_families.transaction_paths.verify import ports
from . import design,score


class Grade(PeripheralGrade):
    method = 'cone-equivalence-1'
    design,steps = design,score

    def policy(self,text):
        reason = super().policy(text)
        if reason:
            return reason
        body = ports.strip_comments(text).split(';',1)[1]
        if re.search(r'@|\b(always|always_ff|posedge|negedge|latch|initial)\b',body):
            return 'sequential'
