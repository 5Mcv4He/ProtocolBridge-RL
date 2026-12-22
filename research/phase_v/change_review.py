"""A change request may also require retaining an already compliant implementation."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,require,freeze
from . import consume,release,rule_pairs as rp,rule_response as response,semantics as sem

PIN = '9bb8c5a9dbb9e6c48bfc3b8f37659fdb6b9a58e3784368dbc96fe6220127c736'
VERSION = 'retain-or-change-v1'
PROMPT = ('Review target.sv against the requirements below. It may already comply. '
          'Submit the full module, unchanged if appropriate.\n\n')


def cases(root,pin=release.CURRENT):
    folder = release.DATA/'results'
    rows = list(consume.authenticated(folder/'rule-response.jsonl',PIN))
    parents = rp.drafts(root,pin)
    panel = consume.authenticated(folder/'rule-pairs.jsonl',rp.PIN)
    for (bank,p,q),base in zip(rp.pairs(),panel,strict=True):
        require(base['tasks']==[p.name,q.name],'Contract drift')
        for row in rows:
            if row['classification']!='opposite' or row['task'] not in base['tasks']:
                continue
            trial = row['trial']
            parent = consume.single(x for x in parents[row['task']] if x['trial']==trial)
            start = rp.input_text(parent)
            require(rp.fingerprint(start)==row['source'] and parent['current_reward']==0,
                    'Unexpected parent')
            for i,d in enumerate((p,q)):
                require(rp.fingerprint(rp.prompt(d))==base['specs'][i] and
                        sem.key(bank.engine.Grade(d).files)==base['verifier'],'Changed task')
                spec = PROMPT+rp.prompt(d)
                identity = sem.identity(spec,'target.sv',start,d.family,VERSION,d.name,'review',[trial])
                expected = 0 if row['task']==d.name else row['opposite_grade']['reward']
                yield (dict(identity,partition='diagnostic',parent_group=parent['joint'],
                            origin=row['task'],starter_reward=expected,verifier=base['verifier']),
                       spec,start,(base,bank,d,p,q))


def grade(identity,params,src,prefix):
    base,bank,d,p,q = params
    result = rp.score(base,bank,d,p,q,src,prefix)
    if d.observer and result['reward']==1:
        side = base['tasks'].index(d.name)
        mirror = response.stimuli(bank,p,q)[1][side]
        obs = rp.sim.run(bank,d,mirror,src.read_bytes().decode(),prefix)
        require(obs['source']==result['source']==digest(src),'Candidate drift')
        result['checks'].append(obs['status'])
        result['reward'] = int(obs['status']=='pass')
    return dict(result,underlying=result['problem'],problem=identity['problem'],version=VERSION)


def controls(root,prefix):
    seen = set()
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for info,spec,start,params in cases(root):
            base,bank,d,p,q = params
            require(info['problem'] not in seen,'Repeated start')
            seen.add(info['problem'])
            other = p if d==q else q
            runs = []
            for label,code,expected in [('retain',start,info['starter_reward']),
                                        ('alternative',d.source(bank.engine.design.LEGAL[1]),1),
                                        ('other_rule',other.source(bank.engine.design.LEGAL[0]),0)]:
                path.write_bytes(code.encode())
                result = grade(info,params,path,prefix)
                require(result['reward']==expected,'Control mismatch')
                if not expected:
                    require('transition_mismatch' in result['checks'],'Not a functional rejection')
                runs.append(dict(result,role=label))
            yield dict(info,controls=runs)
    require(len(seen)==12,'Missing review case')


def challenges(root,prefix):
    """Industrial sample: every failure matching the other rule under the first drive."""
    folder = release.DATA/'results'
    parents = rp.drafts(root)
    rows = consume.authenticated(folder/'rule-response.jsonl',PIN)
    for row in rows:
        if not row['checks'][0][1-row['side']]:
            continue
        trial = row['trial']
        parent = consume.single(x for x in parents[row['task']] if x['trial']==trial)
        text = rp.input_text(parent)
        require(rp.fingerprint(text)==row['source'],'Unexpected delivery')
        bank,p,q = consume.single((b,p,q) for b,p,q in rp.pairs() if row['task'] in (p.name,q.name))
        for j,side in enumerate(response.stimuli(bank,p,q)):
            for k,(d,m) in enumerate(zip((p,q),side,strict=True)):
                result = rp.sim.run(bank,d,m,text,prefix)
                expect = rp.sim.observation(result)
                require((expect['status']=='pass')==row['checks'][j][k],'Observation changed')
                yield dict(task=row['task'],trial=trial,control=f'{trial}-{j}-{k}',against=d.name,
                           expect=expect,length=m[2],source=result['rtl'],delivery=row['source'],
                           bench=result['bench'],vectors=result['vectors']),m,rp.sim.ports.strip_comments(text)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['controls','start','score'])
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--problem')
    cli.add_argument('--src',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    if args.action=='controls':
        print(freeze(args.out,list(controls(args.root,args.prefix))))
    else:
        info,spec,start,params = consume.single(c for c in cases(args.root) if c[0]['problem']==args.problem)
        if args.action=='start':
            args.out.mkdir(parents=True)
            (args.out/'spec.md').write_bytes(spec.encode())
            (args.out/'target.sv').write_bytes(start.encode())
        else:
            require(args.src,'Missing submission')
            print(freeze(args.out,[grade(info,params,args.src,args.prefix)]))
