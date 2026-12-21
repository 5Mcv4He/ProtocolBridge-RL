"""List, materialize or score one of the engineering research conditions."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .frames_entry import FRAMES
from .diagnosis_entry import DIAGNOSIS
from .scaffolding import DECLARATIONS
from .supervisor_entry import SUPERVISORS
from .mapping_entry import MAPPING
from .radio_entry import RADIO
from .isolate_entry import ISOLATE
from .bridge_entry import BRIDGES
from .cones_entry import CONES
from .vector_entry import VECTORS
from .handoffs_entry import HANDOFFS
from .slots_entry import SLOTS
from .media_entry import MEDIA
from .channels import PATHS
from .services_entry import SERVICES
from .property_suite import Properties
from .repairs import RepairBank
from .reset_pairs import ResetBank
from .recovery import RecoveryBank
from research.phase_iv6.coverage import digest,require

BANKS = {b.stem:b for b in (PATHS,SERVICES,BRIDGES,MEDIA,SLOTS,CONES,VECTORS,HANDOFFS,MAPPING,FRAMES,SUPERVISORS,RADIO,ISOLATE,Properties(),RepairBank(),ResetBank(),
                                  DIAGNOSIS,DECLARATIONS,RecoveryBank())}


def inventory():
    for name,bank in BANKS.items():
        for item,slot,p in bank.catalog():
            yield dict(item,bank=name,slot=slot)


def bind(row,root,prefix=None):
    bank = BANKS[row['bank']]
    matches = [(i,s) for i,s,_ in bank.catalog() if i['config']==row['config']]
    require(len(matches)==1 and row==dict(matches[0][0],bank=bank.stem,slot=matches[0][1]),
            'Enrollment changed')
    m,files,g,replay = bank.bind(row['slot'],root,prefix)
    require(digest(files['spec.md'])==row['slot']['spec'] and
            digest(files[row['file']])==row['slot']['initial'] and
            m['deliverable']==row['file'] and m['task_id']==row['slot']['task'],'Changed inputs')
    return m,files,g,replay


def evaluate(row,path,out,prefix=None):
    require(path.is_file() and not out.exists(),'Supply a candidate and a fresh output directory')
    _,_,g,review = bind(row,out/'start',prefix)
    before = digest(path)
    result = g.grade(path,out/'result','terminal')
    require(before==digest(path) and result==review(g,out/'result','terminal',before),
            'Regrade differs')
    return result


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('list','start','evaluate'))
    p.add_argument('--bank',choices=sorted(BANKS))
    p.add_argument('--config')
    p.add_argument('--task')
    p.add_argument('--origin')
    p.add_argument('--prefix',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--src',type=Path)
    a = p.parse_args()
    options = [r for r in inventory() if a.bank in (None,r['bank']) and
               a.config in (None,r['config']) and a.task in (None,r['slot']['task'])
               and a.origin in (None,r['slot']['origin'])]
    if a.action=='list':
        for r in options:
            print(json.dumps(r,sort_keys=True))
    elif len(options)!=1 or not a.out:
        p.error('Select exactly one configuration and a new --out directory')
    elif a.action=='start':
        bind(options[0],a.out,a.prefix)
    elif a.src:
        print(json.dumps(evaluate(options[0],a.src,a.out,a.prefix),sort_keys=True))
    else:
        p.error('Choose --src')
