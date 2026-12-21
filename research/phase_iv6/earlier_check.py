"""Reconcile engineering conditions without merging service dates or historical rewards."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import baseline, earlier, stability
from .coverage import ROOT, digest, freeze, read, require

FRAME = '836d8dbfd37ce3905e2993b0c89055337215c3c258383ff0cfbb7bec4f1b0984'


def records(root, index, pin, seen, partial=False):
    require(digest(root/'plan.jsonl')==FRAME and digest(index)==pin,'Changed III enrollment')
    cells = list(read(root/'plan.jsonl'))
    batches = list(earlier.schedule(cells))
    refs = list(read(index))
    require(len(refs)==len(batches) or (partial and 0<len(refs)<len(batches)), 'Incomplete receipt set')
    for (key,group),entry in zip(batches,refs):
        require(key==entry['batch'],'Changed III order')
        rows,_ = baseline.verify_batch(root,entry,earlier.cells(group),seen)
        for (item,s),row,doc in zip(group,rows,read(root/key/'records.jsonl'),strict=True):
            require(row['reviewed'] and not row['public_gap'] and
                    (('executor' in s)==('meter' in doc)), 'Review missing evidence')
            yield key,item,row,doc


def append(records_before, old, seen, root, pin):
    standard = []
    for pair in records_before:
        if pair[0]['study_role']=='standard':
            standard.append(pair[0])
        yield pair
    require(list(earlier.frame(list(old.values()),standard))==list(read(root/'plan.jsonl')),
            'Drift in original III denominator')
    for key,item,r,doc in records(root,root/'index.jsonl',pin,seen):
        parent = old[item['parent']]
        require(parent['config']==r['config'] and earlier.signature(r)==item['signature'],
                'Different feedback or starting condition')
        names = ('role','capability','domain','complexity','base','engineering_object')
        usage = [r['disposition']]+(['retested_repair'] if r['repair'] else [])
        row = dict(r,phase='IV.6',cohort=key,status='followup',arm=doc['slot']['arm'],
                   study_role='early_calibration',reference_trial=parent['trial'],usage=usage,
                   previous_track=item['profile'],exclude=[],**{k:parent[k] for k in names})
        link = dict(task=r['task'],keep_together=parent['inherited'],file=r['file'])
        full = dict(row,trace=doc['trace'],submission=doc.get('submission'))
        yield row,(link,full,'followup',doc['initial'],{parent['trial']})


def compare(rows,frame):
    """Only one count per launch. Never borrow pilot successes as extra repetitions."""
    index = {r['trial']:r for r in rows}
    require(len(rows)==len(index),'Repeated launch')
    extras = defaultdict(list)
    for r in rows:
        if r.get('study_role')=='early_calibration':
            extras[earlier.signature(r)].append(r)
    for item in frame:
        key = item['signature']
        prev = [index[t] for t in item['earlier_trials']]
        new = extras.pop(key,[])
        require(len(new)==item['needed'] and all(r['reviewed'] and earlier.signature(r)==key
                for r in prev+new), 'Unreviewed or unmatched III repeat')
        count = Counter(r['reward'] for r in prev+new)
        yield dict(item,starts=len(prev+new),added=len(new),trials=sorted(x['trial'] for x in new),
                   binary=count[0]+count[1],null=count[None],success=count[1],
                   mixed=bool(count[0] and count[1]),
                   assignment_guard=item['file'] in earlier.assignment_guard.NAMES)
    require(not extras,'Unscheduled III trial')


def regrade(item,r,doc,prefix):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _,_,g,replay = earlier.bind(item,root/'task',prefix)
        src = root/r['file']
        src.write_bytes(doc['submission'].encode())
        require(digest(src)==r['source'],'Submission digest changed')
        z = g.grade(src,root/'score','terminal')
        require(z==replay(g,root/'score','terminal',r['source']) and digest(src)==r['source']
                and all(z[k]==r[k] for k in ('category','reward')), 'Terminal mismatch')
        return dict(trial=r['trial'],source=r['source'],reward=r['reward'],category=r['category'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('index',type=Path)
    cli.add_argument('pin')
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--partial',action='store_true')
    args = cli.parse_args()
    samples = []
    def checks():
        for _,item,r,d in records(args.folder,args.index,args.pin,set(),args.partial):
            samples.append(r)
            if r['submitted']:
                yield regrade(item,r,d,args.prefix)
    print(freeze(args.out,checks()))
    print(stability.rates(samples))
