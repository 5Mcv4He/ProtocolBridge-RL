"""Attempt five independent substitutions on copies of actual admission evidence."""
from pathlib import Path
import json,tempfile,copy
from environment.ahb_router_admission_v1 import read,write_new,validate
from environment.material_consumer_qualification_v6 import validate as sdk
import argparse
ap = argparse.ArgumentParser()
for arg in ('admission','other_session','qualification','config','out'):
    ap.add_argument(arg)
args=ap.parse_args()
config=args.config
proof=read(args.qualification)
a=read(args.admission)
if read(Path(args.other_session)/'freeze.json')['package_sha256'] == a['package_manifest_sha256']:
    raise ValueError('A different Session proof is required')
validate(args.admission,config)
sdk(args.qualification,config,'ahb_router_v1')
results=[]
with tempfile.TemporaryDirectory() as t:
 for name,x,modify,check in [
  ('missing_sources',a,lambda r:r['sources'].pop('environment/ahb_router_backend_v1.py'),lambda f:validate(f,config)),
  ('target_count_substitution',a,lambda r:r.update(session=str(Path(args.other_session).resolve())),lambda f:validate(f,config)),
  ('wrong_grade_archive',a,lambda r:r['grade_archives'].pop(),lambda f:validate(f,config)),
  ('missing_consumer_evidence',proof,lambda r:r['evidence_files'].pop(next(iter(r['evidence_files']))),lambda f:sdk(f,config,'ahb_router_v1')),
  ('misreported_model_calls',proof,lambda r:r.update(model_inference_requests=1),lambda f:sdk(f,config,'ahb_router_v1'))]:
  altered=copy.deepcopy(x);modify(altered)
  f=Path(t)/(name+'.json')
  write_new(f,altered)
  try:check(f)
  except ValueError as e:results.append(dict(challenge=name,reason=str(e)))
  else:raise ValueError('Accepted corrupt evidence')
print(results)
write_new(args.out,dict(schema='routed-receipt-challenges-v1',results=results))
