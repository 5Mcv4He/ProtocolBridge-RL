"""Derive repair starts from every failed delivery, without disclosing terminal results."""
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

from research.phase_ii.audit import fingerprint, require
from research.phase_iv.audio_suite import v
from research.phase_iv.delivery import configuration
from research.phase_iv6.coverage import digest,read,freeze
from .calibration import DATA,calibration
from .channels import PATHS,paths
from .path_review import material,observation,challenge

PIN = '89f9f688f9ca83cdab8b08b302a035e1c9e85a9d91ea9b9aba0b16aad404d937'
REVIEW = '41fd44d8585a27345073e6e405eac0cb78d85e1d573c675ed27b4f41ea630b7a'
NOTE = """
Sampling reminder. On the very first sample there has been no rising edge yet.
The result for this sample must already be valid. A value first assigned at
the edge cannot be used as the answer sampled just before that edge.
"""


def parents():
    root = DATA/'calibration'
    rows,_ = calibration(PATHS,1,root,root/'paths-4.jsonl',PIN,set())
    require(digest(DATA/'path-review.jsonl')==REVIEW,'Review changed')
    checks = {r['trial']:r for r in read(DATA/'path-review.jsonl')}
    cases = {p.name:p for p in paths.design.objects()}
    documents = {d['slot']['trial']:d for k in sorted({r['window'] for r in rows})
                 for d in read(root/k/'records.jsonl')}
    for r in rows:
        if r['reward']!=0:
            continue
        t = r['trial']
        p,src = cases[r['task']],documents[t]['submission']
        proof = checks[t]
        require(p.name==proof['task'] and r['source']==proof['source']==fingerprint(src) and
                all(proof[k]['status']=='counterexample' for k in ('terminal','supplement')),
                'Unconfirmed negative')
        yield p,src,t


def confirm(prefix=None):
    for p,src,t in parents():
        grade = paths.Grade(p,prefix)
        require(grade.policy(src) is None,'Unexpected invalid parent')
        rtl = paths.ports.strip_comments(src)
        results = {}
        for role,m in [('public',paths.score.material(p,'public')),('supplement',material(p)),
                       ('terminal',paths.score.material(p,'terminal'))]:
            results[role] = observation(challenge.simulate(prefix,m,rtl))
        require(all(results[k]['status']=='counterexample' for k in ('terminal','supplement')),
                'Unstable negative')
        yield dict(trial=t,task=p.name,source=fingerprint(src),**results)


class RepairBank:
    stem = 'repair'
    engine = paths

    @staticmethod
    def receipts():
        return [*PATHS.receipts(),DATA/'path-review.jsonl',DATA/'calibration/paths-4.jsonl']

    def catalog(self):
        for p,src,t in parents():
            for arm in ('plain','reminder'):
                text = p.spec()+('\nRepair the provided implementation. Preserve all working behavior.\n')
                if arm=='reminder':
                    text += NOTE
                meta = dict(task=p.name,kind=p.family,origin='model_repair',spec=fingerprint(text),
                            initial=fingerprint(src),verifier=v.api.digest(paths.Grade.identity()))
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([PIN,REVIEW]),
                            parent_trial=t,feedback='category',arm=arm,
                            limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                item = dict(file='target.sv',config=configuration(slot,'target.sv'),family=p.family,
                            activity='debug',key=slot['condition'],runtime='direct')
                yield item,slot,SimpleNamespace(c=p,text=text,src=src)

    def bind(self,slot,root,prefix=None):
        for _,s,case in self.catalog():
            if s=={k:w for k,w in slot.items() if k!='trial'}:
                root.mkdir(parents=True,exist_ok=False)
                files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
                files['spec.md'].write_bytes(case.text.encode())
                files['target.sv'].write_bytes(case.src.encode())
                return dict(task_id=s['task'],deliverable='target.sv'),files,paths.Grade(case.c,prefix),paths.Grade.replay
        raise ValueError('Unregistered repair')


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    print(freeze(a.out,confirm(a.prefix)))
