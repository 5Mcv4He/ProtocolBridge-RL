"""Compare individual full-catalog filters to a single pass. Record wall time and exact results."""
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from scripts import activity_selection_v5 as batch, activity_pool_v5 as pool
from task_families.diagnostics_v3.pool import sha,require


def ordered_hash(value):
    return sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


QUERIES = [{},{'compact':True},{'domain':'fifo','fault':'reject_full_exchange'},
           {'goal':'isolate','compact':True},{'start':'capsule_site'},
           {'verification':'dc_pt_sparse_correction'},{'base':'fifo_checker_d5_v1','goal':'detect'}]


def benchmark():
    observers = dict(module=sha(__file__),single=sha(pool.__file__),batch=sha(batch.__file__))
    runs = []
    first = None
    for method in ['batch','single','single','batch']:
        t = perf_counter()
        values = (batch.select(QUERIES) if method=='batch' else [list(pool.catalog(**q)) for q in QUERIES])
        elapsed = perf_counter()-t
        digest = ordered_hash(values)
        if first is None:
            first = values
        require(values==first,'Query scope changed during comparison')
        runs.append(dict(method=method,wall_seconds=elapsed,sha256=digest))
    return dict(sources=observers,queries=QUERIES,counts=list(map(len,first)),runs=runs,
                scope='Sequential filtering in one process. Same ordered complete rows per filter. '
                      'Catalog construction included. No solver, scoring, build or audit speedup inferred.')


if __name__=='__main__':
    print(json.dumps(benchmark(),indent=2))
