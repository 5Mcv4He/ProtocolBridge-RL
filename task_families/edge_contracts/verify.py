from research.phase_iv.module_grade import ModuleGrade, ports
from task_families.scan_shadow import verify as scan
from . import design, score


class EdgeGrade(ModuleGrade):
    method = 'edge-contract-1'
    design = design
    steps = score

    @classmethod
    def identity(cls):
        base = design.ROOT
        repo = base.parents[1]
        return super().identity() | {str(p.relative_to(repo)):scan.v.sha(p)
                                     for p in sorted(base.glob('*.sv'))}

    def policy(self, text):
        if len(text)>24000 or not text.isascii():
            return 'size'
        clean = ports.strip_comments(text)
        if ports.compare(clean,self.c.source('design')):
            return 'interface'
        return scan.policy(scan.design.HEADER+clean.split(';',1)[1])
