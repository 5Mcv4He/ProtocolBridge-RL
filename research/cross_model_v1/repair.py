"""Use an observed invalid deletion as a repair start, keeping the original FIFO oracle."""
from pathlib import Path
from hashlib import sha256
import json

from scripts.exchange_reduction_v1 import deletion_only
from task_families.fifo_subset_v1 import task, scope_v2
from .transport import require
from .episode import read, sha

PARENT = Path('tasks/subset_detect_fifo_checker_d3_v1')
KEY = 'fifo_restore_order_detect_v1'


def violation(reference, rows):
    """Independent earliest unmatched row. No solution, fault or score information."""
    cursor = 0
    for index,row in enumerate(rows,1):
        if row not in reference[cursor:]:
            return index
        cursor = reference.index(row,cursor)+1
    return None


def material(origin):
    row = read(origin/'session/trace.json')[3]
    candidate = origin/'session/candidate-03.json'
    require(row['action']=={'tool':'test'} and row['executed'] and row['observation_delivered']
            and row['observation']['category']=='invalid_submission'
            and row['observation']['source_sha256']==sha(candidate),'Missing witnessed public rejection')
    return derive(candidate.read_bytes())


def derive(raw):
    original = PARENT/'workspace/tests.json'
    rows = read(original)
    seq = task.parse(task.parent('detect')[0]['contract'],raw)
    require(all(r in rows for r in seq),
            'Foreign row')
    require(not deletion_only(rows,seq) and violation(rows,seq) and
            all(seq.count(r)<=rows.count(r) for r in seq),'Not a pure ordering fault')
    spec = (PARENT/'spec.md').read_text().split('## Reduce a captured sequence')[0]
    spec += '''## Repair a proposed reduction

The editable file is a proposed answer. It may violate the capture order.
Replace it with a shortest subsequence of the immutable capture below
that detects every specified fault. You may restore rows omitted by the
proposal. Relative to the capture, only whole-row deletions are legal.
Preserve order, all pin values and multiplicity. Any tied minimum passes.
A longer detecting sequence fails. Evaluation of one extra fault is separate.

```json
'''+original.read_text().strip()+'\n```\n'
    meta = dict(task_id=KEY,base_task_id='fifo_checker_d3_v1',deliverable='tests.json',
                condition='repair_capture_order',parent=PARENT.name,
                capture=sha(original),initial=sha256(raw).hexdigest(),
                oracle=sha(scope_v2.__file__),sweep=sha(task.sweep.PROOF))
    return meta,spec.encode(),raw


def controls(raw):
    reference = read(PARENT/'workspace/tests.json')
    empirical = read(task.sweep.PROOF)['actual']
    require(empirical['counts']['detect']['6']==3 and min(map(int,empirical['counts']['detect']))==6,
            'Unknown hardware minimum')
    yield 'observed',raw,None
    for label,indices,want in [
            ('minimum',[1,2,3,4,10,11],1), ('alternate',[1,2,3,4,10,15],1),
            ('short',[1,2,3,4,10],0), ('incomplete',[1,2,3,4,5,6],0),
            ('long',[1,2,3,4,5,10,11],0), ('reorder',[2,1,3,4,10,11],None),
            ('duplicate',[1,2,3,4,10,10],None)]:
        seq = [reference[i-1] for i in indices]
        require((violation(reference,seq) is None)==deletion_only(reference,seq)==(want is not None),
                'Bad scope control')
        yield label,json.dumps(seq).encode(),want
