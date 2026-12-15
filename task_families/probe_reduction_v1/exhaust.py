"""Measure every ordered deletion of a successful model-authored bus probe."""
from hashlib import sha256
import json
from pathlib import Path
import re

from environment.activity_feedback_v1 import ShortJob
from research.trajectory_uses import load_training
from task_families.diagnostics_v1.bank import JOB, FILES, parse, render, audit, implementations
from task_families.diagnostics_v1.objects import LEGAL, controls, predict
from task_families.diagnostics_v3 import pool
from task_families.diagnostics_v3.pool import HOME, ROOT, require, sha, read
from task_families.serial_assertions_v1.captures import check

TRIALS = HOME/'E/results.json'
PLAN = HOME/'subsets-plan.json'
REPORT = HOME/'subsets.json'
GOAL = 'isolate'


def eligible():
    return [r['trial_id'] for r in read(TRIALS)['rows'] if r['outcome']['reward']==1]


def parent(eid):
    row, = [r for r in read(TRIALS)['rows'] if r['trial_id']==eid]
    meta,files,deps,z = pool.material(row['base_task_id'],GOAL)
    manifest = TRIALS.parent/'exchange'/eid/'manifest.json'
    record, = load_training(manifest,row['manifest_sha256'])
    result = row['grade_audit'][-1]
    path = manifest.parent/record['final_submission']['file']
    c = z['contract']
    require(row['grade_bound'] and result['evaluation_role']=='terminal' and result['verification_complete']
            and result['source_sha256']==record['final_submission']['sha256']==row['final_sha256']==sha(path)
            and result['reward']==record['outcome']['reward']==row['outcome']['reward']==1
            and meta['task_id']==row['task_id']==record['task_id'] and row['goal']==GOAL
            and 'depth' not in c and z['implementations']==implementations(c),'Unverified parent')
    for f in (Path(__file__).resolve(),TRIALS,manifest,path,ROOT/'task_families/serial_assertions_v1/captures.py'):
        deps[str(f.relative_to(ROOT))] = sha(f)
    return z,meta,files,deps,path,parse(c,path.read_bytes())


def subsequences(rows):
    for mask in range(1,1<<len(rows)):
        yield mask,[v for i,v in enumerate(rows) if mask>>i & 1]


def summarize(rows, wins):
    require(len(rows) in range(1,9) and len(wins)==2**len(rows)-1 and wins[-1]==1
            and all(x in (0,1) for x in wins),'Missing or contradictory outcomes')
    passing = [i for i,ok in enumerate(wins,1) if ok]
    size = min(i.bit_count() for i in passing)
    opt = [i for i in passing if i.bit_count()==size]
    losses = [(i,i|1<<j) for i in passing for j in range(len(rows))
              if not i>>j&1 and not wins[(i|1<<j)-1]]
    return dict(rows=len(rows),subsets=len(wins),passing=len(passing),minimum=size,
                minimum_masks=opt,add_one_losses=len(losses),first_loss=losses[0] if losses else None,
                results_sha256=sha256(bytes(wins)).hexdigest())


def expected(c,rows):
    devices = LEGAL+controls(c)
    wins = []
    for mask,seq in subsequences(rows):
        data = [predict(c,seq,k) for k in devices]
        require(data[0]==data[1],'Reference disagreement')
        wins.append(int(len(set(data))==len(devices)-1))
    return summarize(rows,wins)


def design():
    items = {}
    for eid in eligible():
        z,meta,_,deps,file,rows = parent(eid)
        c = z['contract']
        items[eid] = dict(task=meta['task_id'],source=sha(file),dependencies=deps,config=z['config_sha256'],
                          expected=expected(c,rows),bank=sha256(build(c,rows)).hexdigest())
    return dict(jobs=items,window=sha(HOME/'window.json'),scope='Post hoc, all successful E submissions. '
                'One VCS build and simulation per original, reset before every nonempty mask. '
                'All observed traces must match the independent predictors. No model, no reward changes.')


def build(c,rows):
    # Loop in simulation, without expanding the RTL per mask. Use exactly the same
    # transfer tasks and both legal implementations as independent terminal grading.
    src = render(c,rows,'terminal').decode()
    pre,body = src.rsplit('initial begin repeat(3) @(negedge clk); rst_n=1;\n',1)
    calls = body.split('$display("PB_DONE')[0].splitlines()
    require(len(calls)==len(rows) and len(calls)<=8 and pre.count('#20000 ')==1,
            'Changed stimulus template')
    text = [pre.replace('#20000 ', '#2000000 '),'integer mask, pos;',
            'initial begin',f'for(mask=1;mask<{1<<len(rows)};mask=mask+1) begin',
            'rst_n=0; repeat(3) @(negedge clk); rst_n=1; pos=0;',
            '$display("PB_MASK %0d",mask);']
    for i,call in enumerate(calls):
        changed,n = re.subn(r'(transfer|access_word)\('+str(i)+',',r'\1(pos,',call)
        require(n==(2 if 'registers' in c else 1),'Unknown transfer form')
        text.append(f'if(mask[{i}]) begin {changed} pos=pos+1; end')
    text.extend(['$display("PB_DONE %0d %0d",pos,N); end','$finish; end endmodule'])
    return ('\n'.join(text)+'\n').encode()


def analyze(c,rows,log):
    require(not re.search('^(Fatal|Error-)',log,re.M),'Unreliable process')
    parts = '\n'.join(x for x in log.splitlines() if x.startswith('PB_')).split('PB_MASK ')
    require(parts[0]=='' and len(parts)==1<<len(rows),'Missing mask')
    wins = []
    observed = 0
    for mask,seq in subsequences(rows):
        key,trace = parts[mask].split('\n',1)
        require(key==str(mask),'Reordered replay')
        score = audit(c,GOAL,seq,trace)
        observed += score['checked']
        wins.append(score['reward'])
    result = summarize(rows,wins)
    require(result==expected(c,rows),'Disagreement on shortest diagnostic trace')
    return result,observed


def run(eid,config,folder,before=None):
    plan = read(PLAN)['jobs'][eid]
    z,_,_,deps,path,rows = parent(eid)
    c = z['contract']
    tool = ShortJob(config)
    cfg = {k:tool.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    files = {k:(ROOT/k).read_bytes() for k in FILES}
    files.update({'candidate.json':path.read_bytes(),'bank.sv':build(c,rows),
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(episode=eid,plan=sha(PLAN),source=sha(path),bank=sha256(files['bank.sv']).hexdigest())
    require(deps==plan['dependencies'] and plan['source']==identity['source']
            and plan['config']==sha(config) and plan['bank']==identity['bank'],'Changed subset design')
    if before and not folder.exists():
        before()
        folder.mkdir(parents=True)
        tool.launch(files,JOB,[],folder,identity)
        tool.collect(folder,[*files,'grade'],identity)
    root,job = check(folder,JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/k).read_bytes()==v for k,v in files.items()), 'Unbound experiment')
    hit,samples = analyze(c,rows,(root/'grade/simulation.log').read_text())
    require(hit==plan['expected'],'Changed predicted results')
    return dict(job,**identity,**hit,observed=samples)
