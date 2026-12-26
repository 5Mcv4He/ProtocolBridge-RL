"""Portable, content-pinned research projections. Raw receipts stay on the operator side."""
import gzip
from hashlib import sha256
import json
from pathlib import Path

from research.phase_vi.assets import require

ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-vii'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, rows):
    raw = b''.join((json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False,
                              separators=(',',':'))+'\n').encode() for row in rows)
    path.parent.mkdir(exist_ok=True,parents=True)
    data = gzip.compress(raw,mtime=0)
    if path.exists():
        require(gzip.decompress(path.read_bytes())==raw, 'Historical export changed')
    else:
        with path.open('xb') as stream:
            stream.write(data)


def load(name, root=ROOT):
    path = root/(name+'.ndjson.gz')
    require(path.parent==root and digest(path)==json.loads((root/'pins.json').read_text())[path.name],
            'Broken evidence digest')
    with gzip.open(path,'rt',encoding='utf-8') as stream:
        yield from map(json.loads,stream)


def seal(root):
    with (root/'pins.json').open('x') as f:
        json.dump({p.name:digest(p) for p in sorted(root.glob('*.ndjson.gz'))},f,indent=2)
        print(file=f)
