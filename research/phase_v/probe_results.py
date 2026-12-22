"""Score probe programs, separating acquisition validity and diagnostic coverage."""
from collections import Counter, defaultdict
import json

from research.phase_iv6.coverage import require,freeze
from . import (consume, probe_wave as wave, production_results as base, sample_metrics,
               sample_wave, stream_delivery, stream_replay)

ROOT = stream_delivery.ROOT.parent.parent/'probe-study'
PLAN = 'caff79184b6f7b05d1ca0d44d0db3d22a1f92dc778f7fa708306840a04dbe8df'


def mechanism(entry,text,verdict):
    bank,_,_,p = entry
    gate = bank.engine
    if verdict['reward'] is None:
        return 'invalid'
    if bank.stem=='adaptive':
        facts = verdict['coverage']
        if facts['anticipating_pairs']:
            return 'anticipation'
        if facts['indistinct_pairs']:
            return 'indistinct'
        return 'optimal' if facts['work']==facts['minimum'] else 'cost'
    if bank.stem=='cancellation':
        word = gate.parse(text.encode())
        if not gate.legal_by_pins(word):
            return 'illegal_schedule'
        if not gate.design.allowed(word,p.both):
            return 'wrong_allocation'
        if gate.pin_result(word)!=p.goal:
            return 'incorrect_partition'
        return 'optimal' if word in gate.design.solutions(p) else 'nonminimal'
    if bank.stem=='search':
        return gate.design.evaluate(p,text)[1]
    require(bank.stem in ('stereo','responses'),'Unknown task')
    return verdict['category']


def matches(entry,text):
    bank,_,_,p = entry
    g = bank.engine
    if bank.stem=='adaptive':
        # The frontier records lengths, not an exhaustive set of programs.
        paths = p.parse(text.encode())
        if tuple(map(len,paths)) not in p.optima()[1]:
            return False
        decisions = {}
        model = p.base.model
        for name,path in zip(p.hypotheses,paths,strict=True):
            state = base.review.search.initial(model)
            history = ()
            for op in path:
                if decisions.setdefault(history,op)!=op:
                    return False
                state,observations = base.review.search.step(model,state,op)
                history += ((op,tuple(x[model.FAULTS.index(name)] for x in observations)),)
            if history in decisions or not model.complete(state[0]):
                return False
            decisions[history] = None
        return True
    if bank.stem=='stereo':
        return tuple(json.loads(text)) in g.design.solutions(p)
    if bank.stem=='search':
        return tuple(json.loads(text)) in p.solutions()
    if bank.stem=='cancellation':
        return g.parse(text.encode()) in g.design.solutions(p)
    from task_families.response_slots import probe_grade
    return probe_grade.parse(p.base,text.encode()) in g.search.solutions(p)


def previous():
    seen = stream_delivery.previous()
    for _,doc in base.documents(stream_delivery.ROOT,stream_delivery.wave.index(),
                                stream_delivery.manifest(),stream_delivery.wave):
        for call in doc['calls']:
            uid = call['response']['id']
            require(uid and uid not in seen,'Repeated response')
            seen.add(uid)
    return seen


def audit(folder,pins,prefix):
    entries = wave.index()
    require(pins['plan']==PLAN,'Study drift')
    seen = previous()
    initial = len(seen)
    rows,meters = [],[]
    for ref,jobs in base.sample_release.batches(folder,pins,list(wave.blocks(entries))):
        block,cost = sample_wave.batch(folder/'sessions',ref,jobs,seen,entries,prefix)
        meters.append(dict(cost,batch=ref['batch']))
        for r,j in zip(block,jobs,strict=True):
            rows.append(dict(r,arm=j['arm'],pair=j['pair'],batch=ref['batch'],window=ref['batch'],
                             component=j['stem'],phase='V',panel='probes',current_reward=r['reward'],
                             current_repair=r['repair'],study_role='test_design',parent_trial=None,
                             eligibility=dict(outside_panels=False,reason='shared_probe_material')))
    require(len(seen)-initial==sum(r['requests'] for r in rows),'Unlinked response')
    for r,(j,d) in zip(rows,base.documents(folder,entries,pins,wave),strict=True):
        entry = entries[j['config']]
        require(j['trial']==r['trial'],'Reordered study')
        if j['stem']=='cancellation':
            from research.phase_ii.audit import fingerprint
            r['fault_parents'] = {trial:fingerprint(text) for trial,text in entry[0].engine.implementations()}
        checked = stream_replay.revisions(entry,d,prefix)
        r['cross'] = dict(checked,config=j['config'])
        r['reason'] = 'no_submission'
        if checked['final']:
            answer = d['submission']
            verdict = checked['final']['assigned']
            r['reason'] = mechanism(entry,answer,verdict)
            if r['reward'] is not None:
                require(int(matches(entry,answer))==r['reward']==int(r['reason'] in ('optimal','pass')),
                        'Program space and terminal decision disagree')
    return rows,meters


