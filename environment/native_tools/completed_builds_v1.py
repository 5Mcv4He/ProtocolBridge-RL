"""Remove only completed, archived grader builds; retain all scoring evidence."""
import json
import re
import shlex
from pathlib import Path
from environment.frozen_eda_job_v1 import Transport,sha
from environment.native_tools.package_batch import evidence_files


def prune(episode,config):
    episode=Path(episode);t=Transport(config)
    result=json.loads((episode/'result.json').read_text())
    if not result.get('solver_stop_confirmed'):raise ValueError('Solver stop required')
    if not (episode/'completion.json').exists():raise ValueError('Sealed episode required')
    seal=json.loads((episode/'completion.json').read_text())
    if seal.get('result_sha256')!=sha(episode/'result.json') or seal.get('evidence_files')!=evidence_files(episode):raise ValueError('Sealed evidence changed')
    items=[]
    for d in list((episode/'session').glob('public-*'))+[episode/'session/terminal',episode/'reserved-evaluation']:
        if not (d/'deployment.json').exists():continue
        dep=json.loads((d/'deployment.json').read_text());release=dep['release'];prefix=t.cfg['remote_root']+'/engineering-job-'
        if not release.startswith(prefix) or not re.fullmatch('[0-9a-f]{32}',release[len(prefix):]):raise ValueError('Unexpected cleanup namespace')
        job=json.loads((d/'job.json').read_text())
        if job['status']!='finished' or job['exit_code']!=0:raise ValueError('Only successful grader executions can be pruned')
        items.append(dict(release=release,job=job,archive_sha256=sha(d/'evidence.tgz')))
    if not items:return dict(checked=0,removed=0)
    code="""import json,hashlib,shutil
from pathlib import Path
items=%r
for p in Path('/proc').glob('[0-9]*/comm'):
 try:assert p.read_text().strip() not in ('vcs','vcs1','simv','dc_shell','fm_shell')
 except FileNotFoundError:pass
checked=[]
for x in items:
 r=Path(x['release']);assert not r.is_symlink()
 assert json.loads((r/'.jobs/grade/state.json').read_text())==x['job']
 assert hashlib.sha256((r/'evidence.tgz').read_bytes()).hexdigest()==x['archive_sha256']
 p=r/'grade/build';assert not p.is_symlink() and not p.parent.is_symlink() and r.resolve() in p.resolve().parents
 checked.append(p)
before=shutil.disk_usage(str(checked[0].parent)).free;removed=0
for p in checked:
 if p.exists():shutil.rmtree(str(p));removed+=1
print(json.dumps(dict(checked=len(checked),removed=removed,free_before=before,free_after=shutil.disk_usage(str(checked[0].parent)).free,archived_evidence_preserved=True)))
"""%items
    return json.loads(t.remote('python3 -c '+shlex.quote(code),timeout=45))
