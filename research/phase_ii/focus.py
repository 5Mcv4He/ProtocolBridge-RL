"""A localized task brief versus the same unlocalized repair. Both deliver the full file."""
from dataclasses import asdict
from . import hold
from .audit import fingerprint
from .intervention import arm,api

SCOPE=('The defect has been localized to the minimum output delays on y and z. '
       'Repair those two numbers and preserve the other six numerical values. '
       'The entire file will be checked.\n')


def inventory():
    for item,files in hold.inventory():
        if item['hint']:
            continue
        yield item,files
        localized=dict(files)
        localized['spec.md']+=SCOPE
        updated={k:v for k,v in item.items() if k!='condition'}
        updated.update(spec=fingerprint(localized['spec.md']),localized=True)
        yield dict(updated,condition=api.digest(updated)),localized


def slots():
    items=list(inventory())
    order=(3,0,2,1,1,2,0,3)
    return [dict(task=hold.TASK,condition=items[k][0]['condition'],arm='A',trial=f'focus-{i:02d}',
                 limits=asdict(arm(4,'A')),localized=bool(k%2),origin=hold.PARENTS[k//2],repeat=i//4)
            for i,k in enumerate(order)]
