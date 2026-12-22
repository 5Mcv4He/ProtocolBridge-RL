"""Crossed policy experiment. Compare released interactions with fresh exhaustive scores."""
import json
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze,require,digest
from . import counterfactual as panel,consume,interruptions,research,conflicts as cf
from .conflict_entry import RULES


INDEX = "f6965665c87d6bdfe28fe1787df7904a44088adf8cf676c1c003a6e3a627bf5a"


def selection(folder,reports):
    """Prefer new files, then distinct functions, within replica × policy × binary result."""
    seen,behaviors = set(),set()
    documents = {}
    for ref in consume.authenticated(folder/'conflict-18.jsonl',INDEX):
        path = folder/ref['batch']
        require(digest(path/'seal.json')==ref['seal'],'Changed seal')
        for d in consume.authenticated(path/'records.jsonl',json.loads((path/'seal.json').read_bytes())['evidence']):
            documents[d['slot']['trial']] = d
    tasks = {p.name:p for p in panel.design.cells()}
    for wave in reports:
        for name,p in sorted(tasks.items()):
            for value in (0,1):
                candidates = [r for r in wave['details'] if r['contract']==name and r['reward']==value]
                if not candidates:
                    continue
                r = min(candidates,key=lambda t:(t['source'] in seen,t['behavior'] in behaviors,t['trial']))
                seen.add(r['source'])
                behaviors.add(r['behavior'])
                doc = documents[r['trial']]
                text = doc['submission']
                require(doc['slot']['task']==name and cf.fingerprint(text)==r['source'],'Wrong submission')
                m,rtl,result = cf.compact.prepare(p,text.encode(),'terminal')
                require((result['status']=='pass')==bool(value),'Discrepant sample')
                yield dict(task=name,control=r['trial'],delivery=r['source'],expect=result,
                           length=m[2],source=cf.fingerprint(rtl),bench=cf.fingerprint(m[0]),
                           vectors=cf.fingerprint(m[1])),m,rtl


def measured(folder,index,pin,waves,prefix):
    refs = consume.authenticated(index,pin)
    calls = set()
    receipts = []
    scope = {m['problem']:(p,arm) for p,arm,m in panel.enrollment()}
    by_round = {i:{} for i in range(1,waves+1)}
    for (key,pairs),ref in zip(research.blocks(RULES,waves),refs,strict=True):
        require(ref['batch']==key,'Unexpected block')
        rows,stats = interruptions.verify_batch(folder,ref,pairs,calls)
        receipts.append(stats)
        seq = int(key.split('-')[1][5:])
        for (item,slot),row,doc in zip(pairs,rows,panel.read(folder/key/'records.jsonl'),strict=True):
            pid = item['key']
            p,arm = scope[pid]
            require(pid not in by_round[seq] and p.name==slot['task'] and arm==slot['origin'] and
                    doc['initial']=={'target.sv':p.source(arm),'spec.md':p.spec()} and
                    doc['model']=='deepseek-flash' and not doc['exact_weights'],'Unmatched input')
            seen = {t['action'].get('file') for t in doc['trace'] if t['executed'] and
                    t['observation_delivered'] and t['action']['tool']=='read' and
                    t['observation'].get('content')==doc['initial'].get(t['action'].get('file'))}
            by_round[seq][pid] = (row,doc.get('submission'),seen)
    require(len(calls)==sum(r['requests'] for r in receipts),'Missing response')
    for seq,items in by_round.items():
        result = panel.summarize([dict(problem=k,answer=v[1]) for k,v in items.items()],prefix)
        for detail in result['details']:
            r,_,seen = items[detail['problem']]
            require(r['reward']==detail['reward'] and r['source']==detail['source'],'Rescore disagreement')
            detail.update(trial=r['trial'],read_spec='spec.md' in seen,read_initial='target.sv' in seen,
                          requests=r['requests'],tokens=r['tokens'],tested=bool(r['tests']),
                          submitted=r['submitted'],repair=r['repair'])
        def counts(items):
            return dict(records=len(items),success=sum(t['reward']==1 for t in items),
                        null=sum(t['reward'] is None for t in items),
                        repair=sum(t['repair'] for t in items),
                        read_spec=sum(t['read_spec'] for t in items),
                        read_initial=sum(t['read_initial'] for t in items),
                        tokens=sum(t['tokens'] for t in items),requests=sum(t['requests'] for t in items))
        by_arm = {a:counts([t for t in result['details'] if t['arm']==a]) for a in panel.design.ARMS}
        matched = [r for r in result['pairs'] if r['kind']=='same_start']
        totals = Counter((r['left'],r['both']) for r in matched)
        require(len(matched)==16 and all(totals[k,True]+totals[k,False]==4 for k in panel.SHARED),
                'Missing contrast')
        yield dict(result,replicate=seq,manifest=pin,by_arm=by_arm,overall=counts(result['details']),
                   paired={k:totals[k,True] for k in panel.SHARED})


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--sha256',required=True)
    cli.add_argument('--waves',type=int,choices=(1,2,3),required=True)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    reports = list(measured(args.index.parent,args.index,args.sha256,args.waves,args.prefix))
    for report in reports:
        print(report['overall'],report['paired'])
    print(freeze(args.out,reports))