def pairs(rows):
    groups = defaultdict(dict)
    for r in rows:
        sides = groups[r['stem'],r['pair'],r['wave']]
        arm = 'blank' if r['arm']=='blank' else 'supplied'
        require(arm not in sides,'Repeated position')
        sides[arm] = r
    for (stem,key,wave_id),g in groups.items():
        a,b = g['blank'],g['supplied']
        require(a['initial']!=b['initial'] and all(a[k]==b[k] for k in (
            'spec','task','limits','model','feedback','verifier','family')), 'Different context')
        yield dict(stem=stem,task=key,wave=wave_id,trials=[a['trial'],b['trial']],
                   result='both' if a['reward']==b['reward']==1 else 'blank' if a['reward']==1
                   else 'supplied' if b['reward']==1 else 'neither')


def build(out,pins,prefix):
    out.mkdir(parents=True,exist_ok=False)
    require(pins['prior']==stream_delivery.PIN,'Unknown study predecessor')
    rows,meters = audit(ROOT,pins,prefix)
    matched = list(pairs(rows))
    require(len(matched)==129,'Unpaired')
    report = dict(total=sample_metrics.counts(rows),cost=base.cost(rows,meters),
                  pairs=freeze(out/'matched.jsonl',matched),meters=freeze(out/'meters.jsonl',meters))
    for field in ('stem','family','origin'):
        report[field] = {k:dict(sample_metrics.counts(block),reasons=Counter(r['reason'] for r in block))
                         for k,block in sample_metrics.grouped(rows,field).items()}
    report['contrasts'] = {k:Counter(p['result'] for p in matched if p['stem']==k)
                           for k in report['stem']}
    return rows,report


def hardware(entry,text):
    from task_families.framed_capture import isolation_grade
    from task_families.response_slots import probe_grade
    bank,_,_,p = entry
    g = bank.engine
    raw = text.encode()
    if bank.stem=='adaptive':
        yield g.hardware(p.base.model,p.parse(raw))
    elif bank.stem=='responses':
        yield g.hardware(p.base,[probe_grade.parse(p.base,raw)],'negative')
    elif bank.stem=='stereo':
        yield g.hardware([isolation_grade.parse(raw)],'reverse')
    elif bank.stem=='cancellation':
        word = g.parse(raw)
        if g.legal_by_pins(word):
            for flags in g.design.PROFILES:
                yield g.hardware(1,flags,[word])
    else:
        require(bank.stem=='search','Unhandled probe')


def examples(folder,entries,pins,prefix):
    """First executable binary result per mechanism, family, start and outcome."""
    from research.phase_ii.audit import fingerprint
    chosen = set()
    for j,d in base.documents(folder,entries,pins,wave):
        reward = d['audit']['reward']
        key = j['stem'],j['family'],j['arm'],reward
        if reward is None or key in chosen:
            continue
        entry = entries[j['config']]
        text = d['submission']
        require(fingerprint(text)==d['audit']['source'] and matches(entry,text)==reward,
                'Unconfirmed program')
        for n,(mat,rtl) in enumerate(hardware(entry,text)):
            chosen.add(key)
            actual = base.review.verify.simulate(mat,rtl,prefix)
            info = dict(task=j['pair'],trial=j['trial'],control=f"{j['trial']}-{n}",
                        delivery=fingerprint(text),source=fingerprint(rtl),bench=fingerprint(mat[0]),
                        vectors=fingerprint(mat[1]),length=mat[2],expect=base.observation(actual))
            require(info['expect']==dict(status='pass',observations=mat[2]),'Fault lane drift')
            yield info,mat,rtl


