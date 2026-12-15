"""Compare every ordered deletion of a witnessed FIFO failure with six hardware traces."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from environment.activity_feedback_v1 import ShortJob
from research.trajectory_uses import load_training
from task_families.diagnostics_v1.bank import JOB, FILES, render, parse, LEGAL, controls
from task_families.diagnostics_v1.oracle import score
from task_families.diagnostics_v2 import pool
from task_families.diagnostics_v3.pool import HOME as PREV, ROOT, require, read, sha
from task_families.serial_assertions_v1.captures import check

HOME = PREV.parent/'activity-v4'
STUDY = PREV/'results/fifo-objectives.json'
PLAN = HOME/'deletions-plan.json'
PROOF = HOME/'deletions.json'
EID = 'av3-d-07'
GOALS = ('detect','isolate')


def parent(goal):
    require(goal in GOALS,'Unsupported deletion target')
    old = read(STUDY)
    summary = PREV/'D/results.json'
    row, = [r for r in read(summary)['rows'] if r['trial_id']==EID]
    manifest = summary.parent/'exchange'/EID/'manifest.json'
    entry, = load_training(manifest,row['manifest_sha256'])
    path = manifest.parent/entry['final_submission']['file']
    meta,files,deps,z = pool.material(row['base_task_id'],goal)
    c = z['contract']
    require(sha(summary)==old['episode'] and sha(path)==entry['final_submission']['sha256']
            ==row['final_sha256']==old['original'] and row['outcome']['reward']==0
            and row['goal']=='shortest_exchange' and c['depth']==3 and len(controls(c))==4,
            'Wrong parent or defect set')
    for f in [summary,manifest,path,STUDY,Path(__file__).resolve(),
              ROOT/'task_families/serial_assertions_v1/captures.py',ROOT/'research/trajectory_uses.py']:
        deps[str(f.relative_to(ROOT))] = sha(f)
    seq = parse(c,path.read_bytes())
    require(len(seq)==16,'Changed horizon')
    return z,files,deps,path,seq


def bench(c,seq):
    head,tail = render(c,seq,'terminal').decode().split('initial begin repeat(3) @(negedge clk); rst_n=1;\n')
    display = 'for(integer i=0;i<N;i++) $display("PB_OBS %0d %0d %08x",id,i,{31\'b0,err[i]});'
    require(head.count(display)==head.count('#20000 ')==head.count('task automatic tick')==1
            and tail.count('tick(')==16 and 'N=6;' in head,'Unrecognized bank')
    head = (head.replace('#20000 ','#10000000 ')
            .replace('task automatic tick','logic [95:0] seen;\ninteger mask;\ntask automatic tick')
            .replace(display,'seen[6*id+:6]=err;'))
    lines = [head,'initial begin','for(mask=1;mask<65536;mask=mask+1) begin',
             "seen='0; rst_n=0; repeat(3) @(negedge clk);"]
    for i,(op,a,b) in enumerate(seq):
        lines.append(f'if(mask[{i}]) tick({i},{op},{a},{b});')
    lines.extend(['$display("PB_MASK %0d %024h",mask,seen);','end',
                  '$display("PB_DONE 65535");$finish;end endmodule'])
    return ('\n'.join(lines)+'\n').encode()


def design():
    z,_,deps,path,rows = parent('detect')
    other = parent('isolate')
    require(z==other[0] and rows==other[-1],'Cannot share this bank')
    deps.update(other[2])
    return dict(source=sha(path),bank=sha256(bench(z['contract'],rows)).hexdigest(),episode=EID,
                config=z['config_sha256'],window=sha(HOME/'window.json'),sources=deps,
                prediction=read(STUDY)['offline'],builds=1,simulations=1,model_starts=0,
                scope='Every nonempty row mask in ascending order, three reset edges per mask. '
                      'All six device alarm bits per retained edge. No replacement of the old score.')


def unpack(mask,word):
    require(0<mask<65536 and 0<=word<2**96,'Out of bounds')
    keep = []
    for i in range(16):
        if mask>>i&1:
            keep.append(i)
        else:
            require((word>>(6*i))&63==0,'Activity on deleted edge')
    return keep,[tuple((word>>(6*i+j))&1 for i in keep) for j in range(6)]


def analyze(c,seq,log,prediction):
    lines = [s for s in log.splitlines() if s.startswith('PB_')]
    require(len(lines)==65536 and lines[-1]=='PB_DONE 65535'
            and not re.search('^(?:Fatal|Error-)',log,re.M),'Incomplete scan')
    counts = {g:Counter() for g in (*GOALS,'shortest_exchange')}
    first = {}
    observed = 0
    exchange = (LEGAL+controls(c)).index('reject_full_exchange')
    for mask,line in enumerate(lines[:-1],1):
        match = re.fullmatch(r'PB_MASK (\d+) ([0-9a-fA-F]{24})',line)
        require(match and int(match[1])==mask,'Missing or unknown pin')
        keep,traces = unpack(mask,int(match[2],16))
        result = score(c,'detect',[seq[i] for i in keep],traces)
        observed += result['checked']
        active = dict(detect=result['reward'],isolate=result['distinct_signatures']==5,
                      shortest_exchange=len(keep)==4 and not any(traces[0]) and any(traces[exchange]))
        for goal,valid in active.items():
            if valid:
                counts[goal][str(len(keep))] += 1
                first[goal] = min(first.get(goal,keep),keep,key=lambda a:(len(a),a))
    actual = dict(nonempty=len(lines)-1,counts=counts,first_one_based={k:[v+1 for v in t] for k,t in first.items()})
    require(observed==6*16*32768 and actual==prediction,'Mask results disagree with prior ledger')
    return dict(observed=observed,actual=actual)


def execute(config,out,before=None):
    z,_,_,path,seq = parent('detect')
    plan = read(PLAN)
    require(plan==design() and sha(config)==plan['config'],'Changed sweep')
    tool = ShortJob(config)
    cfg = {k:tool.cfg[k] for k in ('eda_env_script','environment_entry_sha256')}
    files = {k:(ROOT/k).read_bytes() for k in FILES}
    files.update({'candidate.json':path.read_bytes(),'bank.sv':bench(z['contract'],seq),
                  'config.json':json.dumps(cfg,sort_keys=True).encode()})
    identity = dict(plan=sha(PLAN),bank=plan['bank'],source=sha(path))
    if before and not out.exists():
        before()
        out.mkdir(parents=True)
        tool.launch(files,JOB,[],out,identity)
        tool.collect(out,[*files,'grade'],identity)
    root,job = check(out,JOB,files)
    require(read(root/'request.json')['identity']==identity and
            all((root/k).read_bytes()==v for k,v in files.items()),'Unbound scan')
    output = analyze(z['contract'],seq,(root/'grade/simulation.log').read_text(),plan['prediction'])
    return dict(job,**identity,**output)
