"""Re-grade all recorded recovery submissions and replay reset interruption checks."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,read,require
from . import cancellation as sim,consume,snapshots,revision,workbench


def replay(root,prefix):
    scope = snapshots.CLOSED
    pending = set(snapshots.backfill()['trials'])
    records = {r['trial']:r for r in consume.rows(root,scope.current,phase='V',component='recovery')}
    bank = workbench.BANKS['recovery']
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/'target.sv'
        for ref in consume.authenticated(scope.development.parent/'recovery-16.jsonl',
                                         list(read(scope.development))[-1]['sha256']):
            folder = scope.development.parent/ref['batch']
            payload = (folder/'seal.json').read_bytes()
            require(sim.fingerprint(payload.decode())==ref['seal'],'Changed seal')
            seal = json.loads(payload)
            for doc in consume.authenticated(folder/'records.jsonl',seal['evidence']):
                slot = doc['slot']
                trial = slot['trial']
                r = records.pop(trial)
                if not r['submitted']:
                    require('submission' not in doc and r['reward'] is None,'Missing file')
                    continue
                src.write_bytes(doc['submission'].encode())
                require(digest(src)==r['source'],'Wrong file')
                _,_,case = bank.cases[r['config']]
                _,_,grade,_ = bank.bind(slot,Path(tmp)/trial,prefix)
                original = grade.evaluate(src,'terminal')
                require(original['reward']==r['reward'] and original['category']==r['category'],
                        'Original outcome mismatch')
                held = grade.evaluate(src,'heldout')
                current = revision.apply(r,src,dict(original,source=r['source']),prefix)
                require(current['reward']==r['current_reward'],'Unexpected revised verdict')
                reset = None
                if original['category'] in ('pass','transition_mismatch'):
                    m = sim.schedules(case.bank,case.c)
                    reset = sim.run(case.bank,case.c,m,doc['submission'],prefix)
                yield dict(trial=trial,source=r['source'],arm=r['arm'],new=trial in pending,
                           reward=r['current_reward'],category=r['current_category'],
                           held=held['reward'],interruption=reset)
    require(not records,'Unmatched recovery trial')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,list(replay(args.root,args.prefix))))
