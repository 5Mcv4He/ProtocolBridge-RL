"""Pair one fixed draft per monitor across every release policy under the same action limits."""
from dataclasses import asdict
from pathlib import Path
import sys

from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import digest,require,read
from research.phase_iv.module_grade import ModuleGrade
from . import alarm_tasks as tasks,consume
from .channels import v

DATA = tasks.probe.history.ROOT
OPEN = 'e9eabeb4015754ec88c822d23b38f30d2983899b1847c0a0e7217aa232cf74f0'
VCS = '8e323625996c6f50dc85e1358f357c2bb80abe6c4ad091cb89aad947114d69dd'
MANIFEST = 'b80fa4eeff41d00d5a8c32ce4d604761c12438d33575bcf8cf7438c977291ea1'


class Grade(ModuleGrade):
    method = tasks.VERSION

    @staticmethod
    def identity():
        files = {k:h for _,task,_ in tasks.panel().values()
                 for k,h in task.bank.engine.Grade(task.device).files.items()}
        for module in (sys.modules[__name__],tasks,tasks.sim.edge_audit):
            path = Path(module.__file__)
            files[str(path.relative_to(DATA.parents[2]))] = digest(path)
        return files

    def __init__(self,case,prefix):
        self.steps = self
        self.case = case
        super().__init__(case.device,prefix)

    def material(self,device,role):
        require(device==self.case.device,'Incompatible monitor')
        return self.case.material(role)

    def policy(self,text):
        return self.case.bank.engine.Grade(self.c).policy(text)


class Bank:
    stem = 'alarm'
    engine = sys.modules[__name__]

    @staticmethod
    def receipts():
        return [DATA/name for name in ('monitor.jsonl','monitor-open.jsonl','monitor-vcs.jsonl')]

    def catalog(self):
        panel,opened,industrial = self.receipts()
        require([r for r,_,_ in tasks.panel().values()]==list(consume.authenticated(panel,MANIFEST))
                and digest(opened)==OPEN and digest(industrial)==VCS,'Changed qualification')
        verifier = v.api.digest(Grade.identity())
        for row,task,start in tasks.panel().values():
            # Earliest reviewed delivery in the display stratum; no solution-dependent reselection.
            if row['parents'] not in ([],['review-round1-001']):
                continue
            meta = dict(task='alarm_'+row['contract'],kind=row['source'],origin='monitor_review',
                        spec=tasks.sim.fingerprint(task.spec()),initial=tasks.sim.fingerprint(start),
                        verifier=verifier)
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([OPEN,VCS,MANIFEST]),
                        feedback='category',arm='review',limits=asdict(v.Limits(3,False,actions=16,requests=16)))
            if row['parents']:
                slot['parent_trial'], = row['parents']
            yield dict(file='target.sv',config=configuration(slot,'target.sv'),family=row['source'],
                       activity='monitor_review',key=row['problem'],runtime='direct'),slot,task

    def bind(self,slot,root,prefix=None):
        item,s,case = consume.single(x for x in self.catalog()
                                     if x[1]=={k:y for k,y in slot.items() if k!='trial'})
        grade = Grade(case,prefix)
        require(v.api.digest(grade.files)==s['verifier'],'Changed grade')
        root.mkdir(parents=True)
        files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
        files['spec.md'].write_bytes(case.spec().encode())
        files['target.sv'].write_bytes(tasks.panel()[item['key']][2].encode())
        require(all(digest(files[f])==s[k] for f,k in [('target.sv','initial'),('spec.md','spec')]),
                'Material drift')
        return dict(task_id=s['task'],deliverable='target.sv'),files,grade,type(grade).replay


ALARM = Bank()
