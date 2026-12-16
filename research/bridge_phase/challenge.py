"""Matched random-walk controls and the incremental value of directed extensions."""
import json
from .generate import controls, independent_schedule
from .checker import check_path, compile_table, independent


def review():
    bank={k:compile_table(json.dumps(r).encode()) for k,r in controls().items()}
    counts={name:dict(random_only=0,extended=0) for name in bank}
    for seed in range(32):
        paths=independent_schedule(seed)
        assert len(paths)==396
        for name,table in bank.items():
            correct=[independent(w)==check_path(table,w) for w in paths]
            counts[name]['random_only']+=int(all(correct[192:]))
            counts[name]['extended']+=int(all(correct))
    return counts


if __name__=='__main__':
    print(json.dumps(review(),indent=2))
