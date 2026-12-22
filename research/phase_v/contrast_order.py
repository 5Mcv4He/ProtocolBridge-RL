"""Relocate the intact instructions after the policies without adding any hints."""
import sys
from .contrast_fixed import FrozenRows,Fixed,Grade,FIXED,configuration,fingerprint,main,v,require


class Reordered(Fixed):
    @property
    def name(self):
        return self.parent.name+'_last'

    def spec(self):
        instructions,policies = super().spec().split('Policy A\n')
        require(instructions.endswith('\n') and policies.endswith('\n'),'Missing line break')
        return 'Policy A\n'+policies+instructions


class Last(FrozenRows):
    def catalog(self):
        for item,s,p in FIXED.catalog():
            job = Reordered(p.parent)
            slot = dict(s,task=job.name,spec=fingerprint(job.spec()))
            slot['condition'] = v.api.digest([s['condition'],slot['spec']])
            yield dict(item,config=configuration(slot,self.filename),key=slot['condition']),slot,job


LAST = Last(sys.modules[__name__],'lasttrace',FIXED.opened,FIXED.industrial,FIXED.filename,FIXED.job)

if __name__=='__main__':
    main(LAST)
