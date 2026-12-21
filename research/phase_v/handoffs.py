"""Match the comparator to independently measured RC samples before digital replay."""
from itertools import product
from pathlib import Path
from task_families.capture_handoff.verify import Grade,design
from research.phase_iii.settling import Line
from research.phase_iv6.coverage import digest,read
from research.phase_ii.audit import fingerprint
from .gates import Gate,require
from . import bundle

APERTURES = Path('experiments/phase-v/apertures.jsonl')
PIN = 'f67f74a69785d6314894841e15e31a78442d2d675849feb336ca0df35703836e'


def calibration():
    require(digest(APERTURES)==PIN,'Measurements changed')
    for params,r in zip(product((660,1300,1850),(1,2),(2,3)),read(APERTURES),strict=True):
        line = Line(*params)
        require(tuple(r[k] for k in ('resistance','capacitance','aperture'))==params and
                r['status']==0 and r['seconds']>0 and len(r['log'])==64 and
                fingerprint(line.deck())==r['source'],'Wrong transient')
        result = line.compare(r['crossing_ns'],r['sample_v'])
        require(result==r['outcome'] and result!='boundary','Unresolved aperture')


def onset(info,result):
    task = info['task']
    latency = 1 if '_one_' in task else 2
    retirement = info['control']=='retire'
    if task.startswith(design.LINE+'_'):
        target = 2*(latency+1) if retirement else latency+2
    else:
        target = 10 if retirement else 5
    require(result['index']==target,'Unexpected handoff witness')


GATE = Gate(Grade,onset)


def audit(opened,industrial,prefix=None,replay=False):
    calibration()
    bundle.audit(GATE,opened,industrial,prefix,replay)
