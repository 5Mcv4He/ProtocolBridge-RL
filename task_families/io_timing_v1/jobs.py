"""Generate only finite integer I/O constraints. No execution of a submitted script."""
from pathlib import Path
import json
from environment.activity_feedback_v1 import ShortJob
from task_families.diagnostics_v3.pool import require, ROOT, read, sha

HERE = Path(__file__).resolve().parent
MODULE = 'task_families.io_timing_v1.runner'
LIB = '3bfd6dc6041095c7a15815a6f95762fd24a19d6836cfbe7994515532b41caa89'
PORTS = ('a','b','y','z')
INPUTS = ['environment/durable_job.py','task_families/io_timing_v1/runner.py']
FROZEN = [HERE/'bridge.sv',HERE/'measure.tcl',ROOT/'environment/synthesis/dc.tcl',
          ROOT/'environment/synthesis/constraints.tcl']


def parse(raw):
    def unique(entries):
        require(len(dict(entries))==len(entries),'Duplicate port')
        return dict(entries)
    require(0<len(raw)<=512 and raw.isascii(),'Payload size or character set')
    limits = json.loads(raw.decode(),object_pairs_hook=unique)
    require(type(limits)==dict and set(limits)==set(PORTS),'Wrong ports')
    for pair in limits.values():
        require(type(pair)==list and len(pair)==2 and all(type(v)==int and abs(v)<=3000 for v in pair)
                and pair[0]<=pair[1],'Invalid delay pair')
    return limits


def render(raw):
    limits = parse(raw)
    lines = []
    for k in PORTS:
        direction = 'input' if k in ('a','b') else 'output'
        for mode,n in zip(('min','max'),limits[k]):
            lines.append(f'set_{direction}_delay -clock sample -{mode} {n/1000:.3f} [get_ports {k}]')
    return ('\n'.join(lines)+'\n').encode()


def bundle(raw,role,config):
    period = {'public':10,'terminal':8,'heldout':12}[role]
    conf = ShortJob(config).cfg
    files = {f:(ROOT/f).read_bytes() for f in INPUTS}
    files.update({f.name:f.read_bytes() for f in FROZEN})
    files['measure.tcl'] = files['measure.tcl'].replace(b'@PERIOD@',str(period).encode())
    files['selected.sdc'] = render(raw)
    files['constraints.json'] = raw
    files['job-config.json'] = json.dumps(dict(environment=conf['eda_env_script'],
            setup=conf['environment_entry_sha256'],library=LIB),sort_keys=True).encode()
    return files
