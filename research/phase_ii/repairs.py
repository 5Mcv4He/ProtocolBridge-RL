"""Derive byte-exact debugging starts. Never copy grading inputs into the workspace."""
import argparse
from pathlib import Path
import json

from research.cross_model_v1.transport import digest
from .report import STUDY, load, ck, require
from .review import ROOT
from .audit import fingerprint

NOTE = ('\n\n## Delivery\nRepair the supplied implementation. The initial file can contain '
        'multiple defects. Keep the required interface and satisfy the entire specification. '
        'Submit the complete corrected file.\n')


def parent(row):
    require(row['reviewed'] and not row['review_condition'] and row['reward']==0 and
            row['submitted'] and row['file'].endswith('.sv'), 'Not an eligible negative')
    data = ck.read(STUDY/'training'/(row['trial']+'.json'))
    require(fingerprint(data['submission'])==row['source'] and
            fingerprint(data['initial']['spec.md'])==row['spec'], 'Different repair parent')
    return {'spec.md':data['initial']['spec.md']+NOTE, row['file']:data['submission']}


def derive(row, records, jobs):
    files=parent(row)
    matches=[x for x in records if x['case']==row['trial'] and x['task']==row['task'] and
             x['source']==row['source'] and x['status']=='counterexample' and x['tool']=='vcs']
    require(len(matches)==1, 'No independent industrial counterexample')
    witness=matches[0]
    good, = [x for x in records if x['case']=='reference' and x['task']==row['task']
             and x['tool']=='icarus' and x['status']=='pass']
    by_key={(j['control'],j['role']):j for j in jobs}
    require(len(by_key)==len(jobs)==4,'Expected four distinct fresh controls')
    for label,src,reward in [('reference',good['source'],1),('start',row['source'],0)]:
        for role in ['public','terminal']:
            j=by_key[label,role]
            require(j['source']==src and j['task']==row['task'] and j['reward']==reward
                    and j['category'] in (('pass',) if reward else
                     ('transaction_functional_error','transition_mismatch','protocol_timing_error',
                      'transaction_mismatch')) and j['seconds']>0,
                    'Unbound or non-functional control')
    require(len({j['receipt'] for j in jobs})==4,'Duplicate control')
    identity=dict(method='witness-repair-v1',parent=row['condition'],task=row['task'],
                  spec=fingerprint(files['spec.md']),initial=row['source'],file=row['file'],
                  gate=row['gate'],original_spec=row['spec'],verifier=row['verifier'])
    return dict(**identity,condition=digest(identity),trial=row['trial'],family=row['family'],
                keep_together=row['keep_together'],controls=jobs,first_observation=witness['check'],
                witness=digest(witness))


def materialize(row, item, folder):
    require(item['trial']==row['trial'] and item['task']==row['task'],'Wrong task')
    files=parent(row)
    require(item['initial']==fingerprint(files[row['file']]) and
            item['spec']==fingerprint(files['spec.md']), 'Wrong repair material')
    folder.mkdir(exist_ok=False,parents=True)
    for file,src in files.items():
        (folder/file).write_bytes(src.encode())
    return {file:folder/file for file in files}


def inventory():
    rows,_=load()
    by_trial={r['trial']:r for r in rows}
    with (ROOT/'challenges.jsonl').open() as f:
        evidence=list(map(json.loads,f))
    require(ck.sha(ROOT/'repairs.json')=='ccbf9fbb2a744374afe2f320a92eb495417ce2c67e88de85284799f54627a5fe',
            'Changed grade receipts')
    cases=ck.read(ROOT/'repairs.json')
    require(len(cases)==len({c['condition'] for c in cases}), 'Duplicate condition')
    for item in cases:
        row=by_trial[item['trial']]
        require(derive(row,evidence,item['controls'])==item,'Repair receipt changed')
        yield row,item


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path,help='New directory for public workspaces only')
    args=p.parse_args()
    tasks=list(inventory())
    if args.export:
        args.export.mkdir(exist_ok=False)
    for row,item in tasks:
        if args.export:
            materialize(row,item,args.export/item['condition'])
        print(item['condition'],row['task'],row['file'])


if __name__=='__main__':
    main()
