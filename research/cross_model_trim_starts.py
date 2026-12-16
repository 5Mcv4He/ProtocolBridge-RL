"""Derive deletion-only starts from real overlength submissions, never held-out scores."""
from hashlib import sha256
from pathlib import Path
import argparse
import json

from research.cross_model_trim_paths import PROOF, qualify, ex
from research.cross_model_checkpoint import HOME, dump, read, sha
from research.cross_model_v1 import campaign as c
from research.cross_model_v1.transport import require
from research.trajectory_uses import load_training
from scripts.exchange_reduction_v1 import deletion_only

TRIALS=Path('experiments/activity-v4')
PATHS=PROOF.with_name('trim-paths.json')


def material(trial,folder=None):
    paths=read(PATHS)
    require(paths['proof']==sha(PROOF) and paths['industrial']==sha(ex.REPORT),'Different trim proof')
    link=paths['results'][trial]
    name=link['task']
    row=read(PROOF)['groups'][name][link['arm']]
    old=c.lines(HOME/'registry/history.jsonl')[row['line']-1]
    require(trial==row['trial']==old['episode'].split(':')[-1] and old['task']==name and
            row['reward']==old['reward']==0 and row['terminal']['reason']=='length'
            and link['submitted']['can_delete_to_minimum'],'Unqualified overlength start')
    path=TRIALS/trial.split('-')[1].upper()/'exchange'/trial
    record,=load_training(path/'manifest.json',old['manifest'])
    final=record['final_submission']
    proposal=path/final['file']
    spec=Path('tasks')/name/'spec.md'
    original=spec.parent/'workspace/tests.json'
    require(record['episode_id']==old['episode'] and record['task_id']==name
            and record['outcome']['reward']==0 and sha(spec)==old['spec']
            and sha(original)==old['initial'] and sha(proposal)==final['sha256']==row['terminal']['source'],
            'Changed training file')
    capture,wins,classes=qualify(name)
    seq=read(proposal)
    require(deletion_only(capture,seq) and len(seq)>row['limit'],'Invalid seed')
    outcomes={}
    for mask,sub in ex.subsequences(seq):
        options={classes[k] for k,v in ex.subsequences(capture) if v==sub}
        require(len(options)==1,'No unique pin prediction')
        outcomes[mask]=options.pop()
    stats=ex.summarize(seq,[int(v==row['required']) for v in outcomes.values()])
    require(stats['minimum']==row['limit'] and min(k.bit_count() for k in wins)==row['limit'],
            'Narrowing has changed the minimum')
    preserve=read(original)==seq
    targets={k for k,n in outcomes.items() if n==row['required'] and k.bit_count()==row['limit']}
    collisions=[k for k,n in outcomes.items() if n<row['required'] and k.bit_count()==row['limit']]
    distinct=len({json.dumps(s) for k,s in ex.subsequences(seq) if k in targets})
    condition=dict(task_id='continue_'+trial.replace('-','_'),deliverable='tests.json',public_tests=4)
    if folder is not None:
        require(not preserve,'Do not reissue the original task')
        folder.mkdir(parents=True,exist_ok=False)
        for p in (spec,proposal):
            (folder/('spec.md' if p==spec else 'tests.json')).write_bytes(p.read_bytes())
    return dict(trial=trial,origin=old['episode'],base=name,condition=condition,spec=sha(spec),
                prior=sha(original),initial=sha(proposal),length=len(seq),minimum=row['limit'],
                unique_minima=distinct,equal_length_negatives=len(collisions),legal_deletions=len(outcomes),
                signature_counts_sha256=sha256(bytes(outcomes.values())).hexdigest(),
                identity='unchanged_rows' if preserve else 'restricted_candidate',
                industrial_admission=False,model_starts=0)


def inventory():
    paths=read(PATHS)
    results={}
    for trial,details in paths['results'].items():
        if details['submitted'].get('invalid'):
            results[trial]=dict(identity='invalid_seed')
        else:
            results[trial]=material(trial)
    return dict(schema='failed-trim-conditions-v1',source=sha(Path(__file__)),proof=sha(PATHS),
                results=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--material',nargs=2,metavar=('TRIAL','NEW_DIR'))
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    f=PROOF.with_name('trim-starts.json')
    data=inventory()
    if args.write:
        dump(f,data)
    require(read(f)==data,'Different candidate inventory')
    if args.material:
        k,d=args.material
        require(material(k,Path(d))==data['results'][k],'Unexpected candidate')
    for k,row in data['results'].items():
        print(k,*[row.get(a) for a in ('identity','length','minimum','unique_minima','equal_length_negatives')])
