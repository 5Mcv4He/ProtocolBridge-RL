"""Re-grade submitted IV.5 repeat artifacts in fresh directories without API access."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from . import continuation
from .coverage import read, digest, require, freeze


def regrade(history, ledger, folder, prefix):
    prior = [r for r in read(ledger) if r['phase']=='IV.6' and
             r['study_role'] in ('standard','allowance')]
    plan = continuation.plan(list(read(history)),prior)
    for name,cells in plan:
        for (item,s),doc in zip(cells,read(folder/name/'records.jsonl'),strict=True):
            require(doc['slot']==s,'Unexpected task')
            if not doc['audit']['submitted']:
                continue
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                _,_,g,replay = continuation.materialize(item,root/'work',prefix)
                path = root/item['file']
                path.write_bytes(doc['submission'].encode())
                source = digest(path)
                require(source==doc['audit']['source'],'Changed submission')
                z = g.grade(path,root/'terminal','terminal')
                require(z==replay(g,root/'terminal','terminal',source) and digest(path)==source
                        and all(z[k]==doc['audit'][k] for k in ('reward','category')),
                        'Unexplained verdict drift')
                yield dict(trial=s['trial'],config=item['config'],source=source,
                           reward=z['reward'],category=z['category'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for key in ('history','ledger','folder','destination'):
        cli.add_argument(key,type=Path)
    cli.add_argument('--prefix',type=Path)
    a = cli.parse_args()
    print(freeze(a.destination,regrade(a.history,a.ledger,a.folder,a.prefix)))
