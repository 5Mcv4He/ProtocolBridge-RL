"""Independent compilation of finite APB register controls, without admission.

Only locally generated, trusted material packages belong in this runner.
The manifest binds inputs; it is not a signature authorizing arbitrary code.
Functional mutations must fail through a functional or timing checker.
"""
import argparse
import hashlib
import json
import time
import shutil
from pathlib import Path
from task_families.apb_register_v2.generate import inputs, DEPENDENCIES, ROOT
from task_families.apb_register_v2.campaign import grade


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,r):
    p=Path(p);tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(r,indent=2)+'\n');tmp.replace(p)


def accepted(result,positive):
    if positive:return result.get('reward')==1 and result.get('verification_complete') is True
    return result.get('reward')==0 and result.get('category') in ('transaction_functional_error','protocol_timing_error')


def run(package,out,config,seed=37,random_count=24,max_seconds=2400):
    package=Path(package).resolve();out=Path(out).resolve();config=Path(config).resolve()
    if type(max_seconds)!=int or not 120<=max_seconds<=3600:raise ValueError('Bounded job duration required')
    c,meta=inputs(package);out.mkdir(parents=True,exist_ok=False)
    sources=[Path(__file__)]+[ROOT/n for n in DEPENDENCIES]
    freeze=dict(schema='apb-register-control-freeze-v2',manifest_sha256=sha(package/'manifest.json'),
                config_sha256=sha(config),sources={str(p.resolve()):sha(p) for p in sources},
                controls={n:sha(package/n) for n in meta['references']+meta['negative_controls']},
                seed=seed,random_count=random_count,max_seconds=max_seconds,compile_reuse=False)
    save(out/'freeze.json',freeze);start=time.monotonic();rows=[];reason=None
    for i,name in enumerate(meta['references']+meta['negative_controls']):
        # A grade is bounded by 600s compilation +120s simulation and margin.
        if time.monotonic()-start+750>max_seconds:reason='remaining_grade_budget';break
        if shutil.disk_usage(str(out)).free<4*1024**3:reason='storage_floor';break
        if sha(package/'manifest.json')!=freeze['manifest_sha256'] or sha(config)!=freeze['config_sha256'] or any(sha(p)!=h for p,h in freeze['sources'].items()):
            raise ValueError('Frozen execution dependency changed')
        inputs(package)
        positive=i<len(meta['references']);label='control-%02d'%i
        r=grade(c,package/name,out/label,config,seed,random_count)
        if r['source_sha256']!=freeze['controls'][name]:raise ValueError('Grade source differs from frozen control')
        ok=accepted(r,positive)
        rows.append(dict(label=label,source=name,positive=positive,accepted=ok,
                         reward=r['reward'],category=r['category'],verification_complete=r['verification_complete'],
                         result_sha256=sha(out/label/'result.json'),source_sha256=r['source_sha256'],
                         wall_seconds=r['wall_seconds']))
        save(out/'progress.json',rows);print(json.dumps(rows[-1]),flush=True)
        if not ok:reason='control_outcome_requires_review';break
    passed=len(rows)==len(freeze['controls']) and all(r['accepted'] for r in rows)
    result=dict(schema='apb-register-control-results-v2',task_id=c['task_id'],controls_passed=passed,
                admitted=False,rows=rows,stopped_reason=reason,freeze_sha256=sha(out/'freeze.json'),
                wall_seconds=time.monotonic()-start,scope='Functional controls only; runtime, information boundary and task admission remain separate.')
    save(out/'result.json',result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('package');p.add_argument('out');p.add_argument('config')
    p.add_argument('--max-seconds',type=int,default=2400);a=p.parse_args()
    r=run(a.package,a.out,a.config,max_seconds=a.max_seconds);raise SystemExit(0 if r['controls_passed'] else 1)
