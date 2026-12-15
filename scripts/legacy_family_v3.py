"""Reconstruct and challenge three historical bridge evaluators with their own checkers."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from scripts.legacy_material_v1 import ROOT, git
from task_families.diagnostics_v3.pool import HOME, require, read, sha
from environment.ahb_admission_v1 import write_new

TARGETS = {
    '002': ('2301d05d1985759b1b37cf3606e6437825c4b260', 'bad_wrong_read_mux'),
    '003': ('49d92e109b078a61068344222fb8b9defa0bdaec', 'bad_early_credit'),
    '004': ('e290ff61ad6c9404c93bce3721b595ed60e8cb4a', 'bad_response_order')
}


def quality(key):
    return ROOT/f'experiments/task{key}-v1/quality'


def recover(key, workspace, create=False):
    folder = workspace.resolve()/key/'frozen'
    files = read(quality(key)/'freeze.json')['files']
    if create:
        folder.mkdir(parents=True)
    for n, h in files.items():
        path = folder/n
        require(path.resolve() == path and folder in path.parents, 'Unsafe path')
        if create:
            data = git('show', TARGETS[key][0]+':'+n)
            require(sha256(data).hexdigest() == h, 'Revision mismatch')
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(data)
        require(sha(path) == h, 'Unmatched source')
    require({str(f.relative_to(folder)) for f in folder.rglob('*') if f.is_file()} == set(files),
            'Unexpected snapshot contents')
    return folder


def plan(config):
    cohorts = {}
    for key, (rev, bad) in TARGETS.items():
        freeze = quality(key)/'freeze.json'
        cohorts[key] = dict(commit=rev, freeze=sha(freeze), files=len(read(freeze)['files']),
                            controls={k:sha(quality(key)/k/'result.json') for k in ('reference', bad)})
    return dict(script=sha(__file__), cohorts=cohorts, config=sha(config),
                window=sha(HOME/'window.json'), max_simulations=140, max_builds=6, timeout_per_grade=1000,
                scope='Full frozen campaigns, separate builds, no credit from old results. Stop on discrepancy. '
                      'Functional recovery controls only. Not unrestricted native solver eligibility.')


# Only trusted, hash-pinned controller modules enter this interpreter.
COMMAND = r"""
from importlib import import_module
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path.cwd()))
key,seed,control,dest,mode,first=sys.argv[1:]
m=import_module('verifier.task'+key+'.campaign')
src=Path('fixtures/task'+key)/(control+'.sv')
out=Path(dest)
cases=m.suite(False,int(seed))
if first:cases.sort(key=lambda c:c["name"]!=first)
if len(cases)!={'002':26,'003':21,'004':23}[key]:
    raise ValueError('Unexpected scenario count')
if mode=='run':
    m.grade(src,out,cases=cases,seed=int(seed))
    sys.exit()
def check(x):
    if not x:raise ValueError('Failed frozen campaign replay')
check(json.loads((out/'cases.json').read_text())==cases)
scores=[]
for c in cases:
    p=out/c['name']
    r=json.loads((p/'result.json').read_text())
    if key=='002':
        text=''.join('%d %08x %08x %x %d %d %d %d %d %d %d\n'%tuple(row) for row in c['rows'])
    else:
        text='%d %d %d\n'%(c.get('reset_stage',0),len(c['rows']),len(c.get('recovery',[])))
        text+=''.join('%d %08x %08x %x %d %d %d %d %d %d\n'%tuple(row) for row in c['rows']+c.get('recovery',[]))
    check((p/'vectors.txt').read_text()==text)
    observed=m.interpret((p/'simulation.log').read_text(),r['simulation_exit'],c)
    observed.update(name=c['name'],requirements=c['requirements'])
    check(observed==r)
    scores.append(r)
    if r['reward']!=1:break
if scores[-1]['reward']==1:
    check(len(scores)==len(cases))
    if key=='002':
        required={'target=%d strobe=%d order=%d error=%d wait=%d stall=%d'%(t,s,o,e,w,b)
                  for t in range(3) for s in range(16) for o in range(3) for e in range(2) for w in range(3) for b in range(2)}
        check(required<={x for r in scores if r['name'].startswith('strobe_cross') for x in r['cross_bins']})
    else:
        check(m.REQUIRED_BINS<={x for r in scores for x in r['coverage_bins']})
