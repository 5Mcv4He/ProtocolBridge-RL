"""Challenge copied batch receipts without changing archives or rerunning EDA.

Unchanged evidence is read through links to its original location so that
source-bound absolute identities retain their meaning. Only newly copied
summary/receipt files are mutated. This tests audit rejection, not signatures
or adversarial access control over the trusted evidence store.
"""
import argparse
import copy
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from environment import material_batch_banked_v1 as m


def challenge(planfile,runs):
    planfile,runs=Path(planfile).resolve(),Path(runs).resolve()
    rows=[]
    with patch.object(m.old.Transport,'remote',side_effect=AssertionError('Offline challenge attempted a remote call')):
        baseline=m.audit(planfile,runs)
        with tempfile.TemporaryDirectory() as temp:
            resumed=Path(temp)
            for p in runs.glob('group-*'):
                (resumed/p.name).symlink_to(p.resolve(),target_is_directory=True)
            with patch.object(m.bank_job,'launch',side_effect=AssertionError('Completed group relaunched')), \
                 patch.object(m.bank_job,'recover',side_effect=AssertionError('Completed group recollected')), \
                 patch.object(m.old,'run',side_effect=AssertionError('Completed AHB group rerun')):
                replay=m.run(planfile,resumed)
            if replay!=m.read(runs/'result.json') or m.audit(planfile,resumed)!=baseline:
                raise ValueError('Completed-batch resume differs')
        for name in ('incomplete_summary','wrong_total','changed_group_cost','changed_member_identity','changed_membership'):
            with tempfile.TemporaryDirectory() as temp:
                d=Path(temp)
                (d/'plan.json').write_bytes((runs/'plan.json').read_bytes())
                summary=copy.deepcopy(m.read(runs/'result.json'))
                first=summary['groups'][0]['group_index']
                for original in sorted(runs.glob('group-*')):
                    if original.name=='group-%02d'%first:
                        target=d/original.name;target.mkdir()
                        for p in original.iterdir():
                            if p.name!='receipt.json':(target/p.name).symlink_to(p.resolve(),target_is_directory=p.is_dir())
                        (target/'receipt.json').write_bytes((original/'receipt.json').read_bytes())
                    else:(d/original.name).symlink_to(original.resolve(),target_is_directory=True)
                receipt=d/('group-%02d'%first)/'receipt.json';value=m.read(receipt)
                if name=='incomplete_summary':summary['complete']=False
                elif name=='wrong_total':summary['admitted']=0
                elif name=='changed_group_cost':value['cost']['compile_count']+=1
                elif name=='changed_member_identity':value['admissions'][0]['sha256']='0'*64
                elif name=='changed_membership':value['indices']=[]
                m.save(receipt,value);m.save(d/'result.json',summary)
                try:m.audit(planfile,d)
                except ValueError:rows.append(dict(challenge=name,rejected=True))
                else:raise ValueError('Altered evidence was accepted: '+name)
        if m.audit(planfile,runs)!=baseline:raise ValueError('Original evidence changed during challenge')
    return dict(schema='banked-batch-record-challenges-v1',plan_sha256=m.sha(planfile),
        result_sha256=m.sha(runs/'result.json'),auditor_sha256=m.sha(m.__file__),
        challenger_sha256=m.sha(__file__),baseline_admitted=baseline['admitted'],
        completed_resume_without_execution=True,
        actual_record_challenges=rows,remote_calls=0,eda_calls=0,model_calls=0)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('planfile','runs','out'):p.add_argument(n)
    a=p.parse_args()
    if Path(a.out).exists():raise ValueError('Preserve previous challenge evidence')
    result=challenge(a.planfile,a.runs)
    with Path(a.out).open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))
