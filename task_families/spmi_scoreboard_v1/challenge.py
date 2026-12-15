"""Challenge the unknown-state guard on identical source and one development capture."""
from hashlib import sha256
import json
from pathlib import Path

from environment.activity_feedback_v1 import ShortJob
from environment.ahb_admission_v1 import write_new
from task_families.diagnostics_v3.pool import ROOT, HOME, require, read, sha
from task_families.serial_assertions_v1.captures import check
from task_families.register_probes_v1.bank import FILES, JOB
from .score import schedule, render, audit
from .gate import acquire, controls, dependencies


def run(workspace, config, before):
    rows, receipt = acquire(workspace/'probe1')
    raw, = [body for name,_,body,_ in controls() if name=='unknown']
    plan = dict(probe=receipt,script=sha(__file__),source=sha256(raw).hexdigest(),dependencies=dependencies(),
                scope='Development capture only. Control omits known. Toggle complement on unknown reads alone. '
                      'Expect zero alarms on unknown bytes before, one per pair after. Two builds, two simulations.')
    path = HOME/'unknown-plan.json'
    if not path.exists():
        write_new(path,plan)
    require(read(path)==plan,'Changed challenge')
    tr = ShortJob(config)
    cfg = {k:tr.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    results = []
    for toggle in (False,True):
        events = schedule(rows,challenge_unknown=toggle)
        code, vectors = render(raw,events)
        files = {n:(ROOT/n).read_bytes() for n in FILES}
        files.update({'bank.sv':code,'drive.hex':vectors,'candidate.sv':raw,
                      'config.json':json.dumps(cfg,sort_keys=True).encode()})
        out = workspace/('unknown-'+str(int(toggle)))
        identity = dict(plan=sha(path), toggle=toggle, files={n:sha256(v).hexdigest() for n,v in files.items()})
        if not out.exists():
            before()
            out.mkdir()
            tr.launch(files,JOB,[],out,identity)
            tr.collect(out,[*files,'grade'],identity)
        root, proof = check(out,JOB,files)
        require(read(root/'request.json')['identity']==identity
                and all((root/n).read_bytes()==v for n,v in files.items()), 'Changed execution')
        result = audit((root/'grade/simulation.log').read_text(),events)
        results.append(dict(proof,**result,complement=toggle))
    write_new(HOME/'unknown.json',dict(plan=sha(path),jobs=results))
    require([r['false_alarms'] for r in results]==[0,receipt['unknown']]
            and [r['reward'] for r in results]==[1,0], 'Challenge failed')
