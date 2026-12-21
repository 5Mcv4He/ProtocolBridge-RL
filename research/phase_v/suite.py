"""A cross-generation panel selected from admitted packages, without scoring inputs."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

from research.phase_iv6 import panel,panel_check
from research.phase_iv6.coverage import digest,read,freeze,require
from research.phase_iii import observe
from . import workbench
from .atlas import ROLES
from .channels import v

ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-v'
STANDARD = ROOT/'standard.jsonl'
PIN = '2a5b0c42c70044db4f5fb86be9ced1173aef49fd23706e2af2748bf53ca4364a'
# Each quota is per family within one collection. One entry per task at most.
QUOTAS = dict(paths=4,services=4,bridges=4,media=4,slots=4,cones=2,
              waveforms=2,handoffs=4,mapping=4,supervisors=4,frames=4,radio=2,isolate=2,properties=1)
QUICK = ('paths','services','bridges','slots','cones','mapping','isolate','properties','frames')
MODEL = dict(provider='deepseek',model='deepseek-flash',thinking='disabled',weights='unknown')


def order(*fields):
    return sha256('/'.join(('panel-v2',*fields)).encode()).hexdigest()


def rank(item):
    i,s,p = item
    role = i['activity']
    if role in ('checker_design','scoreboard'):
        return 'check'
    if role in ('implementation','module_design'):
        return 'implement'
    if role=='completion':
        return 'complete'
    return role


def sample(name,n,items):
    """Balance delivery, starting condition and device modes without repeated tasks."""
    used,role,start,mode = set(),Counter(),Counter(),Counter()
    def key(item):
        i,s,p = item
        return (role[rank(item)],start[s['origin']],mode[getattr(p,'mode',s['task'])],
                order(name,i['config']))
    for _ in range(n):
        available = [x for x in items if x[1]['task'] not in used]
        require(available,'Quota exceeds distinct task supply')
        i,s,p = min(available,key=key)
        role[rank((i,s,p))] += 1
        start[s['origin']] += 1
        mode[getattr(p,'mode',s['task'])] += 1
        used.add(s['task'])
        yield dict(i,slot=s,bank=name)


def classic(item):
    family = item["family"]
    domain = ROLES[family][0] if family in ROLES else dict(
        sampled_service="serial",scan_shadow="test",page_acyclic="storage",io_envelope="timing")[family]
    return dict(item,source="legacy",domain=domain,model=MODEL,group=item['joint'])


def modern(entry):
    s = entry['slot']
    domain,role,capability = ROLES[entry['family']]
    return dict(entry,source='current',model=MODEL,phase='V',domain=domain,role=role,
                capability=capability,origin=s['origin'],group=entry['bank'],
                engineering_object=entry['family'],base=s['task'],quick=False,
                key='v-'+entry['config'][:14],standard_repeats=5)


def selection(material=None):
    earlier = panel.roster()
    require(panel_check.validate(earlier),'Prior panel controls unavailable')
    yield from map(classic,earlier)
    for name,n in QUOTAS.items():
        groups = defaultdict(list)
        for row in workbench.BANKS[name].catalog():
            groups[row[0]['family']].append(row)
            if material is not None:
                material[row[0]['config']] = row[2]
        require(groups,'Missing development bank')
        entries = [modern(e) for family in sorted(groups) for e in sample(name,n,groups[family])]
        if name in QUICK:
            min(entries,key=lambda x:order('quick',x['config']))['quick'] = True
        yield from entries


def validate(items,material=None):
    require(items==list(selection(material)),'Panel no longer matches source controls')
    for k in ('key','config'):
        require(len({i[k] for i in items})==len(items),'Repeated member')
    require(80<=len(items)<=150 and 10<=sum(i['quick'] for i in items)<=20,'Panel size')
    return items


def roster(quick=False):
    require(digest(STANDARD)==PIN,'Changed panel')
    items = list(read(STANDARD))
    return [i for i in items if not quick or i['quick']]


def schedule(items):
    for rep in range(1,6):
        for i in sorted(items,key=lambda x:order(str(rep),x['key'])):
            yield i,dict(i['slot'],trial=f"vstd-{rep}-{i['key']}")


def bind(item,dest,prefix=None):
    require(item in roster(),"Unknown panel entry")
    dest.parent.mkdir(parents=True,exist_ok=True)
    if item['source']=='legacy':
        old, = (x for x in panel.roster() if x['key']==item['key'])
        require(item==classic(old),'Substituted earlier item')
        return panel.bind(old,dest,prefix)
    require(item['source']=='current','Unknown collection')
    row = {k:item[k] for k in ('file','config','family','activity','runtime','slot','bank')}
    row['key'] = item['slot']['condition']
    return workbench.bind(row,dest,prefix)


def prepare(entries,root,prefix=None):
    """Validate the frozen roster once. Materialize immutable inputs, never scores."""
    material = {}
    reference = {x['key']:x for x in validate(roster(),material)}
    require(entries and len({x['key'] for x in entries})==len(entries)
            and all(reference.get(x['key'])==x for x in entries),'Mismatched panel entries')
    root.mkdir(parents=True)
    for item in entries:
        dst = root/item['key']
        if item['source']=='legacy':
            yield item,bind(item,dst,prefix)
            continue
        p = material[item['config']]
        slot,filename = item['slot'],item['file']
        engine = workbench.BANKS[item['bank']].engine
        g = engine.Grade(p) if item['bank']=='properties' else engine.Grade(p,prefix)
        require(v.api.digest(g.files)==slot['verifier'] and p.name==slot['task'],
                'Different scoring engine')
        dst.mkdir()
        files = {'spec.md':dst/'spec.md',filename:dst/filename}
        files['spec.md'].write_bytes(p.spec().encode())
        files[filename].write_bytes(p.source(slot['origin']).encode())
        require(digest(files['spec.md'])==slot['spec'] and digest(files[filename])==slot['initial'],
                'Different model input')
        yield item,(dict(task_id=p.name,deliverable=filename),files,g,type(g).replay)


def deliver(item,out,prefix=None):
    with TemporaryDirectory() as temp:
        m,files,_,_ = bind(item,Path(temp)/'start',prefix)
        out.mkdir(parents=True)
        for name,path in files.items():
            require(name in ('spec.md',item['file']),'Nonpublic artifact')
            (out/name).write_bytes(path.read_bytes())
        require(m['task_id']==item['slot']['task'] and digest(out/item['file'])==item['slot']['initial']
                and digest(out/'spec.md')==item['slot']['spec'],'Changed start')


def evaluate(item,src,out,prefix=None):
    require(src.is_file() and not out.exists(),'Require candidate and new destination')
    with TemporaryDirectory() as tmp:
        _,_,g,replay = bind(item,Path(tmp)/'start',prefix)
        before = digest(src)
        out.mkdir(parents=True)
        verdict = g.grade(src,out/'terminal','terminal')
        require(digest(src)==before and verdict==replay(g,out/'terminal','terminal',before),
                'Unstable evidence')
        return dict(key=item['key'],config=item['config'],source=before,reward=verdict['reward'],
                    category=verdict['category'])


def driver(item):
    return panel.driver(item) if item['source']=='legacy' else observe


def interact(item,out,send,prefix=None):
    """Operator-owned workspace. Expose only the callback request to an untrusted agent."""
    require(item in roster(),'Unknown panel entry')
    out.mkdir(parents=True)
    m,files,g,replay = bind(item,out/'input',prefix)
    slot = dict(item['slot'],trial='custom-'+item['key'])
    def callback(i,body,timeout):
        receipt = out/f'api-{i:02d}.json'
        with receipt.open('x') as f:
            json.dump(dict(request=body,started=time.time()),f)
        answer = send(i,body,timeout)
        with receipt.with_suffix('.response.json').open('x') as f:
            json.dump(dict(response=answer,ended=time.time()),f)
        return answer
    def grade(src,path,role):
        before = digest(src)
        start = time.monotonic()
        result = g.grade(src,path,role)
        with (out/('time-'+path.name+'.json')).open('x') as f:
            json.dump(dict(role=role,seconds=time.monotonic()-start),f)
        require(digest(src)==before and replay(g,path,role,before)==result,'Unstable check')
        return result
    v.save(out/'plan.json',dict(slot=slot,enrollment=digest(STANDARD)))
    driver(item).run(out,m,files,grade,slot,callback)
    stop,result = (v.read(out/k) for k in ('stop.json','terminal.json'))
    require(stop['submitted'] or result['reward'] is None,'Unsubmitted reward')
    if stop['submitted']:
        require(result['source_sha256']==digest(out/'session/submission'/item['file']),'Wrong byte identity')
    return dict(key=item['key'],submitted=stop['submitted'],category=result['category'],reward=result['reward'])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('list','rebuild','export','evaluate'))
    parser.add_argument('--quick',action='store_true')
    for k in ('family','activity','key'):
        parser.add_argument('--'+k)
    for k in ('src','out','prefix'):
        parser.add_argument('--'+k,type=Path)
    a = parser.parse_args()
    if a.action=='rebuild':
        require(a.out and not a.out.exists(),'Select a new file')
        print(freeze(a.out,validate(list(selection()))))
    else:
        chosen = [i for i in roster(a.quick) if all(getattr(a,k) in (None,i[k])
                                                   for k in ('family','activity','key'))]
        if a.action=='list':
            for i in chosen:
                print(json.dumps(i,sort_keys=True))
        elif len(chosen)!=1 or a.out is None:
            parser.error('Choose one --key and a fresh --out')
        elif a.action=='export':
            deliver(chosen[0],a.out,a.prefix)
        elif a.src:
            print(json.dumps(evaluate(chosen[0],a.src,a.out,a.prefix),sort_keys=True))
        else:
            parser.error('Provide --src')
