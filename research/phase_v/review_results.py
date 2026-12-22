"""Rescore the maintenance pairs and compare actual submitted RTL on reciprocal drives."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,read,require
from . import maintenance as m,research,interruptions,consume

rp = m.rp


def baseline(prefix):
    """Scripted operator, not a rollout. Read, test once and submit the initial bytes."""
    from research.phase_iii import observe
    with TemporaryDirectory() as tmp:
        for item,slot,(info,spec,start,params) in m.REVIEW.catalog():
            root = Path(tmp)/item['config']
            task,files,grade,_ = m.REVIEW.bind(slot,root/'files',prefix)
            session = m.v.start(root,task,files,grade.grade,m.v.Limits(**slot['limits']))
            observe.attach(session,slot)
            for name in ('spec.md','target.sv'):
                require(session.handle(dict(tool='read',file=name))['content']==files[name].read_text(),
                        'Changed read')
            public = session.handle(dict(tool='test'))
            obs = session.handle(dict(tool='submit'))
            require(obs['status']=='SUBMITTED' and obs['source_sha256']==slot['initial']
                    and session.edits==0,'Unable to retain initial')
            actual = session.finalize(True)
            require(actual['reward']==info['starter_reward'] and actual['source_sha256']==slot['initial'],
                    'Unchanged submission differs')
            yield dict(problem=info['problem'],file=slot['initial'],public=public['status'],
                       final=actual['reward'])


def documents(folder,index,pin,waves):
    seen = set()
    blocks = research.blocks(m.REVIEW,waves)
    for (key,pairs),ref in zip(blocks,consume.authenticated(index,pin),strict=True):
        require(key==ref['batch'],'Misidentified replication')
        rows,_ = interruptions.verify_batch(folder,ref,pairs,seen)
        for (item,s),row,doc in zip(pairs,rows,read(folder/key/'records.jsonl'),strict=True):
            info,spec,draft,params = m.REVIEW.cases[item['config']][2]
            require(doc['initial']=={'spec.md':spec,'target.sv':draft} and
                    doc['model']=='deepseek-flash' and not doc['exact_weights'],'Changed conditions')
            yield info,params,row,doc


def evaluate(index,pin,waves,prefix):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for info,params,r,d in documents(index.parent,index,pin,waves):
            draft = d['initial']['target.sv']
            text = d.get('submission')
            active = [e['action']['tool'] for e in d['trace'] if e['executed']]
            out = dict(trial=r['trial'],parent=info['parents'][0],panel=info['problem'],
                       compliant=bool(info['starter_reward']),role='monitor' if params[2].observer else 'design',
                       source=r['source'],reward=r['reward'],status=r['category'],edited='edit' in active,
                       submitted=r['submitted'],unchanged=text==draft if text else None,repair=r['repair'],
                       requests=r['requests'],tokens=r['tokens'],public_gap=r['public_gap'])
            if r['submitted']:
                path.write_bytes(text.encode())
                verdict = m.review.grade(info,params,path,prefix)
                require(verdict['reward']==r['reward'] and verdict['source']==r['source'],'Regrade mismatch')
                out.update(checks=verdict['checks'])
                if r['category'] in ('transition_mismatch','pass'):
                    base,bank,device,p,q = params
                    drives = m.review.response.stimuli(bank,p,q)
                    signals = m.review.response.check(bank,(p,q),drives,text,prefix)
                    side = base['tasks'].index(device.name)
                    classification = m.review.response.classify(signals,side)
                    require(r['reward']!=1 or classification=='own','Counterexample after acceptance')
                    out.update(drives=signals,response=classification)
            yield out


def controls(index,pin,waves,prefix):
    """One applicable drive per delivery. Prefer first failing schedule, else use final drive."""
    for info,params,r,d in documents(index.parent,index,pin,waves):
        if r['category'] not in ('transition_mismatch','pass'):
            continue
        base,bank,device,p,q = params
        text = d['submission']
        side = base['tasks'].index(device.name)
        for j,drives in enumerate(m.review.response.stimuli(bank,p,q)):
            material = drives[side]
            obs = rp.sim.run(bank,device,material,text,prefix)
            if obs['status']!='pass':
                break
        require(obs['source']==r['source'],'File mismatch')
        yield dict(task=device.name,control=r['trial'],delivery=r['source'],drive=j,
                   expect=rp.sim.observation(obs),length=material[2],source=obs['rtl'],
                   bench=obs['bench'],vectors=obs['vectors']),material,rp.sim.ports.strip_comments(text)


def summarize(rows,waves):
    def counts(seq):
        return dict(starts=len(seq),submitted=sum(r['submitted'] for r in seq),
                    success=sum(r['reward']==1 for r in seq),edited=sum(r['edited'] for r in seq),
                    unchanged=sum(r['unchanged'] is True for r in seq),
                    null=sum(r['reward'] is None for r in seq),responses=Counter(r.get('response') for r in seq
                                                                              if 'response' in r))
    pairs = defaultdict(list)
    for row in rows:
        pairs[row['parent'],row['trial'].split('-')[1]].append(row)
    require(len(pairs)==6*waves and all(len(a)==2 and len({r['panel'] for r in a})==2
                                        for a in pairs.values()),'Incomplete parents')
    return dict(overall=counts(rows),preserve=counts([r for r in rows if r['compliant']]),
                change=counts([r for r in rows if not r['compliant']]),pairs=len(pairs),
                both=sum(all(t['reward']==1 for t in a) for a in pairs.values()))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--sha256',required=True)
    cli.add_argument('--waves',type=int,choices=(1,2,3),required=True)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    rows = list(evaluate(args.index,args.sha256,args.waves,args.prefix))
    print(summarize(rows,args.waves))
    print(freeze(args.out,rows))
