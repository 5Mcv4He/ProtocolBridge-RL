from research.phase_iv.module_grade import ModuleGrade, ports, scan
from . import design, score


class Grade(ModuleGrade):
    method = 'transaction-paths-1'
    design = design
    steps = score

    def policy(self,text):
        if not text.isascii() or len(text)>24000:
            return 'size'
        clean = ports.strip_comments(text)
        if ports.compare(clean,self.c.header):
            return 'interface'
        return scan.policy(scan.design.HEADER+clean.split(';',1)[1])
