"""Start once or collect the existing routed-controls job. Never starts a model."""
import argparse
import json
import shlex
from pathlib import Path

from environment.frozen_eda_job_v1 import Transport, save
from .audit import audit
from .campaign import ROOT, SOURCES, read, sha, generate, conditions


def start(contract, directory, transport):
    t = transport
    check = """import shutil,sys
from pathlib import Path
available=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])
if available < 1024**2 or shutil.disk_usage(sys.argv[1]).free < 4*1024**3:
    raise RuntimeError('Insufficient resources')
"""
    t.remote('python3 -c '+shlex.quote(check)+' '+shlex.quote(t.cfg['remote_root']))
    entry = t.remote('sha256sum '+shlex.quote(t.cfg['eda_env_script'])).decode().split()[0]
    if entry != t.cfg['environment_entry_sha256']:
        raise ValueError('Tool environment changed')
    out = Path(directory)
    out.mkdir(parents=True,exist_ok=False)
    p = out/'package'
    m = generate(contract,p)
    files = {n:(ROOT/n).read_bytes() for n in SOURCES+['environment/durable_job.py']}
    files.update({'package/'+str(f.relative_to(p)):f.read_bytes() for f in p.rglob('*') if f.is_file()})
    files['config.json'] = json.dumps({k:t.cfg[k] for k in ('eda_env_script','ahb','apb')},indent=2).encode()
    design = dict(schema='ahb-router-controls-plan-v1',contract=contract,
                  sources={n:sha(ROOT/n) for n in SOURCES},manifest=sha(p/'manifest.json'),
                  models=0,max_compiles=1,
                  max_simulations=sum(len(conditions(x,m['targets'])) for x in m['controls'])+2,
                  max_seconds=1800,concurrency=1,
                  stop='First unexpected verdict, environment failure, source drift or budget exhaustion. No automatic retries.')
    save(out/'design.json',design)
    files['design.json'] = (out/'design.json').read_bytes()
    t.launch(files,'task_families.ahb_router_v1.campaign',
             ['package','config.json','controls','--max-seconds','1800'],out,identity(out))


def identity(out):
    return dict(role='routed_controls',design=sha(out/'design.json'),models=0)


def recover(directory, transport):
    out = Path(directory)
    _,state,_ = transport.collect(out,['design.json','package','config.json','controls'],identity(out),max_wait=1900)
    if state.get('exit_code')!=0:
        raise RuntimeError('Controls stopped, inspect preserved evidence')
    report = audit(out,transport.config)
    path = out/'functional.json'
    if path.exists() and read(path)!=report:
        raise ValueError('Existing report differs')
    if not path.exists():
        save(path,report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('config')
    parser.add_argument('directory')
    parser.add_argument('--start',metavar='CONTRACT',help='Only for a new job. Omit to collect.')
    args=parser.parse_args()
    transport=Transport(args.config)
    if args.start:
        start(read(args.start),args.directory,transport)
    report=recover(args.directory,transport)
    print(json.dumps(dict(controls_verified=True,admitted=False,task_id=report['contract']['task_id'],
                          seconds=report['wall_seconds'])))
