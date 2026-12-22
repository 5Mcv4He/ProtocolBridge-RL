"""Independent reconstruction of the post-intervention diagnostic wave."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import digest,freeze,require,read
from . import alarm_disagreement as gap,alarm_entry as entry,interruptions,research,industrial,snapshots

INDEX = '885c9b16cbf15b415cbb37a83eec94243801c382be31586b3ac326dfe47e286c'
DEV = entry.DATA.parent/'development'
sim = gap.sim


def decisions(prefix=None):
    seen,replicas,witnesses = set(),Counter(),set()
    requests = 0
    refs = entry.consume.authenticated(DEV/'alarm-4.jsonl',INDEX)
    for (key,pairs),ref in zip(research.blocks(entry.ALARM,3),refs,strict=True):
        require(ref['batch']==key,'Out of order')
        docs = list(read(DEV/key/'records.jsonl'))
        with gap.review([(d['slot'],d.get('submission','')) for d in docs]):
            rows,_ = interruptions.verify_batch(DEV,ref,pairs,seen)
        for (item,s),r,d in zip(pairs,rows,docs,strict=True):
            _,case,start = entry.tasks.panel()[item['key']]
            require(d['initial']=={'spec.md':case.spec(),'target.sv':start}
                    and d['model']=='deepseek-flash' and not d['exact_weights'],'Input drift')
            replicas[(case.device.name,case.level)] += 1
            requests += r['requests']
            if r['public_gap']:
                witnesses.add(r['trial'])
                gap.evidence(s,d['submission'],prefix,bool(prefix))
            yield case,r,d
    require(len(seen)==requests and witnesses==set(gap.PINS) and
            len(replicas)==6 and set(replicas.values())=={3},'Incomplete enrollment')


def jobs(prefix):
    for case,r,doc in decisions(prefix):
        if not r['submitted']:
            continue
        text = doc['submission']
        require(sim.fingerprint(text)==r['source'] and not entry.Grade(case,prefix).policy(text),
                'Changed delivery or ineligible HDL')
        raw = sim.ports.strip_comments(text)
        mat = case.material('terminal')
        result = sim.challenge.simulate(prefix,mat,raw)
        require(result['status'] in ('pass','counterexample') and
                (result['status']=='pass')==(r['reward']==1),'Wrong terminal result')
        # The reviewed public/terminal gap already has its own industrial evidence.
        if r['public_gap']:
            continue
        yield dict(task=doc['slot']['task'],control=r['trial'],delivery=r['source'],length=mat[2],
                   source=sim.fingerprint(raw),bench=sim.fingerprint(mat[0]),
                   vectors=sim.fingerprint(mat[1]),expect=sim.observation(result)),mat,raw


SCORES = '22075b9cabce773fd445f60c9aed5256fa6a2612f957a1077b31a0747e1df5e9'
PREVIOUS = '0e98a854d682f59a0ed6051140509147d84c906db508f0c626265bff038f53fb'
PANELS = {
    'sample-vcs':'15327f0594dbccb1392c4db9b4a7f0f1c9a0516979e5b648746a6ed3ecac71e7',
    'review-vcs':'61ff7c723af3f33b445b0409922052cd5e41c8aeb76726f16b9221801eeff073',
    'extended-vcs':'aa424b6612b44c26bdeb601eb30ac95a3281133557da84d0996cb0a0ed7902d7',
    'alarm-vcs':'b391dea090a5c7546c14f942503170a4dd05a605f7c3b3a55555ecd8faa7cd14',
    'disagreement-alarm-round1-001':gap.PINS['alarm-round1-001'],
    'transfer-vcs':'626046ca5bd4e562b5d90d13698855d8e8369a41e24612c0aada0b6613a277eb',
    'monitor-vcs':entry.VCS,'scores-vcs':SCORES,
}
monitor = snapshots.MONITOR


def panel(name):
    folder = monitor.directory if name in ('scores-vcs','transfer-vcs') else entry.DATA
    return entry.consume.authenticated(folder/(name+'.jsonl'),PANELS[name])


def match(generated,records):
    for (info,_,_),receipt in zip(generated,records,strict=True):
        require(info.items()<=receipt.items() and sim.observation(receipt)==info['expect']
                and receipt['compile_exit']==receipt['run_exit']==0,'Unmatched physical receipt')


def crossed(prefix):
    """Score the same submission on all alternative rules. Never count these as launches."""
    for case,r,d in decisions():
        matrix = {}
        if r['submitted']:
            for level in entry.tasks.LEVELS:
                other = entry.tasks.Case(case.bank,case.device,level)
                matrix[level] = {stage:other.grade(d['submission'],stage,prefix)['reward']
                                 for stage in ('terminal','heldout')}
            require(matrix[case.level]['terminal']==r['reward'],'Replay drift')
        yield dict(trial=r['trial'],family=r['family'],rule=case.level,reward=r['reward'],
                   submitted=r['submitted'],source=r['source'],checks=matrix)


def industry(root):
    """Physical jobs include controls. Count model trials only with a direct file binding."""
    old = industrial.ROOT/'results'
    previous = entry.consume.single(entry.consume.authenticated(old/'industry-update.jsonl',PREVIOUS))
    first = entry.consume.single(entry.consume.authenticated(old/'industry.jsonl',previous['original']))
    deliveries = {r['trial']:r['source'] for r in entry.consume.rows(root,monitor.current,phase='V')
                  if r['submitted']}
    old_trials = set(first['sample']['trials'])|set(previous['response_trials'])
    require(len(old_trials)==previous['trial_bound'] and
            len({deliveries[t] for t in old_trials}|{previous['shared_file']})==previous['all_simulated_files'],
            'Changed historical sample')
    events,links = [],{}
    for name in PANELS:
        for r in panel(name):
            require(sim.observation(r)==r['expect'],'Unexpected VCS result')
            for key,tool in [('compile','VCS'),('run','simv')]:
                require(r[key+'_exit']==0 and r[key+'_seconds']>0,'Missing physical run')
                events.append(dict(tool=tool,seconds=r[key+'_seconds']))
            if name in ('sample-vcs','review-vcs','scores-vcs'):
                t = r['control']
            elif name.startswith('disagreement-') and r['variant']=='model' and r['stage']=='terminal':
                t = name.removeprefix('disagreement-')
            else:
                continue
            require(t not in links and deliveries[t]==r['delivery'],'Unbound or repeated submission')
            links[t] = r['delivery']
    require(not old_trials.intersection(links),'Overlapping samples')
    extra = industrial.tally(events)
    totals = dict(previous['total'])
    for tool,stats in extra.items():
        totals[tool] = {k:round(v+totals[tool][k],4) for k,v in stats.items()}
    trials = old_trials|set(links)
    files = {deliveries[t] for t in trials}
    return dict(root=monitor.current,previous=PREVIOUS,panels=PANELS,increment=extra,total=totals,
                added=sorted(links),trial_bound=len(trials),submissions=len(deliveries),
                linked_files=len(files),including_file_only=len(files|{previous['shared_file']}),
                submitted_files=len(set(deliveries.values())))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    from . import alarm_transfer,alarm_windows
    monitor.validate()
    match(alarm_transfer.jobs(args.prefix),panel('transfer-vcs'))
    args.out.mkdir(parents=True)
    require(freeze(args.out/'controls.jsonl',[i for i,_,_ in entry.tasks.validate(args.prefix)])==entry.OPEN,
            'Open controls drifted')
    match(entry.tasks.validate(args.prefix,True),panel('monitor-vcs'))
    match(jobs(args.prefix),panel('scores-vcs'))
    print(freeze(args.out/'crossed.jsonl',list(crossed(args.prefix))))
    print(freeze(args.out/'windows.jsonl',list(alarm_windows.study(args.prefix))))
    print(freeze(args.out/'transfer.jsonl',list(alarm_transfer.report(args.prefix))))
    print(freeze(args.out/'industry.jsonl',[industry(args.root)]))
