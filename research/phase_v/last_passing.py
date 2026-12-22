"""Regrade the last visibly passing revision only where it differs from delivery."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iv6.coverage import require,freeze,digest
from . import public_selection as policy


def decisions():
    seen = set()
    for kind in ('calibration','development'):
        for path in sorted((policy.release.DATA/kind).glob('*/records.jsonl')):
            if path.parent.name.split('-')[0] not in policy.catalog.CLOCKED:
                continue
            require(digest(path)==policy.v.read(path.parent/'seal.json')['evidence'],'Transcript drift')
            for d in policy.consume.read(path):
                t = d['slot']['trial']
                if t.split('-')[-2]=='round4':
                    continue
                require(t not in seen,'Repeated session')
                seen.add(t)
                text = d['initial']['target.sv']
                saved = None
                for step in d['trace']:
                    if not step['executed']:
                        continue
                    action = step['action']
                    if action['tool']=='edit':
                        text = action['content']
                    if action['tool']=='test' and step['observation_delivered']:
                        obs = step['observation']
                        require(obs['source_sha256']==policy.fingerprint(text),'Stale feedback')
                        if obs['status']=='PASS':
                            saved = step['action_index'],text
                end = d.get('submission')
                require(end is None or text==end,'Delivery not current')
                state = ('no_pass' if saved is None else 'unsubmitted' if end is None else
                         'same' if end==saved[1] else 'changed')
                yield d['slot'],state,saved,end
    require(len(seen)==1860,'Incomplete archive')


def run(prefix):
    bank = policy.clocked_entry.qualified()
    by_name = {params[-1][2].name:(slot,params[-1][2]) for item,slot,params in bank.catalog()}
    counts = Counter()
    for original,state,saved,end in decisions():
        counts[state] += 1
        if state in ('same','no_pass'):
            continue
        slot,p = by_name[original['task']]
        require(original['spec']==policy.fingerprint(p.spec()),'Unmatched contract')
        with TemporaryDirectory() as tmp:
            _,files,grade,_ = bank.bind(slot,Path(tmp)/'task',prefix)
            src = files['target.sv']
            def check(code):
                if code is None:
                    return None
                src.write_bytes(code.encode())
                result = grade.evaluate(src,'terminal')
                return dict(source=digest(src),reward=result['reward'],category=result['category'],
                            checks=result['review']['checks'])
            src.write_bytes(saved[1].encode())
            require(grade.evaluate(src,'public')['reward']==1,'Public success not reproducible')
            yield dict(trial=original['trial'],task=p.name,state=state,verifier=slot['verifier'],
                       action=saved[0],prior=check(saved[1]),final=check(end))
    require(counts==dict(no_pass=982,same=864,changed=11,unsubmitted=3),'Changed population')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    rows = list(run(args.prefix))
    print(Counter((r['prior']['reward'],r['final'] and r['final']['reward']) for r in rows))
    print(freeze(args.out,rows))
