"""Narrow exception to a legacy process consistency assertion for an audited public gap."""
from contextlib import contextmanager
from threading import RLock

from research.phase_ii.audit import behavior
from research.phase_iv import bench
from .coverage import require
from .restart import SUBMISSION

_LOCK = RLock()


def reviewed_behavior(events, initial, submitted, reward):
    try:
        return behavior(events,initial,submitted,reward)
    except ValueError as exc:
        if str(exc)!='Investigate same-byte disagreement':
            raise
        require(submitted and reward==0 and events[-1]['version']==SUBMISSION and
                {t.get('status') for t in events if t.get('status') in ('PASS','FAIL')
                 and t['version']==SUBMISSION}=={'PASS'}, 'Unreviewed public disagreement')
        # Keep the recorded failure. Suppress only the legacy assertion that a
        # public pass entails terminal success. Neither outcome earns a repair.
        return behavior(events,initial,submitted,None)


@contextmanager
def evidence(doc):
    """Single-process offline replay only. No changes to the serving loop or grader."""
    with _LOCK:
        previous = bench.behavior
        try:
            if doc['audit'].get('source')==SUBMISSION:
                require(doc['slot']['trial']=='iv6-1-burst-scope-038-B' and
                        doc['audit']['reward']==0 and doc['audit']['category']=='transition_mismatch',
                        'Changed disagreement context')
                bench.behavior = reviewed_behavior
            yield
        finally:
            bench.behavior = previous
