"""Compare fresh independent and shared builds without granting admission.

The caller supplies completed trusted evidence directories. Compare source,
stimulus bytes and parser-derived verdicts, not just a control-success counter.
Toolchain provenance and mechanism challenges are additional qualification work.
"""
import argparse
import hashlib
import json
from pathlib import Path
from task_families.apb_register_v1.results import simulation_result


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def compare(bank, baseline):
    bank,baseline=Path(bank),Path(baseline)
    manifest=read(bank/'manifest.json');shared=read(bank/'result.json');fresh=read(baseline/'result.json')
    if read(baseline/'manifest.json')!=manifest:
        raise ValueError('Different declared control sets')
    if shared['compile_exit']!=0 or len(shared['rows'])!=len(manifest['rows']) or len(fresh['rows'])!=len(manifest['rows']):
        raise ValueError('Incomplete paired execution')
    for name,digest in manifest['files'].items():
        p=Path(name)
        if p.is_absolute() or '..' in p.parts or sha(bank/p)!=digest:
            raise ValueError('Changed shared-build dependency')
    rows=[]
    for meta,a,b in zip(manifest['rows'],shared['rows'],fresh['rows']):
        i=meta['index'];c=meta['contract'];r=b['result'];directory=baseline/('fresh-%d'%i)
        if a['index']!=i or b['index']!=i or a['source_sha256']!=meta['source_sha256'] or r['source_sha256']!=meta['source_sha256']:
            raise ValueError('Control identity differs')
        if sha(directory/'candidate.sv')!=meta['source_sha256'] or sha(bank/('vectors-%d.txt'%i))!=sha(directory/'vectors.txt') or r['input_sha256']!=sha(directory/'vectors.txt'):
            raise ValueError('Actual source or stimulus differs')
        # Both paths use the same conservative parser and exact activity counts.
        args=(meta['transfers'],meta['resets'],meta['transfers']*c['wait_cycles'],len(c['registers']))
        # Missing process status is incomplete evidence, never inferred PASS.
        if r['compile_exit']!=0 or r['simulation_exit']!=0 or a.get('simulation_exit')!=0:
            raise ValueError('Fresh path did not complete tool execution')
        sa=simulation_result((bank/('simulation-%d.log'%i)).read_text(),a['simulation_exit'],*args)
        sb=simulation_result((directory/'simulation.log').read_text(),r['simulation_exit'],*args)
        if sa!=a['outcome'] or any(r.get(k)!=v for k,v in sb.items()) or sa!=sb:
            raise ValueError('Replayed verdict/activity mismatch')
        good=sa['reward']==1 if meta['positive'] else sa['reward']==0 and sa['category'] in ('transaction_functional_error','protocol_timing_error')
        if not good:raise ValueError('Invalid positive/negative control outcome')
        rows.append(dict(index=i,task_id=meta['task_id'],source_sha256=meta['source_sha256'],input_sha256=r['input_sha256'],positive=meta['positive'],outcome=sa))
    return dict(schema='register-shared-build-comparison-v1',rows=rows,controls=len(rows),
                fresh_compile_count=len(rows),shared_compile_count=1,
                fresh_compile_wall_seconds=sum(x['result']['compile_wall_seconds'] for x in fresh['rows']),
                shared_compile_wall_seconds=shared['compile_wall_seconds'],
                fresh_wall_seconds=fresh['wall_seconds'],shared_wall_seconds=shared['wall_seconds'],
                qualification=False,limitations=['One fixed-order paired measurement; no stable speedup estimate','Trusted-control banking only; arbitrary Agent submissions not supported','Resource and runtime qualifications are separate'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('bank');p.add_argument('baseline');a=p.parse_args()
    print(json.dumps(compare(a.bank,a.baseline),indent=2))
