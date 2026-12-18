"""Recompute which diagnostic tasks can be built and replay both grading roles."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from task_families.sampled_cell.session import stable
from . import witness as w
from .witness import require, receiver, fingerprint, v


def check(prefix=None, simulate=False):
    rows = (receiver.ROOT/'witness-controls.jsonl').read_text().splitlines()
    plan = [(c,label,text,reward,role) for c in w.catalog()
            for label,text,reward in w.controls(c) for role in ('public','terminal')]
    require(len(rows)==len(plan), 'Incomplete controls')
    with TemporaryDirectory() as tmp:
        f = Path(tmp)/'witness.json'
        for record,(c,label,text,reward,role) in zip(rows,plan):
            row = json.loads(record)
            g = w.Grader(c,prefix)
            require(row.pop('label')==label and row['evaluation_role']==role and
                    row['source_sha256']==fingerprint(text) and row['parent']==fingerprint(c.faulty)
                    and row['task_id']==c.name and row['verifier']==g.source and row['bank']==g.bank
                    and row['verification_complete']==(reward==1) and row['reward']==reward,
                    'Mismatched challenge')
            if reward is None:
                require(row['category']=='invalid_submission' and 'observation' not in row,
                        'Invalid test reached simulator')
            else:
                obs = row['observation']
                require(min(obs['compile_s'],obs['simulation_s'])>0, 'Missing execution')
                if reward:
                    require(obs['status']=='pass' and obs['observations']==len(w.GOALS[c.goal]),
                            'No actual detection')
                else:
                    require(obs['status']=='counterexample' and obs['check']=='polarity' and
                            obs['actual']!=obs['expected'],'Wrong failure reason')
            if simulate:
                f.write_bytes(text.encode())
                require(stable(row)==stable(g.evaluate(f,role)),'Simulation mismatch')
    return len(rows)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    p.add_argument('--simulate',action='store_true')
    opt = p.parse_args()
    print(check(opt.prefix,opt.simulate))
