"""Derive bounded stimulus problems. No solver, commercial tool or admission issued."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from task_families.diagnostics_v1.generate import describe, read, sha, ROOT
from task_families.diagnostics_v1.bank import implementations, sources
from task_families.diagnostics_v1.bench import render
from task_families.diagnostics_v1.objects import parse, controls
from task_families.diagnostics_v1.oracle import witness


def candidate(c, goal):
    rows=witness(c,goal)
    if parse(c,json.dumps(rows).encode())!=rows:
        raise ValueError('Driver cannot represent proposed witness')
    hashes=implementations(c)
    if len(set(hashes.values()))!=len(hashes):
        raise ValueError('Duplicate implementation')
    dependencies=sources(c)
    for f in ('scripts/diagnostic_candidates_v1.py','task_families/diagnostics_v1/generate.py',
              'task_families/ahb_to_apb_v1/bridge.sv.in'):
        dependencies[f]=sha(ROOT/f)
    spec=describe(c,goal)
    bank=render(c,rows,'public')
    meta=dict(base_task_id=c['task_id'],goal=goal,status='candidate_only',
              witness_length=len(rows),controls=controls(c),sources=dependencies,
              spec_sha256=sha256(spec.encode()).hexdigest(),implementations=hashes,
              witness_bank_sha256=sha256(bank).hexdigest())
    return meta,{'spec.md':spec.encode(),'tests.json':b'[]\n','trusted/witness.sv':bank,
                 'trusted/contract.json':json.dumps(c,indent=2).encode()}


def produce(contracts,out):
    out.mkdir(parents=True)
    counts={'objects':len(contracts),'candidates':0,'declined':0}
    reports=[]
    for c in contracts:
        controls(c)
        goals=['detect','isolate']
        if 'depth' in c:
            goals.append('shortest_exchange')
        for goal in goals:
            try:
                meta,files=candidate(c,goal)
            except ValueError as exc:
                reports.append(dict(base=c['task_id'],goal=goal,reason=str(exc)))
                counts['declined']+=1
                continue
            folder=out/c['task_id']/goal
            (folder/'trusted').mkdir(parents=True)
            for name,data in files.items():
                (folder/name).write_bytes(data)
            manifest=folder/'trusted/candidate.json'
            manifest.write_text(json.dumps(meta,indent=2)+'\n')
            reports.append(dict(base=c['task_id'],goal=goal,manifest_sha256=sha(manifest),
                                faults=meta['controls'],witness_length=meta['witness_length']))
            counts['candidates']+=1
    (out/'index.json').write_text(json.dumps(dict(counts=counts,attempts=reports),indent=2)+'\n')
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('objects',type=Path,help='JSON array of validated contracts')
    p.add_argument('out',type=Path,help='Fresh trusted output directory')
    args=p.parse_args()
    print(produce(read(args.objects),args.out))
