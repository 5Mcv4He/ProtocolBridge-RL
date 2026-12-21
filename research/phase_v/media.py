"""Serial audio and raster frame completion with batched industrial controls."""
from task_families.framed_capture.verify import Grade,design
from .gates import Gate,require
from . import bundle


def onset(info,result):
    audio = info['task'].startswith(design.AUDIO+'_')
    if info['control']=='boundary':
        expected = 16 if audio else 5
    else:
        expected = 17 if audio else 2
    require(result['index']==expected,'Unexpected position of frame defect')


GATE = Gate(Grade,onset)


def audit(opened,industrial,prefix=None,replay=False):
    bundle.audit(GATE,opened,industrial,prefix,replay)
