"""Enumerate all one-ID edits of an actual FIFO diagnostic failure; never edit the old record."""
from hashlib import sha256
import json
from pathlib import Path
import re

from environment.activity_feedback_v1 import ShortJob
from research.trajectory_uses import load_training
from task_families.diagnostics_v1.bank import FILES, JOB, render, parse, audit, LEGAL, controls
from task_families.diagnostics_v1.objects import predict
from task_families.diagnostics_v3 import pool
from task_families.serial_assertions_v1.captures import check
from task_families.diagnostics_v3.pool import ROOT, require, read, sha

HOME = pool.HOME.parent/'activity-v4'
PLAN = HOME/'identity-plan.json'
REPORT = HOME/'identity.json'
GOAL = 'detect'


def parent(eid):
    source = HOME/'D/results.json'
    r, = [z for z in read(source)['rows'] if z['trial_id']==eid]
    meta,files,deps,z = pool.material(r['base_task_id'],GOAL)
    manifest = source.parent/'exchange'/eid/'manifest.json'
    data, = load_training(manifest,r['manifest_sha256'])
    file = manifest.parent/data['final_submission']['file']
    terminal = r['grade_audit'][-1]
    c = z['contract']
    require('depth' in c and r['goal']==GOAL and meta['task_id']==r['task_id']==data['task_id']
            and r['grade_bound'] and terminal['evaluation_role']=='terminal' and terminal['verification_complete']
            and terminal['source_sha256']==r['final_sha256']==data['final_submission']['sha256']==sha(file)
            and data['outcome']['reward']==terminal['reward']==0 and terminal['detected']==len(controls(c))-1,
            'Require a verified one-fault miss')
    for f in [source,manifest,file,Path(__file__).resolve(),ROOT/'task_families/serial_assertions_v1/captures.py']:
        deps[str(f.relative_to(ROOT))]=sha(f)
    return z,files,deps,file,parse(c,file.read_bytes())


def edits(rows):
    for i,row in enumerate(rows):
        for k in (1,2):
            for value in range(256):
                if value!=row[k]:
                    seq = [x[:] for x in rows]
                    seq[i][k] = value
                    yield (i,k,value),seq


def wins(c,rows):
    signature = predict(c,rows,LEGAL[0])
    return all(predict(c,rows,k)!=signature for k in controls(c))


def build(c,rows):
    source = render(c,rows,'terminal').decode()
    head,tail = source.split('initial begin repeat(3) @(negedge clk); rst_n=1;\n')
    require(head.count('#20000 ')==1 and tail.count('tick(')==len(rows) and len(controls(c))==4,
            'Unrecognized bench')
    lines = [head.replace('#20000 ','#3000000 '),'integer at_row,field,val;',
             'initial begin',f'for(at_row=0;at_row<{len(rows)};at_row=at_row+1) begin',
             'for(field=1;field<=2;field=field+1) begin','for(val=0;val<256;val=val+1) begin',
             'rst_n=0; repeat(3) @(negedge clk);',
             '$display("PB_CHANGE %0d %0d %0d",at_row,field,val);']
    for j,(op,a,b) in enumerate(rows):
        lines.append(f'tick({j},{op},(at_row=={j} && field==1)?val:{a},(at_row=={j} && field==2)?val:{b});')
    lines.extend([f'$display("PB_DONE {len(rows)} 6");','end end end $finish; end endmodule'])
    return ('\n'.join(lines)+'\n').encode()


def plan(eid):
    z,_,deps,f,rows = parent(eid)
    c = z['contract']
    winners = [list(edit) for edit,seq in edits(rows) if wins(c,seq)]
    require(winners and not wins(c,rows),'Unsolvable or already adequate')
    return dict(episode=eid,sources=deps,config=z['config_sha256'],window=sha(HOME/'window.json'),
                parent=sha(f),bank=sha256(build(c,rows)).hexdigest(),winners=winners,changes=510*len(rows),
                max_builds=1,max_simulations=1,model_starts=0,
                scope='Complete one-ID neighborhood with original opcodes. Include unchanged substitutions '
                      'as reset sentinels. Check all six hardware alarm streams. Offline only.')


def analyze(c,rows,log):
    require(not re.search(r'^(?:Fatal|Error-)',log,re.M),'Invalid simulation')
    segments = '\n'.join(s for s in log.splitlines() if s.startswith('PB_')).split('PB_CHANGE ')
    require(segments[0]=='' and len(segments)==1+512*len(rows),'Missing substitution')
    wins_at = []
    observed = repeated = 0
    for i,part in enumerate(segments[1:]):
        key,trace = part.split('\n',1)
        row,idx = divmod(i,512)
        col,value = divmod(idx,256)
        col += 1
        require(key==f'{row} {col} {value}','Reordered substitution')
        seq = [x[:] for x in rows]
        seq[row][col] = value
        score = audit(c,GOAL,seq,trace)
        observed += score['checked']
        if rows[row][col]==value:
            require(score['reward']==0 and score['detected']==3,'Lost baseline miss')
            repeated += 1
        elif score['reward']==1:
            wins_at.append([row,col,value])
    return dict(observed=observed,unchanged=repeated,winners=wins_at)


def run(config,folder,before=None):
    frozen = read(PLAN)
    eid = frozen['episode']
    z,_,_,file,rows = parent(eid)
    require(frozen==plan(eid) and sha(config)==frozen['config'],'Stale experiment')
    tool = ShortJob(config)
    cfg = {k:tool.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    files = {k:(ROOT/k).read_bytes() for k in FILES}
    files.update({'candidate.json':file.read_bytes(),'bank.sv':build(z['contract'],rows),
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(plan=sha(PLAN),episode=eid,source=sha(file),bank=frozen['bank'])
    if before and not folder.exists():
        before()
        folder.mkdir(parents=True)
        tool.launch(files,JOB,[],folder,identity)
        tool.collect(folder,[*files,'grade'],identity)
    root,job = check(folder,JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/k).read_bytes()==v for k,v in files.items()),'Unbound sweep')
    observed = analyze(z['contract'],rows,(root/'grade/simulation.log').read_text())
    require(observed['winners']==frozen['winners'] and observed['unchanged']==len(rows)*2,
            'Unpredicted success or miss')
    return dict(job,**identity,**observed)
