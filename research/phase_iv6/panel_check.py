"""Replay historic submissions and independent controls outside the solver workspace."""
from collections import defaultdict
from hashlib import sha256
from tempfile import TemporaryDirectory
from pathlib import Path
import json

from research.phase_iv5 import consumer
from . import panel
from .coverage import ROOT, read, require, digest


def controls(items,history,study,released):
    require(digest(history)==json.loads((ROOT/'intake.json').read_text())['history'],'Wrong history')
    demand = defaultdict(list)
    for r in read(history):
        if (r.get('source') and r.get('reviewed') and r.get('submitted') and
                r['status'] in ('open-study','current','followup') and r.get('study_role')!='reserved'):
            demand[r['spec'],r['verifier']].append(r)

    def sources():
        from research.phase_iv5.inventory import extension
        for pack in (study,released):
            for rec in read(pack/'study.jsonl'):
                yield rec['record']
        for _,d in extension(released):
            yield d
        for track in ('controller','patterns','timing','matched-r1','prior','repeat','progress'):
            yield from read(consumer.ROOT/(track+'.jsonl'))

    wanted = {r['trial']:r for x in items for r in demand[x['slot']['spec'],x['slot']['verifier']]}
    text = {}
    for doc in sources():
        k = doc['slot']['trial']
        if k in wanted:
            require(sha256(doc['submission'].encode()).hexdigest()==wanted[k]['source'],
                    'Changed historic delivery')
            text[k] = doc['submission']
    for item in items:
        s = item['slot']
        inputs = demand[s['spec'],s['verifier']]
        for target in (1,0):
            possible = [x for x in inputs if x['trial'] in text and x['reward']==target and
                        x['category']!='compile_error' and (not target or (x.get('candidate') and not x.get('exclude')))]
            if possible:
                r = min(possible,key=lambda x:(x['config']!=item['config'],x['trial']))
                yield item,target,r['trial'],text[r['trial']]
                continue
            if target==0:
                if item['profile']=='patterns' and s['origin']=='detect':
                    # A legal lane-zero write with no wait or address movement.
                    yield item,0,'engineer','[[1,1,0,0]]'
                continue
            if item['profile']=='pixel-revised':
                from research.phase_iv import boundary
                src = boundary.inventory()[s['task']].program('parallel')
            elif item['profile']=='page-revised':
                from research.phase_iv import page_revision
                src = page_revision.path.a.inventory()[s['task']].program('parallel')
            elif item['profile']=='timing':
                from task_families.io_envelope import design
                src = next(p for p in design.targets() if p.name==s['task']).start('reverse')
            else:
                raise ValueError('No positive control for '+item['key'])
            yield item,target,'engineer',src


def check(items,history,study,released,prefix):
    for item in items:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _,files,_,_ = panel.bind(item,root/'work',prefix)
            r = panel.evaluate(item,files[item['file']],root/'test',prefix)
            require(r['reward']!=1 and r['category'] in
                    ('transition_mismatch','insufficient_detection','invalid_submission'),'Unexpected starter')
            yield dict(r,case='start')
    for item,target,origin,src in controls(items,history,study,released):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root/item['file']
            f.write_bytes(src.encode())
            result = panel.evaluate(item,f,root/'test',prefix)
            require(result['reward']==target,'Unexpected regrade for '+item['key']+' '+origin)
            yield dict(result,case=origin)


PIN = 'a244076b729800f6a7284f5af9504abec8cfa13fbb5f154d5ad6a8be17d9c7d9'


def validate(items):
    path = ROOT/'standard-controls.jsonl'
    require(digest(path)==PIN,'Changed qualification result')
    groups = defaultdict(list)
    for r in read(path):
        groups[r['key']].append(r)
    for x in items:
        group = groups.pop(x['key'])
        initial, = [r for r in group if r['case']=='start']
        require(initial['source']==x['slot']['initial'] and initial['reward']!=1
                and {0,1}<={r['reward'] for r in group}
                and all(r['category']!='compile_error' for r in group),'Counterexample or control missing')
    require(not groups,'Extra evidence')
    return True


def main():
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    for f in ('history','study','released'):
        cli.add_argument(f,type=Path)
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    items = panel.roster()
    validate(items)
    expect = list(read(ROOT/'standard-controls.jsonl'))
    seen = list(check(items,args.history,args.study,args.released,args.prefix))
    require(expect==seen,'Rechecked results differ')
    print(json.dumps(dict(tasks=len(items),checks=len(seen))))


if __name__=='__main__':
    main()
