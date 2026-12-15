"""Accept one redundant pair around a comparison, keeping the delivered SV byte-for-byte."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re

from environment.ahb_admission_v1 import write_new
from task_families.diagnostics_v3.pool import ROOT, read, require, sha
from task_families.spmi_scoreboard_v1 import bank, score, gate, task as old

HOME = ROOT/'experiments/activity-v4'
PLAN = HOME/'comparison-gate-plan.json'
REPORT = HOME/'comparison.json'
RUNNER = 'task_families.spmi_scoreboard_v2.profile'
TERM = rf"(?:{score.TERM}|\(\s*{score.COMPARE}\s*\))"
RULE = re.compile(rf"\s*assign\s+slot\s*=\s*{score.INDEX}\s*;\s*assign\s+alarm\s*=\s*{TERM}(?:\s*&&\s*{TERM}){{0,2}}\s*;\s*",re.ASCII)


def parse(raw):
    require(len(raw)<=256 and raw.isascii() and RULE.fullmatch(raw.decode('ascii')),'Out of scope')
    return raw


def isolate(module):
    spec = spec_from_file_location(module.__name__+'_compare',module.__file__)
    instance = module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


def dependencies():
    return {**bank.dependencies(),str(Path(__file__).resolve().relative_to(ROOT)):sha(__file__)}


# The renderer must parse the same syntax that the front end accepts.
backend, renderer = isolate(bank), isolate(score)
backend.parse = renderer.parse = parse
backend.dependencies = dependencies
backend.render = renderer.render
replay = backend.replay


def examples():
    rows = read(HOME/'L/results.json')['rows']
    require(len(rows)==2,'Missing original comparison')
    samples = {}
    for r in rows:
        origin = HOME/'L/exchange'/r['trial_id']
        require(sha(origin/'manifest.json')==r['manifest_sha256'],'Changed original exchange')
        for t in r['tests']:
            if t['status']!='INVALID':
                continue
            h = t['sha256']
            src = origin/'artifacts'/(h+'.txt')
            require(sha(src)==h and read(origin/'manifest.json')['files']['artifacts/'+src.name]==h,
                    'Wrong rejected file')
            raw = src.read_bytes()
            try:
                score.parse(raw)
            except ValueError:
                samples[h] = parse(raw)
            else:
                raise ValueError('Anchor was not rejected')
    require(len(samples)==2,'Unmatched historical forms')
    yield from gate.controls()
    for n,raw in enumerate(samples.values()):
        yield f'original{n}','public',raw,'pass'
        changed = raw.replace(b'!=',b'==')
        require(changed!=raw,'Absent comparison')
        yield f'inverted{n}','public',changed,'missed'
        yield f'unclosed{n}','public',raw.replace(b')',b''),'invalid'


def plan():
    return dict(sources=dependencies(),prior=sha(gate.RECEIPT),trials=sha(HOME/'L/results.json'),
                capture=sha(gate.CAPTURE),window=sha(HOME/'window.json'),config=read(gate.PLAN)['config'],
                expected=[dict(control=k,role=r,source=sha256(b).hexdigest(),target=t) for k,r,b,t in examples()],
                scope='Adaptive after L. Replay all frozen controls. Preserve original rejected bytes and '
                      'challenge the reversed sense and missing delimiter. Stop on discrepancy.',
                max_builds=14,max_simulations=14,model_starts=0)


def qualify(design, jobs):
    validator = isolate(gate)
    validator.plan = lambda config_hash: plan() if config_hash==read(gate.PLAN)['config'] else None
    validator.qualify(design,jobs)
    for exp,job in zip(design['expected'],jobs):
        if exp['target']=='invalid':
            require('archive' not in job and 'compile_exit' not in job,'Malformed checker ran')
        elif exp['control'].startswith('inverted'):
            require(job['false_alarms'] and job['missed'],'Missed comparison fault')


def execute(config,ledger,folder,before=None):
    design = read(PLAN)
    require(design==plan() and sha(config)==design['config'],'Different profile')
    grader = backend.Grader(config,read(ledger),read(gate.CAPTURE)['campaigns'])
    jobs = []
    for key,role,raw,_ in examples():
        src = folder/(key+'.sv')
        out = folder/key
        if before and not out.exists():
            before()
            folder.mkdir(parents=True,exist_ok=True)
            with src.open('xb') as f:
                f.write(raw)
            grader.grade(src,out,role)
        require(src.read_bytes()==raw,'Changed input')
        jobs.append(replay(grader,out,role,sha(src)))
    qualify(design,jobs)
    return dict(plan=sha(PLAN),jobs=jobs)


def bind(z):
    require(z['runtime']==RUNNER and read(PLAN)==plan() and read(REPORT)['plan']==sha(PLAN),
            'Unknown grammar')
    qualify(plan(),read(REPORT)['jobs'])
    require(all(z['source_files'][str(q.relative_to(ROOT))]==sha(q)
                for q in (Path(__file__).resolve(),PLAN,REPORT)), 'Profile not frozen')
    g = old.bind(dict(z,runtime=old.RUNNER))
    return backend.Grader(z['config'],g.bank,g.receipts)


def run(planfile,trial_id,out,sudo_password=None):
    g = bind(read(planfile))
    active = old.feedback.adapter(old.run_v4,None,g.goal,'category')
    active.graders = lambda key:(g.grade,lambda source,dest:g.grade(source,dest,'heldout'))
    return active.run(planfile,trial_id,out,sudo_password)


def check(folder):
    bind(read(Path(folder)/'freeze.json'))
    return old.check_native_replay_v4.check(folder)
