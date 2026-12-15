"""Fix six slots, four bases. Vary the objective, never use reserved outcomes."""
from .oracle import witness


def baskets(objects, mapping_failure, collision_failure):
    keys = sorted(objects)
    ahb, = [k for k in keys if 'base' in objects[k]]
    fifo, = [k for k in keys if 'depth' in objects[k]]
    plain, mixed = sorted([k for k in keys if 'registers' in objects[k]],
                          key=lambda k:len(objects[k]['registers']))
    if len(keys)!=4:
        raise ValueError('Expected one finite study block')
    candidates = {k:['detect','isolate'] for k in keys}
    candidates[fifo].append('shortest_exchange')
    cost = {(k,g):len(witness(objects[k],g)) for k in keys for g in candidates[k]}
    first = [(k,'detect') for k in keys]
    # Baseline covers three deliverables. Cheap proxy counts sufficient stimulus rows.
    coverage = first+[(fifo,'shortest_exchange'),(plain,'isolate')]
    short = first+sorted([p for p in cost if p not in first],key=lambda p:(cost[p],p))[:2]
    target = coverage.copy()
    if mapping_failure:
        target[target.index((ahb,'detect'))] = (ahb,'isolate')
    if collision_failure:
        for k in (mixed,fifo):
            target[target.index((k,'detect'))] = (k,'isolate')
    return dict(domain=candidates,coverage=coverage,short_witness=short,
                failure_guided=target,public_mapping_failure=mapping_failure,
                public_signature_collision=collision_failure)
