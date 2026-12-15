"""Post-hoc stress capture for fixed historical AXI-Lite deliveries. Never reassign a reward."""
from hashlib import sha256
from pathlib import Path
import json
import re

from research.bridge_acceptance import controls
from research.cross_model_v1 import registry
from task_families.legacy_repair_v1 import handoff as h
from task_families.legacy_repair_v1.source import ROOT, require, read, sha
from task_families.serial_assertions_v1.captures import check

BASE = Path('experiments/cross-model-v1')
TB = Path('research/bridge_sequence.sv')


def archived(manifest):
    historical = (BASE/'registry/history.jsonl').read_text().splitlines()
    data = {}
    for n, (entry,expected) in enumerate(registry.inventories(Path('.'),registry.INVENTORY,manifest)):
        if n:
            break
        for line,v in enumerate(registry.load_training(entry,expected),1):
            if v['task_id']!='axil_to_apb4_001' or not v.get('final_submission'):
                continue
            src = v['final_submission']
            old = json.loads(historical[line-1])
            require(old['episode']==v['episode_id'] and old['manifest']==expected and
                    old['line']==line and old['reward']==v['outcome']['reward'] and
                    old['spec']==sha('tasks/axil_to_apb4_001/spec.md'),'History differs')
            file = entry.parent/src['file']
            require(sha(file)==src['sha256'] and file.suffix=='.sv','Submitted file changed')
            data[str(line)] = file.read_bytes()
    return data


def inputs(manifest):
    current = {name:body.encode() for name,body in controls()}
    current.update(archived(manifest))
    return current


def design(manifest):
    return dict(scope='Legacy 001 from first archive, every recorded submission plus six controls. '
                'A bounded post-hoc pin challenge only, not a new model evaluation.',
                history=sha(BASE/'registry/history.jsonl'),manifest=sha(manifest),
                sources={k:sha256(v).hexdigest() for k,v in inputs(manifest).items()},
                bench=sha(TB),max_builds=27,concurrency=1,requests=0)


def acquire(raw, label, plan, cfg, folder, launch):
    require(plan==read(BASE/'sequence-plan.json') and sha(TB)==plan['bench']
            and plan['sources'][label]==sha256(raw).hexdigest(),'Unreviewed candidate or bench')
    driver = h.ShortJob(cfg)
    settings = {key:driver.cfg[key] for key in ('eda_env_script','environment_entry_sha256')}
    files = {key:(ROOT/key).read_bytes() for key in h.FILES}
    files.update({'bank.sv':raw+b'\n'+TB.read_bytes(),'candidate.sv':raw,
                  'config.json':json.dumps(settings,sort_keys=True).encode()})
    identity = dict(source=plan['sources'][label],plan=sha(BASE/'sequence-plan.json'),
                    files={n:sha256(v).hexdigest() for n,v in files.items()})
    if launch:
        folder.mkdir(parents=True)
        driver.launch(files,h.JOB,[],folder,identity)
        driver.collect(folder,[*files,'grade'],identity)
    root,job = check(folder,h.JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/n).read_bytes()==content for n,content in files.items()),'Different build')
    logs = root/'grade/simulation.log'
    return dict(job,source=identity['source'],bank=identity['files']['bank.sv'],log=sha(logs)), logs
