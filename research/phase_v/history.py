"""Streaming predecessor material index without loading all transcripts into memory."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import json

from research.phase_ii.audit import fingerprint
from research.phase_iv6 import scorecard
from research.phase_iv6.coverage import digest,freeze,read,require

PIN = 'f5902bf53b164fc78a6e1eacc492f01e1f659b3afdb204ca1a4e022373472972'


def documents(base):
    yield json.loads(Path('experiments/phase-iv/coverage-finish.json').read_bytes())
    sources = [base/'combined/records.jsonl',base/'study/study.jsonl',base/'released/study.jsonl']
    for name in ('phase-iv','phase-iv5','phase-iv6'):
        sources.extend(sorted((Path('experiments')/name).rglob('*.jsonl')))
    for path in sources:
        for doc in read(path):
            if not isinstance(doc,dict):
                break
            record = doc.get('record',doc)
            if not isinstance(record,dict) or 'trace' not in record:
                break
            yield record


def edits(doc):
    return [fingerprint(x['action']['content']) for x in doc['trace']
            if x['executed'] and x['action']['tool']=='edit']


def materials(base,ledger):
    require(digest(ledger)==scorecard.LEDGER,'Unexpected prior ledger')
    old = {r['trial']:r for r in read(ledger) if r['joint']}
    found = {}
    for doc in documents(base):
        key = doc.get('trial') or doc.get('slot',{}).get('trial')
        if key not in old:
            continue
        r = old[key]
        versions = edits(doc)
        if r['submitted']:
            require(fingerprint(doc['submission'])==r['source'],'Unbound prior file')
        unchanged = sum(a==b for a,b in zip(versions,[r['initial']]+versions))
        n = r.get('edits')
        require(n in (None,len(versions),len(versions)-unchanged),'Unexplained edit count')
        # When both counts coincide, this comparison says nothing about convention.
        status = ('unknown' if n is None else 'same_count' if not unchanged else
                  'includes_rewrites' if n==len(versions) else 'excludes_rewrites')
        item = dict(trial=key,edits=versions,unchanged=unchanged,accounting=status)
        require(found.setdefault(key,item)==item,'Incompatible repeated export')
    require(found.keys()==old.keys(),'Missing predecessor evidence')
    return [found[t] for t in sorted(found)]


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path,help='Parent of combined, study, released')
    p.add_argument('ledger',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    docs = materials(a.base,a.ledger)
    print(Counter(d['accounting'] for d in docs))
    sig = freeze(a.out,docs)
    print(sig)
    require(sig==PIN,'History changed')
