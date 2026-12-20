from research.phase_iv.module_grade import ModuleGrade, ports
from task_families.scan_shadow import verify as scan
from . import design, score


class Tx(ModuleGrade):
    method = 'uart-frame-output-1'
    design = design
    steps = score


class Monitor(Tx):
    method = 'uart-frame-observer-1'

    @classmethod
    def policy(cls,text):
        if len(text)>24000 or not text.isascii():
            return 'size'
        clean = ports.strip_comments(text)
        if ports.compare(clean,design.PINS):
            return 'interface'
        return scan.policy(scan.design.HEADER+clean.split(';',1)[1])
