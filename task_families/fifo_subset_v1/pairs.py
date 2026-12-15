"""Select matched reduction starts with and without a detectable one-row intermediate."""
from hashlib import sha256
import json
from pathlib import Path

from research import reduction_paths_v4 as paths
from . import scope_v2 as scope
from .sweep import HOME, ROOT, read, require, sha

PLAN = HOME/'paired-deletions-plan.json'
PROOF = HOME/'paired-deletions.json'
REPORT = HOME/'reduction-paths.json'


def select(rows,valid):
    """Match origin and optimum, both deletion sites and every unchanged row."""
    target = min(m.bit_count() for m in valid)
    minima = [m for m in valid if m.bit_count()==target]
    groups = {}
    for m in sorted(valid):
        if m.bit_count()!=target+2:
            continue
        opts = [t for t in minima if t&m==t]
        if len(opts)!=1:
            continue
        changes = paths.positions(m^opts[0])
        active = paths.positions(m)
        sites = tuple(active.index(i) for i in changes)
        steps = sum((m^(1<<(i-1))) in valid for i in changes)
        if steps not in (0,2):
            continue
        groups.setdefault((opts[0],sites),{0:[],2:[]})[steps].append(active)
    candidates = []
    for (answer,sites),data in groups.items():
        for blocked in data[0]:
            for free in data[2]:
                if all(rows[blocked[i]-1]!=rows[free[i]-1] for i in sites):
                    candidates.append((blocked,free,paths.positions(answer),sites))
    require(candidates,'Unmatched population')
    blocked,free,answer,sites = min(candidates)
    return dict(sequence=dict(coupled=blocked,separable=free),answer=answer,sites=list(sites))


def inputs():
    z,_,_,src,rows = scope.parent('detect')
    valid = paths.masks(z['contract'],rows,['detect','isolate'])['detect']
    require(paths.graph(rows,valid)==read(REPORT)['objects'][scope.sweep.EID]['detect'],
            'Different objective graph')
    return z,src,rows,select(rows,valid)


def data(rows):
    return (json.dumps(rows)+'\n').encode()


def controls(rows,sites):
    # The two single deletions can give identical bytes. Count the artifact only once.
    yield 'original',rows,4,0
    seen = set()
    for i in sites:
        reduced = rows[:i]+rows[i+1:]
        if data(reduced) not in seen:
            yield 'remove_'+str(i+1),reduced,None,0
            seen.add(data(reduced))
    yield 'both',[v for i,v in enumerate(rows) if i not in sites],4,1
    yield 'miss',rows[2:],None,0
    yield 'reorder',rows[::-1],None,None


def design():
    scope.qualify(read(scope.PROOF))
    z,src,seq,match = inputs()
    cases = {}
    for key,indices in match['sequence'].items():
        initial = [seq[i-1] for i in indices]
        cases[key] = {}
        for name,rows,n,y in controls(initial,match['sites']):
            if n is None and y is not None:
                n = 4 if name.startswith('remove_') and key=='separable' else 'under_four'
            cases[key][name] = dict(source=sha256(data(rows)).hexdigest(),hits=n,reward=y)
    jobs = sum(r['reward'] is not None for group in cases.values() for r in group.values())
    require(jobs==9 and match['sites']==[4,5],'Different cohort')
    sources = [Path(__file__).resolve(),Path(paths.__file__).resolve(),scope.REVISION,scope.PROOF,REPORT,
               HOME/'window.json',src]
    return dict(sources={str(p.relative_to(ROOT)):sha(p) for p in sources},cases=cases,match=match,
                builds=jobs,simulations=jobs,model_starts=0,
                scope='Post-hoc from D07, only two starts. Origin rows one-based, site offsets zero-based. '
                      'Fresh terminal controls plus order rejection. No new contract, consumer or model count.')


def candidate(key):
    z,src,seq,match = inputs()
    rows = [seq[i-1] for i in match['sequence'][key]]
    parent,files,deps,_ = scope.material('detect')
    meta = dict(base_task_id=parent['base_task_id'],parent=parent['task_id'],goal='detect',
                condition=key,origin=sha(src),deliverable='tests.json',plan=sha(PLAN))
    require(files['spec.md'].count('The original file already separates every device')==1,'Unexpected prompt')
    spec = files['spec.md'].replace('The original file already separates every device',
                                   'The original file already detects every listed defect')
    return meta,spec,data(rows)


def execute(config,selector,folder,before=None):
    plan = read(PLAN)
    require(plan==design(),'Changed design')
    z,src,seq,match = inputs()
    require(sha(config)==z['config_sha256'] and sha(selector)==z['reserved_commitment'],'Wrong inputs')
    jobs = {}
    seen = set()
    for key,indices in match['sequence'].items():
        initial = [seq[i-1] for i in indices]
        grader = scope.Reduction('detect',z,initial,config,read(selector)['bit'])
        grader.sources.update(plan['sources'])
        jobs[key] = {}
        for name,rows,_,_ in controls(initial,match['sites']):
            rule = plan['cases'][key][name]
            dest = folder/key/name
            file = dest.with_suffix('.json')
            if before and not dest.exists():
                before()
                dest.parent.mkdir(exist_ok=True,parents=True)
                with file.open('xb') as stream:
                    stream.write(data(rows))
                grader.grade(file,dest,'terminal')
            require(file.read_bytes()==data(rows) and sha(file)==rule['source'],'Input changed')
            job = scope.replay(grader,dest,'terminal',sha(file))
            require(job['reward']==rule['reward'] and job['goal']=='detect','Unexpected verdict')
            if rule['reward'] is None:
                require(job['category']=='invalid_submission' and not job['verification_complete']
                        and 'compile_exit' not in job,'Order violation executed')
            else:
                require(job['compile_exit']==job['simulation_exit']==0 and job['verification_complete']
                        and job['checked']==6*len(rows) and job['evidence_sha256'] not in seen,
                        'Missing independent controls')
                seen.add(job['evidence_sha256'])
                require((job['detected']<4 if rule['hits']=='under_four' else job['detected']==rule['hits']),
                        'Wrong detection count')
            jobs[key][name] = job
    require(len(seen)==plan['builds'],'Missing job')
    return dict(plan=sha(PLAN),jobs=jobs)