def unresolved(folder,pins):
    """Expose only the first failed precondition, never promote an invalid submission."""
    entries = wave.index()
    for j,d in base.documents(folder,entries,pins,wave):
        if d['audit']['reward'] is not None:
            continue
        bank,_,_,p = entries[j['config']]
        reason = d['audit']['stop']
        if 'submission' in d:
            answer = d['submission']
            raw = answer.encode()
            try:
                ops = json.loads(answer)
            except (ValueError,RecursionError):
                reason = 'bad_json'
            else:
                if bank.stem=='adaptive':
                    try:
                        p.parse(raw)
                    except ValueError as exc:
                        reason = str(exc)
                    else:
                        raise ValueError('Unexplained adaptive null')
                elif ops==[]:
                    reason = 'empty'
                elif bank.stem=='responses':
                    rules = bank.engine.design
                    require(len(ops)>rules.LIMIT[p.base] or
                            not all(op in rules.OPS[p.base] for op in ops),'Unexplained response null')
                    reason = 'length' if len(ops)>rules.LIMIT[p.base] else 'opcode'
                elif bank.stem=='search':
                    require(len(ops) not in (3,4),'Unknown search null')
                    reason = 'length'
                else:
                    require(bank.stem=='stereo' and len(ops)==5 and
                            any(i<7 or i>9 for i in ops[:4]),'Unknown audio null')
                    reason = 'range'
        yield dict(trial=j['trial'],stem=j['stem'],submitted='submission' in d,reason=reason)


def industrial(folder,pins,prefix):
    vcs = list(consume.authenticated(folder/'vcs.jsonl',pins['vcs']))
    for (info,_,_),r in zip(examples(folder,wave.index(),pins,prefix),vcs,strict=True):
        require(info.items()<=r.items(),'Changed industrial input')
        base.verify(info,r)
    return dict(runs=len(vcs),trials=len({r['trial'] for r in vcs}),
                deliveries=len({r['delivery'] for r in vcs}),
                compile_seconds=sum(r['compile_seconds'] for r in vcs),
                run_seconds=sum(r['run_seconds'] for r in vcs))


PIN = '52f43a19496ddd4d4716117636abe82fc4765b88d207467816cddf1e0206cd83'


def manifest():
    pins = consume.single(consume.authenticated(ROOT/'release.jsonl',PIN))
    require(pins['plan']==PLAN and pins['prior']==stream_delivery.PIN,'Wrong study')
    return pins


def table(name):
    if name in ('requirements','extensions'):
        return consume.authenticated(ROOT/(name+'.jsonl'),consume.single(table('integration'))[name])
    require(name in ('summary','matched','integration','industry','unresolved'),'Unknown evidence')
    return consume.authenticated(ROOT/(name+'.jsonl'),manifest()['pairs' if name=='matched' else name])


if __name__=='__main__':
    from argparse import ArgumentParser
    from pathlib import Path
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    cli = sub.add_parser('build')
    cli.add_argument('out',type=Path)
    cli.add_argument('prefix',type=Path)
    cli.add_argument('--join',type=Path,nargs=11,
                     metavar=('ROOT','CLOCK','SAMPLES','TESTS','CODEC','HISTORY','INCREMENT',
                              'PRIOR','PROGRAMS','FLOW','FLOW_IDS'))
    args = parser.parse_args()
    pins = manifest()
    if args.command=='summary':
        print(json.dumps(dict(consume.single(table('summary')),industry=consume.single(table('industry')),
                              census=consume.single(table('integration'))['census']),indent=2))
    elif args.command=='trace':
        print(json.dumps(consume.single(d for j,d in base.documents(ROOT,wave.index(),pins,wave)
                                        if j['trial']==args.trial)))
    else:
        rows,stats = build(args.out,pins,args.prefix)
        require(freeze(args.out/'summary.jsonl',[stats])==pins['summary'] and
                stats['pairs']==pins['pairs'],'Pair summary drift')
        require(freeze(args.out/'industry.jsonl',[industrial(ROOT,pins,args.prefix)])==
                pins['industry'],'Industrial ledger drift')
        require(freeze(args.out/'unresolved.jsonl',unresolved(ROOT,pins))==pins['unresolved'],
                'Null audit drift')
        if args.join:
            data = stream_delivery.integrate(rows,*args.join[:4],args.out,*args.join[4:9],
                                             followup=(*args.join[9:],ROOT))
            require(freeze(args.out/'integration.jsonl',[data])==pins['integration'],'Ledger drift')
