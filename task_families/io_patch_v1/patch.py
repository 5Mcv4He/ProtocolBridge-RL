"""Generate sparse delay corrections from actual measured budget failures."""
from hashlib import sha256
import json
from pathlib import Path

from research.trajectory_uses import load_training
from task_families.io_timing_v1 import task as parent, gate, jobs
from task_families.io_timing_v1.task import HOME, ROOT, read, require, sha

PLAN = HOME/'patch-plan.json'
PROOF = HOME/'patch.json'
GOAL = 'repair_io_deltas'
FIELD = ('min','max')


def origins():
    path = HOME/'I/results.json'
    for r in read(path)['rows']:
        f = path.parent/'exchange'/r['trial_id']/'manifest.json'
        record, = load_training(f,r['manifest_sha256'])
        src = f.parent/record['final_submission']['file']
        terminal = r['grade_audit'][-1]
        table = jobs.parse(src.read_bytes())
        require(r['grade_bound'] and record['task_id']==r['task_id']==parent.TASK
                and terminal['evaluation_role']=='terminal' and terminal['verification_complete']
                and sha(src)==record['final_submission']['sha256']==terminal['source_sha256']==r['final_sha256']
                and terminal['checks']==8 and terminal['applied_ps']==table
                and terminal['reward']==record['outcome']['reward']==0,'Missing measured parent failure')
        yield r['trial_id'],table,{str(x.relative_to(ROOT)):sha(x) for x in (path,f,src)}


def apply(table,raw):
    def unique(items):
        require(len(items)==len(dict(items)),'Repeated edit')
        return dict(items)
    require(0<len(raw)<=512 and raw.isascii(), 'Bad encoding or size')
    edits = json.loads(raw,object_pairs_hook=unique)
    require(type(edits) is dict,'Expected an object')
    result = {k:list(v) for k,v in table.items()}
    targets = {p+'.'+label:(p,i) for p in jobs.PORTS for i,label in enumerate(FIELD)}
    for name,delta in edits.items():
        require(name in targets and type(delta) is int and 0<abs(delta)<=6000,'Invalid correction')
        port,index = targets[name]
        result[port][index] += delta
    encoded = json.dumps(result,sort_keys=True).encode()
    jobs.parse(encoded)
    return encoded


def goal(table):
    # The exercise asks for deltas, while the independent bank grades the actual applied absolute values.
    target = json.loads(next(gate.controls())[2])
    return {port+'.'+name:target[port][i]-table[port][i] for port in jobs.PORTS
            for i,name in enumerate(FIELD) if target[port][i]!=table[port][i]}


def samples(table):
    edits = goal(table)
    require(len(edits)>1,'No partial failure challenge')
    partial = dict(edits)
    partial.pop('y.max')
    for label,role,value,want in [
        ('baseline','public',{},0),('single_miss','terminal',partial,0),
        ('correct','terminal',edits,1),('reordered','public',dict(reversed(list(edits.items()))),1),
        ('off_by_one','terminal',dict(edits,**{'z.min':edits['z.min']+1}),0),
        ('boolean','public',{'a.min':True},None),('zero','public',{'a.min':0},None),
        ('port','terminal',{'clk.max':1},None),('inverted','public',{'a.min':2600},None)]:
        yield label,role,json.dumps(value).encode(),want
    yield 'duplicate','terminal',b'{"z.min":1,"z.min":2}',None


class Grader(parent.Grader):
    goal = GOAL

    def __init__(self,config,key):
        super().__init__(config)
        self.key = key
        self.table, = [table for name,table,_ in origins() if name==key]

    def measure(self,path,role,h,launch):
        raw = (path/'candidate.json').read_bytes()
        require(role in ('public','terminal','heldout') and sha256(raw).hexdigest()==h
                and sha(self.config)==self.digest,'Changed patch')
        info = dict(schema='io-patch-v1',goal=GOAL,origin=self.key,source_sha256=h,evaluation_role=role,
                    adapter=sha(__file__))
        folder = path/'measurement'
        try:
            expanded = apply(self.table,raw)
        except ValueError:
            require(not folder.exists(),'Invalid patch executed')
            return dict(info,verification_complete=False,reward=None,category='invalid_submission')
        if launch:
            folder.mkdir()
            (folder/'candidate.json').write_bytes(expanded)
        require((folder/'candidate.json').read_bytes()==expanded,'Different applied constraints')
        result = super().measure(folder,role,sha256(expanded).hexdigest(),launch)
        require(result['verification_complete'] and result['applied_ps']==jobs.parse(expanded),
                'Non-matching path delays')
        return dict(result,expanded_sha256=result['source_sha256'],**info)


def plan():
    _,_,deps,original = parent.eligible()
    for name in ('patch','task','acceptance'):
        path = Path(__file__).resolve().with_name(name+'.py')
        deps[str(path.relative_to(ROOT))] = sha(path)
    expected = {}
    for key,table,files in origins():
        deps.update(files)
        expected[key] = [dict(label=k,role=r,source=sha256(b).hexdigest(),reward=v)
                         for k,r,b,v in samples(table)]
    require(len(expected)==2,'Unexpected source set')
    return dict(sources=deps,config=original['config'],window=sha(HOME/'window.json'),
                expected=expected,max_dc_pt_pairs=10,max_sdk_pairs=6,model_starts=0,
                scope='Replay the failed absolute table through the measured paths. Repair by sparse '
                      'additive deltas. Preserve all eight obligations and the original diagnostic exceptions.')


def qualify(rows):
    frozen = read(PLAN)
    require(frozen==plan() and set(rows)==set(frozen['expected']),'Incomplete timing study')
    archives = set()
    for key,table,_ in origins():
        require(len(rows[key])==len(frozen['expected'][key]),'Missing controls')
        for j,(label,role,raw,target) in zip(rows[key],samples(table)):
            require(j['origin']==key and j['evaluation_role']==role and j['source_sha256']==sha256(raw).hexdigest()
                    and j['reward']==target and j['goal']==GOAL and j['adapter']==sha(__file__),
                    'Incorrect patch outcome')
            if target is None:
                require(j['category']=='invalid_submission' and not j['verification_complete']
                        and 'archive' not in j,'Unexpected industrial run')
                continue
            table_bytes = apply(table,raw)
            require(j['checks']==8 and j['verification_complete'] and j['version']==gate.VERSION
                    and j['period_ns']=={'public':10,'terminal':8}[role] and j['archive'] not in archives
                    and j['expanded_sha256']==sha256(table_bytes).hexdigest()
                    and j['applied_ps']==jobs.parse(table_bytes),'Missing independent application')
            archives.add(j['archive'])
    require(len(archives)==frozen['max_dc_pt_pairs'],'Missing measurement')


def execute(config,root,before=None):
    frozen = read(PLAN)
    require(frozen==plan() and sha(config)==frozen['config'],'Changed PT inputs')
    result = {}
    for key,table,_ in origins():
        grader = Grader(config,key)
        result[key] = []
        for label,role,raw,want in samples(table):
            folder = root/key/label
            src = folder.with_suffix('.json')
            if before and not folder.exists():
                before()
                src.parent.mkdir(parents=True,exist_ok=True)
                with src.open('xb') as stream:
                    stream.write(raw)
                grader.grade(src,folder,role)
            require(src.read_bytes()==raw,'Unexpected patch')
            job = parent.replay(grader,folder,role,sha(src))
            require(job['reward']==want,'Mismatched timing control')
            result[key].append(job)
    qualify(result)
    return dict(plan=sha(PLAN),jobs=result)
