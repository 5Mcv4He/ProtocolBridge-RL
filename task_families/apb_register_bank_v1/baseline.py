import json,time,hashlib
from pathlib import Path
from task_families.apb_register_v1.campaign import grade
m=json.loads(Path('manifest.json').read_text());start=time.monotonic();rows=[]
for r in m['rows']:
 if time.monotonic()-start+750>1800:raise SystemExit('remaining budget insufficient')
 src=Path('sources/%d.sv'%r['index']);assert hashlib.sha256(src.read_bytes()).hexdigest()==r['source_sha256']
 result=grade(r['contract'],src,'fresh-%d'%r['index'],'config.json',m['seed'],m['random_count'])
 ok=result['reward']==1 if r['positive'] else result['reward']==0 and result['category'] in ('transaction_functional_error','protocol_timing_error')
 rows.append(dict(index=r['index'],task_id=r['task_id'],source_sha256=r['source_sha256'],result=result,accepted=ok))
 Path('result.json').write_text(json.dumps(dict(rows=rows,wall_seconds=time.monotonic()-start),indent=2));print(r['index'],ok,flush=True)
 if not ok:raise SystemExit(2)
