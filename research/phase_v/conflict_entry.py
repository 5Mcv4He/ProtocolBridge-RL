"""Cross short control rules with the same action interface used for earlier repairs."""
from dataclasses import asdict
from .text_bank import TextBank,configuration,fingerprint,v
from . import conflicts as cf,counterfactual as panel
from research.phase_iv6.coverage import require


class RuleBank(TextBank):
    def receipts(self):
        return [path.parent/'results'/path.name for path in super().receipts()]

    def audit(self,prefix=None,replay=False):
        require(tuple(map(v.sha,self.receipts()))==(self.opened,self.industrial),'Unapproved comparison')
        self.engine.audit(prefix if replay else None)

    def catalog(self):
        self.audit()
        verifier = v.api.digest(self.engine.Grade.identity())
        for p,arm,info in panel.enrollment():
            meta = dict(task=p.name,kind=p.family,origin=arm,spec=fingerprint(p.spec()),
                        initial=fingerprint(p.source(arm)),verifier=verifier)
            slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([self.opened,self.industrial]),
                        feedback='category',arm=arm,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
            activity = {'blank':'implementation','complete':'completion'}.get(arm,'control_repair')
            yield dict(file=self.filename,config=configuration(slot,self.filename),family='conflict_'+p.family,
                       activity=activity,key=info['problem'],runtime='direct'),slot,p


RULES = RuleBank(cf,'conflict',
                 '8d8e085866af48ebdb7980d17a853aab690c3b42d8282b51c0bf3f0be0bc6ebc',
                 '4cdd3068c7b3eefb9d28c89f0def3dbb6909f449dd0f3192a3a113e27a644405',
                 'target.sv','control_repair')
