"""Offline diagnosis from tested inputs. No secondary evaluation or inference about unseen edits."""
from collections import Counter
from hashlib import sha256
import json

from research import cross_model_fifo_edit as fifo, cross_model_cohorts as cohorts
from research.cross_model_trim_starts import deletion_only, ex, qualify
from research.cross_model_checkpoint import read, sha, require, dump

OUT = cohorts.DIR/'diagnosis.json'


def observer(parent, initial):
    if parent.startswith('av4-'):
        origin = read(cohorts.ROOT/'trim-starts.json')['results'][parent]
        rows, wins, counts = qualify(origin['base'])
        required = max(counts.values())
        start = json.loads(initial)
        require(sha256(initial.encode()).hexdigest()==origin['initial'] and wins
                and deletion_only(rows,start), 'Wrong APB source')
        def apb(raw):
            try:
                candidate=json.loads(raw)
            except ValueError:
                return dict(reason='format')
            if not isinstance(candidate,list) or not candidate or not deletion_only(start,candidate):
                return dict(reason='scope')
            signatures, = {counts[m] for m,r in ex.subsequences(rows) if r==candidate}
            reason = ('collision' if signatures!=required else
                      'length' if len(candidate)!=origin['minimum'] else 'pass')
            return dict(reason=reason, length=len(candidate), separated=signatures, required=required)
        return apb
    info = read(fifo.OUTPUT)['records'][parent]
    require(info['source']==sha256(initial.encode()).hexdigest(), 'Wrong FIFO source')
    rows = fifo.objects.parse(fifo.C,initial.encode())
    def simulate(raw):
        try:
            candidate = fifo.objects.parse(fifo.C,raw.encode())
        except ValueError:
            return dict(reason='format')
        if len(candidate)!=len(rows):
            return dict(reason='length_change')
        delta = fifo.changes(rows,candidate)
        if delta>info['budget']:
            return dict(reason='scope',flips=delta)
        collisions = fifo.collisions(candidate)
        missing = [b for a,b in collisions if a=='direct']
        reason = ('miss' if missing else 'collision' if collisions and info['goal']=='isolate' else 'pass')
        return dict(reason=reason, cells=delta, undetected=missing, indistinguishable=collisions)
    return simulate


def inspect(parent,row):
    candidate=row['initial']['tests.json']
    check=observer(parent,candidate)
    seen=set()
    tests=[]
    def compare(raw,receipt,role):
        h=sha256(raw.encode()).hexdigest()
        require(receipt['source_sha256']==h and receipt['evaluation_role']==role,'Wrong evaluation source')
        observation=check(raw)
        kind=observation['reason']
        invalid=kind in ('scope','format','length_change')
        require(receipt['reward']==(None if invalid else int(kind=='pass')) and
                (receipt['category']=='invalid_submission' if invalid else
                 receipt['verification_complete'] and receipt['compile_exit']==receipt['simulation_exit']==0
                 and receipt['checked']>0),'Prediction disagrees with executed test')
        return dict(source=h,**observation)
    for e in row['trace']:
        if not e['executed']:
            continue
        if e['action']['tool']=='edit':
            candidate=e['action']['content']
        if e['action']['tool']=='test':
            idx=e['action_index']
            observation=compare(candidate,row['public'][f'public-{idx:02d}'],'public')
            require(observation['source']==e['observation']['source_sha256'],'Detached feedback')
            tests.append(dict(action=idx,delivered=e['observation_delivered'],
                              repeated=observation['source'] in seen,**observation))
            seen.add(observation['source'])
    require(len(tests)==len(row['public']),'Missing test')
    terminal=None
    if row['audit']['submitted']:
        require(candidate==row['submission'],'Different final submission')
        terminal=compare(candidate,row['terminal'],'terminal')
        terminal['tested']=terminal['source'] in seen
    return dict(trial=row['trial'],parent=parent,tests=tests,terminal=terminal)


def review():
    scope=read(cohorts.DIR/'scope.json')
    rows=[]
    public=Counter()
    final=Counter()
    repeat=0
    for slot in scope['schedule']:
        row,_=cohorts.extra(slot,scope)
        entry=inspect(slot['parent'],row)
        rows.append(entry)
        public.update(t['reason'] for t in entry['tests'])
        repeat+=sum(t['repeated'] for t in entry['tests'])
        final.update([entry['terminal']['reason'] if entry['terminal'] else 'not_submitted'])
    return dict(schema='stimulus-repair-diagnosis-v1',script=sha(__file__),public=public,
                terminal=final,repeated_files=repeat,rows=rows)


if __name__=='__main__':
    import sys
    data = review()
    if '--write' in sys.argv:
        dump(OUT,data)
    require(read(OUT)==data,'Changed diagnosis')
    print(data['public'],data['terminal'],data['repeated_files'])
