"""Admit a non-RTL deliverable through the same frozen action and receipt protocol."""
from dataclasses import asdict,dataclass
from research.phase_ii.audit import fingerprint,require
from research.phase_iv.delivery import configuration
from .channels import Bank,v


@dataclass(frozen=True)
class TextBank(Bank):
    filename: str
    job: str

    def catalog(self):
        self.audit()
        verifier = v.api.digest(self.engine.Grade.identity())
        for p in self.engine.design.objects():
            for k in self.engine.design.STARTS:
                meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(p.spec()),
                            initial=fingerprint(p.source(k)),verifier=verifier)
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([self.opened,self.industrial]),
                            feedback='category',arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                yield dict(file=self.filename,config=configuration(slot,self.filename),family=p.family,
                           activity=self.job,key=slot['condition'],runtime='direct'),slot,p

    def bind(self,slot,root,prefix=None):
        for item,s,p in self.catalog():
            if s!={k:z for k,z in slot.items() if k!='trial'}:
                continue
            grade = self.engine.Grade(p,prefix)
            require(v.api.digest(grade.files)==slot['verifier'],'Verifier drift')
            root.mkdir(parents=True,exist_ok=False)
            files = {'spec.md':root/'spec.md',self.filename:root/self.filename}
            for name,text,key in [('spec.md',p.spec(),'spec'),(self.filename,p.source(s['origin']),'initial')]:
                require(fingerprint(text)==s[key],'Source drift')
                files[name].write_bytes(text.encode())
            return dict(task_id=p.name,deliverable=self.filename),files,grade,type(grade).replay
        raise ValueError('Unregistered text job')