print(json.dumps(scores))
"""


def command(key, folder, control, mode):
    seed = read(quality(key)/'freeze.json')['seed']
    return [sys.executable, '-I', '-B', '-c', COMMAND, key, str(seed), control, str(folder), mode,
            read(quality(key)/control/'result.json').get('failed_case','')]


def verify(key, workspace, control):
    src = recover(key, workspace)
    out = src.parent/control
    original = read(quality(key)/control/'result.json')
    r = read(out/'result.json')
    h = sha(src/f'fixtures/task{key}/{control}.sv')
    inputs = {p.name:sha(p) for p in (src/f'verifier/task{key}').glob('*.sv')}
    require(h == r['source_sha256'] == sha(out/'bridge.sv')
            and r['compile_exit'] == 0 and r['public'] is False
            and sha(out/'cases.json') == r['suite_sha256'] == original['suite_sha256']
            and read(out/'runtime.json')['inputs'] == read(out/'backend.json')['inputs'] == dict(inputs, candidate=h),
            'Unbound campaign')
    rows = json.loads(subprocess.check_output(command(key,out,control,'replay'), cwd=src,timeout=40))
    require(rows == r['cases'] and r['reward'] == rows[-1]['reward'] == original['reward']
            and r['category'] == rows[-1]['category'] == original['category']
            and [c['name'] for c in rows] == [c['name'] for c in original['cases']], 'Unexpected functional result')
    logs = []
    for row in rows:
        log = out/row['name']/'simulation.log'
        require(re.findall(r'Compiler version (\S+); Runtime version (\S+);', log.read_text()) ==
                [('O-2018.09-SP2_Full64',)*2], 'Tool mismatch')
        logs.append(sha(log))
    if control == 'reference':
        require(r['reward']==1 and r['verification_complete'] and r['functional_cross']==original['functional_cross']
                and not r['functional_cross']['missing'], 'Incomplete controls')
    else:
        require(r['reward']==0 and (rows[-1]['failures'] or rows[-1]['timing_failures']),
                'No specific functional or timing rejection')
    return dict(source=h, suite=r['suite_sha256'], logs=sha256(json.dumps(logs).encode()).hexdigest(),
                result=sha(out/'result.json'), category=r['category'], reward=r['reward'], cases=len(rows),
                checked=sum(v.get('scoreboard',{}).get('checked',0) for v in rows),
                aborted=sum(v.get('scoreboard',{}).get('aborted',0) for v in rows),
                coverage=r.get('functional_cross'), failed_case=r.get('failed_case'),
                seconds=read(src.parent/(control+'-elapsed.json'))['seconds'])


def launch(key, workspace, config, before):
    frozen = read(HOME/'family-plan.json')
    require(frozen == plan(config) and not {'compile_cache','variant'} & read(config).keys(), 'Plan mismatch')
    src = recover(key, workspace)
    jobs = {}
    for control in frozen['cohorts'][key]['controls']:
        out = src.parent/control
        if not out.exists():
            before()
            start = time.monotonic()
            with (src.parent/(control+'.log')).open('xb') as f:
                subprocess.run(command(key,out,control,'run'),cwd=src,stdout=f,stderr=subprocess.STDOUT,
                               check=True,timeout=frozen['timeout_per_grade'],
                               env=dict(PATH=os.environ['PATH'],HOME=os.environ['HOME'],PB_CONFIG=str(config.resolve())))
            write_new(src.parent/(control+'-elapsed.json'),dict(seconds=time.monotonic()-start))
        jobs[control] = verify(key, workspace, control)
    require(frozen == plan(config), 'Configuration changed')
    return dict(jobs=jobs, plan=sha(HOME/'family-plan.json'))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('key', choices=TARGETS)
    cli.add_argument('workspace', type=Path)
    cli.add_argument('--restore', action='store_true')
    args = cli.parse_args()
    if args.restore:
        recover(args.key,args.workspace,True)
    else:
        for label in ('reference', TARGETS[args.key][1]):
            print(json.dumps(verify(args.key,args.workspace,label)))
