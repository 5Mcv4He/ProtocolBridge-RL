"""Check paired bridge repairs with transaction tables independent of the step model."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from . import clocked_bank as cb,interruptions,cancellation as sim,consume
from research.phase_iv6.coverage import read,require

DATA = cb.DATA.parent/'clocked'
CONTROLS = '343f0cb9ba482ea02c623c0bb973d6a685e23039812c197b36ce09cf9edfe8b3'
PILOT = '6b363b55d3be4679fa1a3ca866477de01fbe75f5d304c8a0dec966910168184b'


def timing(target,byte,mode="original"):
    """Offer a new address at completion. Perturb every non-owning bus phase."""
    require(mode in ('original','writes','early'),'Unknown schedule')
    idle = (0,)*9
    ready = (1,)+(0,)*8
    rows,want = [],[]
    def cycle(inputs,outputs):
        rows.append(inputs)
        want.append(outputs)
    for lane in range(4):
        for write in ((1,) if mode=='writes' else (0,1)):
            for wait in (0,2):
                for err in (0,1):
                    addr = 0x98+lane
                    value = 0x83519DF0+lane
                    cycle((1,1,255,1,1,2,3,3),idle)
                    cycle((0,1,addr,write,1,2,3,3),ready)
                    if write or mode!='early':
                        cycle((0,1,23,1-write,value,4,3,3),idle)
                    mask = (1<<lane if byte else 15) if write else 0
                    pins = (0x98,write,mask,value if write else 0)
                    cycle((0,1,17,0,6,7,3,3),(0,0,0,1,0,*pins))
                    access = (0,0,0,1,1,*pins)
                    for j in range(wait):
                        cycle((0,1,50+j,0,8,9,2,3),access)
                    cycle((0,0,31,1,11,0xCADE,1,2+err),access)
                    if err:
                        cycle((0,1,240,0,12,0,0,0),(0,1)+(0,)*7)
                    cycle((0,1,5,1,13,14,3,3),(1,err,0 if write or err else 0xCADE)+(0,)*6)
                    cycle((0,0,99,0,14,15,1,0),idle)
                    cycle((0,0,22,0,15,16,1,0),(0,0,0,1,0,4,1,2 if byte else 15,14))
                    # Cancel at the first access of this second transaction.
                    cycle((1,1,240,0,17,18,3,3),idle)
                    cycle((0,0,120,1,18,19,0,0),ready)
    return sim.edge_audit.separate(sim.pack(target,rows,want,1))


def samples():
    dev = DATA.parent/'development'
    refs = consume.authenticated(dev/'bridgepair-3.jsonl',PILOT)
    seen = set()
    for (name,pairs),ref in zip(cb.research.blocks(cb.BRIDGE,3),refs,strict=True):
        require(name==ref['batch'],'Unexpected enrollment')
        batch,_ = interruptions.verify_batch(dev,ref,pairs,seen)
        for r,d in zip(batch,read(dev/name/'records.jsonl'),strict=True):
            yield r,d


def jobs(prefix):
    (row,bank,_,p,q) = next(cb.BRIDGE.catalog())[2][-1]
    require([p.name,q.name]==['finite_ahb_apb_v1_word_design_v1','finite_ahb_apb_v1_byte_design_v1'],
            'Changed direction')
    candidates = [(t.name+'-'+k,t.source(k)) for t in (p,q) for k in bank.engine.design.LEGAL]
    candidates.extend((r['trial'],d['submission']) for r,d in samples() if r['submitted'])
    for i,target in enumerate((p,q)):
        mat = timing(target,i==1)
        for label,text in candidates:
            require(not bank.engine.Grade(target).policy(text),'Ineligible HDL')
            raw = sim.ports.strip_comments(text)
            obs = sim.observation(sim.challenge.simulate(prefix,mat,raw))
            require(obs['status'] in ('pass','counterexample'),'Unresolved timing case')
            if not label.startswith('bridgepair-'):
                require((obs['status']=='pass')==label.startswith(target.name+'-'),'Reference mismatch')
            yield dict(task=target.name,control=label,delivery=sim.fingerprint(text),length=mat[2],
                       source=sim.fingerprint(raw),bench=sim.fingerprint(mat[0]),
                       vectors=sim.fingerprint(mat[1]),expect=obs),mat,raw


def isolate(prefix):
    for result,doc in samples():
        item,s,(info,text,start,(row,bank,target,p,q)) = cb.BRIDGE.cases[result['config']]
        other = q if p==target else p
        out = dict(trial=result['trial'],problem=item['key'],delivery=result['source'],
                   assigned=target.mode,reward=result['reward'],tests=result['tests'],untested=result['untested'])
        rtl = doc['submission']
        require(sim.fingerprint(rtl)==out['delivery'],'Source mismatch')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'target.sv'
            path.write_bytes(rtl.encode())
            for d in (target,other):
                score = cb.rp.score(row,bank,d,p,q,path,prefix)
                if d==target:
                    require(result['reward']==score['reward'],'Wrong judgment')
                body = {}
                for label in ('original','writes','early'):
                    mat = timing(d,d==q,label)
                    body[label] = sim.run(bank,d,mat,rtl,prefix)
                out[d.mode] = dict(strict=score,probes=body)
        yield out


def restore(text):
    """A controlled source intervention scoped to the five observed programs."""
    import re
    pattern = (r'if\s*\(hwrite\)\s*state\s*<=\s*(S_\w+);\s*'
               r'else\s*state\s*<=\s*S_\w*SETUP;')
    text,n = re.subn(pattern,r'state <= \1;',text)
    text,m = re.subn(r'hwrite\s*\?\s*S_DATA\s*:\s*S_SETUP','S_DATA',text)
    require(n+m==3,'Unknown transition sites')
    return text


def variants():
    for result,doc in samples():
        _,_,(_,_,_,params) = cb.BRIDGE.cases[result['config']]
        yield result,params,'early',doc['submission']
        if result['reward']==0:
            yield result,params,'restored',restore(doc['submission'])


def interventions(prefix):
    for r,(row,bank,d,p,q),stage,text in variants():
        mat = timing(d,d==q,'early' if stage=='early' else 'original')
        actual = sim.run(bank,d,mat,text,prefix)
        raw = sim.ports.strip_comments(text)
        expect = {k:v for k,v in actual.items() if k not in
                  ('bank','task','family','observer','source','rtl','length','bench','vectors')}
        yield dict(task=d.name,control=r['trial']+'-'+stage,parent=r['source'],delivery=sim.fingerprint(text),
                   length=mat[2],source=sim.fingerprint(raw),bench=sim.fingerprint(mat[0]),
                   vectors=sim.fingerprint(mat[1]),expect=expect),mat,raw


def fixes(prefix):
    for r,(row,bank,d,p,q),stage,text in variants():
        if stage=='early':
            continue
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'target.sv'
            path.write_bytes(text.encode())
            result = cb.rp.score(row,bank,d,p,q,path,prefix)
            other = cb.rp.score(row,bank,q if p==d else p,p,q,path,prefix)
            yield dict(trial=r['trial'],parent=r['source'],assigned=result,opposite=other)


def earlier(root,prefix):
    from .snapshots import CLOCKED
    params = {p[2].name:p for _,_,(_,_,_,p) in cb.BRIDGE.catalog()}
    for r in consume.rows(root,CLOCKED.current,phase='V'):
        if r['task'] not in params or not r['submitted']:
            continue
        require(r['study_role'] in ('development','standard'),'Unexpected role')
        subdir = 'formal' if r['study_role']=='standard' else 'development'
        path = DATA.parent/subdir/r['window']/'records.jsonl'
        doc = consume.single(x for x in read(path) if x['slot']['trial']==r['trial'])
        text = doc['submission']
        require(sim.fingerprint(text)==r['source'],'Changed file')
        row,b,d,p,q = params[r['task']]
        probes = {mode:sim.run(b,d,timing(d,d==q,mode),text,prefix)
                  for mode in ('original','early','writes')}
        yield dict(trial=r['trial'],source=r['source'],role=r['study_role'],task=d.name,
                   current=r['current_reward'],probes=probes)


def response(text):
    """Remove just the extra response delay in the program with two faults."""
    old = 'state   <= S_WAIT_COMPLETION;'
    require(text.count(old)==1,'Expected exactly one extra wait')
    return text.replace(old,'state   <= perr[0] ? S_ERROR_WAIT : S_RESPONSE;')


def factorial(prefix):
    """Post hoc control matrix. No model, feedback or official reward changes."""
    r,doc = consume.single((a,b) for a,b in samples() if a['trial']=='bridgepair-round2-000')
    _,_,(_,_,_,params) = cb.BRIDGE.cases[r['config']]
    row,b,d,p,q = params
    for capture in (False,True):
        for retire in (False,True):
            text = doc['submission']
            if capture:
                text = restore(text)
            if retire:
                text = response(text)
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/'target.sv'
                path.write_bytes(text.encode())
                score = cb.rp.score(row,b,d,p,q,path,prefix)
                opposite = cb.rp.score(row,b,q if p==d else p,p,q,path,prefix)
            probes = {mode:sim.run(b,d,timing(d,d==q,mode),text,prefix)
                      for mode in ('original','early','writes')}
            yield dict(trial=r['trial'],parent=r['source'],capture=capture,retire=retire,
                       assigned=score,opposite=opposite,probes=probes)


def followups():
    """Private genealogy. Expose only the two workspace files to a solver."""
    for result,doc in samples():
        if result['reward']!=0:
            continue
        _,slot,(_,spec,_,params) = cb.BRIDGE.cases[result['config']]
        point = 'Clear the low two address bits.'
        require(spec.count(point)==1,'Changed bridge specification')
        revised = spec.replace(point,
            'For BOTH reads and writes accepted in cycle N, keep APB idle in N+1\n'
            'and issue setup in N+2 unless reset cancels the transfer.\n'+point)
        text = doc['submission']
        pin = cb.rp.fingerprint(revised)
        require(cb.rp.fingerprint(text)==result['source'],'Changed parent')
        key = cb.sem.key('read-latency-v2',pin,result['source'])
        yield dict(problem=key,trial=result['trial'],spec=pin,initial=result['source'],
                   verifier=slot['verifier'],parent_spec=slot['spec']),revised,text,params


FILES = {
    'industry':'4ecaa95bcd3d5012415f7e5468979d63b38b963d372a5bf090ed6c44ad34ddef',
    'controls':CONTROLS,
    'timing-vcs':'2cc5aa033d13f453bd36ff1461d57b2a334a66409d9b7fc1f6e8649a162f75ea',
    'intervention-vcs':'1d60a3d9b48ac6a4fec20526b3aa9cf39fb8927e7dee4cd3414aafceb4f5bdff',
    'crossed':'d659dff78b5c99b62c34a2c8da6aefa0c7bd3d34dc1b3efceded05a76914cb1b',
    'prior':'2b685243528fdd98f25722f17bccacd222ffd5c6bed79c0f038d4a1745c1a651',
    'fixes':'94100b7265b8d9c7e93499ffed4162046c061589828faa41f0d417007fc0d7fe',
    'factorial':'def55b55f6100dc40182e654de9941fd40cf0d1feff40422de9a5343dffc80f0',
    'followups':'9495f232db38830b34eb1db3e332985eb7dca23208f422c16601904aad01abe1',
}


def frozen(name):
    return list(consume.authenticated(DATA/(name+'.jsonl'),FILES[name]))


def check_event(info,receipt):
    require(all(receipt.get(k)==v for k,v in info.items()) and
            sim.observation(receipt)==info['expect'],'Industrial mismatch')
    for k,tool in [('compile','VCS'),('run','simv')]:
        require(receipt[k+'_exit']==0 and receipt[k+'_seconds']>0,'Missing tool evidence')
        yield dict(tool=tool,seconds=receipt[k+'_seconds'])


def industry(root,prefix):
    from . import industrial,snapshots,contrast_results
    contrast = snapshots.CONTRAST.directory
    old = consume.single(consume.authenticated(contrast/'industry.jsonl',
          '98daad94445c58e292e7009880527449fc373959f78560614095698e83816994'))
    prior = consume.single(consume.authenticated(snapshots.MONITOR.directory/'industry.jsonl',
          '609e7f72daf0d3fe70eec9c8fd235d5bb9374f615f50c0a2877f6aa576e3a1be'))
    updates = consume.single(consume.authenticated(industrial.ROOT/'results/industry-update.jsonl',prior['previous']))
    original = consume.single(consume.authenticated(industrial.ROOT/'results/industry.jsonl',updates['original']))
    submitted = {r['trial']:r['source'] for r in consume.rows(root,snapshots.CLOCKED.current,phase='V')
                 if r['submitted']}
    ids = set(prior['added']+updates['response_trials']+original['sample']['trials'])
    for r in consume.authenticated(contrast/'submitted.jsonl',contrast_results.SUBMITTED):
        for t,h in r['files'].items():
            require(submitted[t]==h,'Changed waveform submission')
            ids.add(t)
    require(len(ids)==old['trial_bound'] and len({submitted[t] for t in ids})==old['linked_files'],'Prior mismatch')
    events,added = [],set()
    for name,generate in [('timing-vcs',jobs),('intervention-vcs',interventions)]:
        for (info,_,_),receipt in zip(generate(prefix),frozen(name),strict=True):
            events.extend(check_event(info,receipt))
            t = info['control']
            if name=='timing-vcs' and t.startswith('bridgepair-'):
                require(t not in ids and submitted[t]==info['delivery'],'Unbound candidate')
                added.add(t)
    require(len(added)==6 and len(events)==62,'Incomplete panel')
    ids.update(added)
    extra = industrial.tally(events)
    total = dict(old['total'])
    for tool,values in extra.items():
        total[tool] = {k:round(v+total[tool][k],4) for k,v in values.items()}
    return dict(total=total,increment=extra,linked_files=len({submitted[t] for t in ids}),
                added=sorted(added),submissions=len(submitted),trial_bound=len(ids),root=snapshots.CLOCKED.current)


def verify(root,prefix):
    for key,rows in [('crossed',isolate(prefix)),('prior',earlier(root,prefix)),
                     ('fixes',fixes(prefix)),('factorial',factorial(prefix)),
                     ('industry',[industry(root,prefix)])]:
        require(list(rows)==frozen(key),'Changed '+key)


def workspace(trial):
    records = list(followups())
    require([r[0] for r in records]==frozen('followups'),'Changed repair task')
    return consume.single(r for r in records if r[0]['trial']==trial)


def start(trial,out):
    _,spec,text,_ = workspace(trial)
    out.mkdir(parents=True)
    (out/'spec.md').write_bytes(spec.encode())
    (out/'target.sv').write_bytes(text.encode())


def evaluate(trial,src,prefix):
    meta,_,_,(row,b,d,p,q) = workspace(trial)
    result = cb.rp.score(row,b,d,p,q,src,prefix)
    return dict(problem=meta['problem'],panel_problem=result['problem'],
                source=result['source'],reward=result['reward'],checks=result['checks'])




if __name__=='__main__':
    import json
    parser = ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='command',required=True)
    build = cmds.add_parser('start')
    build.add_argument('--trial',required=True)
    build.add_argument('--out',type=Path,required=True)
    score = cmds.add_parser('score')
    score.add_argument('--trial',required=True)
    score.add_argument('--src',type=Path,required=True)
    audit = cmds.add_parser('verify')
    audit.add_argument('--root',type=Path,required=True)
    for command in (score,audit):
        command.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    if args.command=='start':
        start(args.trial,args.out)
    elif args.command=='score':
        print(json.dumps(evaluate(args.trial,args.src,args.prefix),sort_keys=True))
    else:
        verify(args.root,args.prefix)
        print('Verified clocked bridge evidence')
