"""Reconcile the two original, independently enrolled studies in dispatch order."""
from research.phase_iv6.coverage import require
from . import capture_wave,collector_wave


def index():
    first = capture_wave.index()
    next_panel = collector_wave.index()
    require(not set(first).intersection(next_panel),'Repeated configuration')
    return {**first,**next_panel}


def blocks(entries):
    total = 0
    for module in (capture_wave,collector_wave):
        subset = {k:e for k,e in entries.items() if e[0].stem==module.BANK.stem}
        if subset:
            total += len(subset)
            yield from module.blocks(subset)
    require(total==len(entries),'Missing panel')
