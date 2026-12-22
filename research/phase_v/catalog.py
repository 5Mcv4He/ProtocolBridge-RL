"""One operator catalog for task discovery, engineering entry and repeat-aware views."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
import json

from research.phase_iv6.coverage import read,digest,freeze,require
from . import workbench,suite,consume

INDEX = suite.ROOT/'catalog.jsonl'
PIN = 'cb38df0f66c4427de10b9c1fec4268ef1de541c4ad9abcfd486c34a9f469e595'
CLOCKED = {'paths','services','bridges','slots','media','frames','handoffs','supervisors'}
DERIVED = {'repair','reset','declarations','recovery'}
VIEWS = ('comprehensive','quick','standard','research','production')


def evidence(rows):
    from . import revision,withdrawal
    additional = revision.OBJECTS | withdrawal.OBJECTS.keys()
    groups = defaultdict(list)
    for r in rows:
        if r.get('config'):
            groups[r['config']].append(r)
    result = {}
    for cid,group in groups.items():
        development = [r for r in group if r['phase']=='V' and r['study_role'] in ('development','calibration')]
        passed = [r for r in development if r['eligibility']['outside_panels']
                  and (r.get('task') not in additional
                       or r.get('priority_check')=='pass')]
        result[cid] = dict(records=len(group),formal=sum(r.get('study_role')=='standard'
            and r['phase']=='V' for r in group),development=len(development),
            reviewed=sum(r['reviewed'] for r in development),review_files=len({r['source'] for r in passed}),
            repair=sum(r['repair'] for r in passed),groups=sorted({r['joint'] for r in group if r.get('joint')}))
    return result


def describe(item,bank,dimensions):
    s = item['slot']
    return dict(key=item['key'],bank=bank,config=item['config'],family=item['family'],
                task=s['task'],file=item['file'],activity=item['activity'],origin=s['origin'],
                domain=item['domain'],capability=item['capability'],initial=s['initial'],
                spec=s['spec'],verifier=s['verifier'],runtime=item['runtime'],limits=s['limits'],
                feedback=s['feedback'],arm=s['arm'],parent=s.get('parent_trial'),**dimensions)


def build():
    panel = {i['config']:i for i in suite.roster()}
    for item in panel.values():
        if item['source']=='legacy':
            yield describe(item,'legacy',dict(object=item['engineering_object'],mode=None,
                dimensions=item['complexity'],kind='inherited',quick=item['quick'],standard=True))
    matched = set()
    for bank,source in workbench.BANKS.items():
        for i,s,p in source.catalog():
            row = dict(i,bank=bank,slot=s)
            item = suite.modern(row)
            k = i['config']
            if k in panel:
                require(dict(item,quick=panel[k]['quick'])==panel[k],'Standard disagrees with research task')
                matched.add(k)
            core = p.c if bank in DERIVED else p
            dims = {}
            if bank in CLOCKED or bank in DERIVED:
                dims.update(input_bits=sum(w for w,_ in core.inputs),
                            predicted_bits=sum(w for w,_ in core.outputs),
                            observes_device=core.observer)
            if bank=='diagnosis':
                lang = source.engine.design.language(p)
                dims.update(min_ticks=lang['length'],possible=lang['total'],accepted=lang['accepted'])
            extent = dict(object=item['engineering_object'],mode=getattr(core,'mode',None),
                          dimensions=dims,kind=('derived' if bank in DERIVED else
                          'clocked' if bank in CLOCKED else 'specialized'),
                          quick=panel[k]['quick'] if k in panel else False,standard=k in panel)
            yield describe(item,bank,extent)
    require(matched=={k for k,i in panel.items() if i['source']=='current'},'Incomplete panel link')


def inventory():
    require(digest(INDEX)==PIN,'Catalog changed')
    entries = list(read(INDEX))
    for key in ('key','config'):
        require(len({x[key] for x in entries})==len(entries),'Duplicate '+key)
    return entries


def controllers():
    from .pulse_entry import PULSE
    from .sensor_entry import SENSOR
    return {b.stem:b for b in (PULSE,SENSOR)}


def additions():
    for bank,source in controllers().items():
        for i,s,p in source.catalog():
            item = suite.modern(dict(i,bank=bank,slot=s))
            dims = dict(inputs=len(p.inputs),outputs=len(p.outputs),combinations=len(p.space.rows))
            yield describe(item,bank,dict(object=p.family,mode=p.level,dimensions=dims,
                          kind='finite_controller',quick=False,standard=False))


def extended_inventory():
    rows = inventory()+list(additions())
    for k in ('config','key'):
        require(len(rows)==len({r[k] for r in rows}),'Duplicate controller '+k)
    return rows


def select(view='standard',counts=None,*,extended=False,**filters):
    require(view in VIEWS and (view!='production' or counts is not None),'Supply verified production evidence')
    for row in (extended_inventory() if extended else inventory()):
        if view in ('standard','quick') and not row[view]:
            continue
        if view=='research' and row['bank']=='legacy':
            continue
        if counts is not None:
            row = dict(row,observed=counts.get(row['config']))
        if view=='production':
            obs = row['observed']
            if not obs or obs['reviewed']<3 or not obs['review_files'] or row['standard']:
                continue
        if all(row[k]==v for k,v in filters.items()):
            yield row


def operate(row,out,src=None,prefix=None):
    finite = row['bank'] in controllers()
    require(row==consume.single(select('comprehensive',key=row['key'],extended=finite)) and not out.exists(),
            'Unknown condition or occupied output')
    if finite:
        bank = controllers()[row['bank']]
        slot = consume.single(s for i,s,p in bank.catalog() if i['config']==row['config'])
        if src is None:
            bank.bind(slot,out,prefix)
        else:
            _,_,grader,replay = bank.bind(slot,out/'start',prefix)
            before = digest(src)
            result = grader.grade(src,out/'terminal','terminal')
            require(digest(src)==before and result==replay(grader,out/'terminal','terminal',before),
                    'Controller replay mismatch')
            return dict(key=row['key'],config=row['config'],source=before,reward=result['reward'],
                        category=result['category'])
    elif row['standard']:
        i = consume.single(x for x in suite.roster() if x['config']==row['config'])
        if src is not None:
            from .boundary_release import apply
            return apply(row,src,suite.evaluate(i,src,out,prefix),prefix)
        suite.deliver(i,out,prefix)
    else:
        bank = workbench.BANKS[row['bank']]
        raw = consume.single(dict(i,bank=bank.stem,slot=s) for i,s,p in bank.catalog()
                             if i['config']==row['config'])
        require(all(raw['slot'][k]==row[k] for k in ('task','verifier','spec','initial','limits')),
                'New generator revision')
        if src is not None:
            r = workbench.evaluate(raw,src,out,prefix)
            from .boundary_release import apply
            verdict = dict(key=row['key'],config=row['config'],source=digest(src),
                        reward=r['reward'],category=r['category'])
            return apply(row,src,verdict,prefix)
        workbench.bind(raw,out,prefix)
    require({p.name for p in out.iterdir()}=={'spec.md',row['file']} and
            digest(out/'spec.md')==row['spec'] and digest(out/row['file'])==row['initial'],
            'Unexpected public files')
    return dict(key=row['key'],initial=row['initial'],spec=row['spec'])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('list','rebuild','export','evaluate'))
    parser.add_argument('--view',choices=VIEWS,default='standard')
    keys = ('key','bank','task','domain','family','activity','origin','file')
    for k in keys:
        parser.add_argument('--'+k)
    for k in ('root','src','out','prefix'):
        parser.add_argument('--'+k,type=Path)
    parser.add_argument('--sha256')
    parser.add_argument('--extended',action='store_true',help='Include admitted finite controller tasks')
    args = parser.parse_args()
    if args.action=='rebuild':
        require(args.out,'Supply a new output')
        print(freeze(args.out,extended_inventory() if args.extended else build()))
    else:
        data = evidence(consume.rows(args.root,args.sha256)) if args.root else None
        matches = select(args.view,data,extended=args.extended,**{k:getattr(args,k) for k in keys if getattr(args,k)})
        if args.action=='list':
            for row in matches:
                print(json.dumps(row,sort_keys=True))
        else:
            require(args.out and (args.action=='evaluate')==(args.src is not None),'Check --out and --src')
            r = consume.single(matches)
            r.pop('observed',None)
            print(json.dumps(operate(r,args.out,args.src,args.prefix)))
