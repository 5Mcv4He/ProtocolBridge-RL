"""Matched comparative tests with a joint request/action allowance intervention."""
from .contrast_entry import Bank,STUDY,Grade,configuration


class Extended(Bank):
    def catalog(self):
        for item,slot,job in STUDY.catalog():
            limits = dict(slot['limits'],actions=12,requests=12)
            changed = dict(slot,limits=limits)
            yield dict(item,config=configuration(changed,self.filename)),changed,job


LONG = Extended(STUDY.engine,'longtrace',STUDY.opened,STUDY.industrial,STUDY.filename,STUDY.job)
