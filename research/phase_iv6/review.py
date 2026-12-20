"""Narrow exception to a legacy process consistency assertion for an audited public gap."""
from contextlib import contextmanager
from threading import RLock

from research.phase_ii.audit import behavior
from research.phase_iv import bench
from .coverage import require
from .restart import SUBMISSION
from .ownership import SECOND
from .preserve import THIRD

AUDITED = {SUBMISSION: 'iv6-1-burst-scope-038-B', SECOND: 'iv6-1-burst-scope-046-A',
           THIRD: 'iv6-1-burst-scope-005-D'}

_LOCK = RLock()


def reviewed_behavior(events, initial, submitted, reward):
    try:
        return behavior(events,initial,submitted,reward)
    except ValueError as exc:
        if str(exc)!='Investigate same-byte disagreement':
            raise
        require(submitted and reward==0 and events[-1]['version'] in AUDITED and
                {t.get('status') for t in events if t.get('status') in ('PASS','FAIL')
                 and t['version']==events[-1]['version']}=={'PASS'}, 'Unreviewed public disagreement')
        # Keep the recorded failure. Suppress only the legacy assertion that a
        # public pass entails terminal success. Neither outcome earns a repair.
        return behavior(events,initial,submitted,None)


@contextmanager
def evidence(doc):
    """Single-process offline replay only. No changes to the serving loop or grader."""
    with _LOCK:
        previous = bench.behavior
        try:
            if doc['audit'].get('source') in AUDITED:
                require(doc['slot']['trial']==AUDITED[doc['audit']['source']] and
                        doc['audit']['reward']==0 and doc['audit']['category']=='transition_mismatch',
                        'Changed disagreement context')
                bench.behavior = reviewed_behavior
            yield
        finally:
            bench.behavior = previous
