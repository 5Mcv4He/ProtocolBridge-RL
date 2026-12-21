"""Snapshot the pinned ledger and extract only solver-visible fields from sessions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil

PIN = '11415e197ac09b0657350839d8022413cb30b8037f1cd8af9d912a3efc95d690'

def digest(data):
    return sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()

def file_digest(path):
    """Bound peak memory independently of checkpoint/model file size."""
    h=sha256()
    with Path(path).open('rb')as stream:
        for block in iter(lambda:stream.read(4*1024**2),b''):
            h.update(block)
    return h.hexdigest()

def load(path):
    with Path(path).open() as f:
        yield from map(json.loads, f)

def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')

def documents(root):
    for path in sorted(root.rglob('*.jsonl')):
        for n, doc in enumerate(load(path)):
            if isinstance(doc, dict) and isinstance(doc.get('initial'), dict) and 'slot' in doc:
                yield path, n, doc
    for path in sorted(root.rglob('*.json')):
        try:
            doc = json.loads(path.read_text())
        except (ValueError, UnicodeError):
            continue
        if isinstance(doc, dict) and isinstance(doc.get('initial'), dict) and 'slot' in doc:
            yield path, 0, doc

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ledger_directory', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    ledger = a.ledger_directory/'ledger.jsonl'
    assert digest(ledger.read_bytes()) == PIN
    manifest, = load(a.ledger_directory/'manifest.jsonl')
    eligibility = a.ledger_directory/'eligibility.jsonl'
    assert manifest['ledger'] == PIN and digest(eligibility.read_bytes()) == manifest['uses']
    rows = list(load(ledger))
    assert len(rows) == 13220 and len({r['trial'] for r in rows}) == len(rows)
    index = {r['trial']: r for r in rows}
    decisions = {r['trial']: r for r in load(eligibility)}
    assert set(index) == set(decisions)
    for name in ('ledger.jsonl', 'eligibility.jsonl', 'manifest.jsonl'):
        shutil.copyfile(a.ledger_directory/name, a.out/name)
    found = {}
    duplicates = 0
    for path, n, doc in documents(Path('experiments')):
        trial = doc['slot'].get('trial')
        if trial not in index:
            continue
        r = index[trial]
        file = r.get('file')
        initial = doc['initial']
        if not file or not all(isinstance(initial.get(k), str) for k in ('spec.md', file)):
            continue
        assert digest(initial['spec.md']) == r['spec'], (trial, 'spec')
        assert digest(initial[file]) == r['initial'], (trial, 'initial')
        answer = doc.get('submission')
        if isinstance(answer, str) and r.get('source'):
            assert digest(answer) == r['source'], (trial, 'submission')
        # Do not export the hidden grader, terminal/reserved vectors or internal oracle.
        public = []
        for event in doc.get('trace', []):
            if event.get('executed') and event.get('observation_delivered'):
                public.append({k:event[k] for k in ('action','observation')})
        sample = dict(trial=trial, family=r.get('family'), task=r['task'],
                      group=r.get('joint'), parent=r.get('reference_trial', r.get('parent_trial')),
                      spec=initial['spec.md'], initial=initial[file], answer=answer,
                      file=file, public_trace=public, repair=r.get('repair', False),
                      candidate=decisions[trial]['outside_reserve'], reward=r.get('reward'),
                      reviewed=r.get('reviewed'), source=r.get('source'),
                      industrial_evidence=r.get('industrial_evidence'),
                      provenance=dict(file=str(path), line=n, file_sha256=None))
        if trial in found:
            assert all(found[trial][k] == sample[k] for k in
                       ('spec','initial','answer','source','family')), (trial, 'conflicting duplicate')
            duplicates += 1
        else:
            found[trial] = sample
    hashes = {}
    with (a.out/'visible.jsonl').open('x') as f:
        for trial, sample in sorted(found.items()):
            path = sample['provenance']['file']
            if path not in hashes:
                hashes[path] = digest(Path(path).read_bytes())
            sample['provenance']['file_sha256'] = hashes[path]
            f.write(json.dumps(sample, ensure_ascii=False)+'\n')
    positives = [s for s in found.values() if s['candidate']]
    report = dict(ledger=PIN, records=len(rows), reviewed=sum(bool(r.get('reviewed')) for r in rows),
                  original_success=sum(r.get('reward') == 1 for r in rows),
                  full_repairs=sum(bool(r.get('repair')) for r in rows),
                  outside_reserve=sum(d['outside_reserve'] for d in decisions.values()),
                  visible_records=len(found), duplicate_session_copies=duplicates,
                  recovered_candidates=len(positives),
                  missing_candidates=sorted(t for t,d in decisions.items() if d['outside_reserve'] and t not in found),
                  families=Counter(s['family'] for s in positives),
                  unique_answers=len({s['source'] for s in positives}),
                  files=hashes, visible_sha256=digest((a.out/'visible.jsonl').read_bytes()))
    dump(a.out/'audit.json', report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('files','missing_candidates')}))

if __name__ == '__main__':
    main()
