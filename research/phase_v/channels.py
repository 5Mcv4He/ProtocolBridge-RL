"""Source-bound synchronous design and scoreboard tasks."""
from argparse import ArgumentParser
from dataclasses import asdict, dataclass
from pathlib import Path
import json

from research.phase_ii.audit import fingerprint, require
from research.phase_iv.audio_suite import v
from research.phase_iv.delivery import configuration
from . import paths


@dataclass(frozen=True)
class Bank:
    engine: object
    stem: str
    opened: str
    industrial: str

    def receipts(self):
        folder = Path(__file__).resolve().parents[2]/'experiments'/'phase-v'
        return [folder/f'{self.stem}-{key}.jsonl' for key in ('open','vcs')]

    def audit(self, prefix=None, replay=False):
        a,b = self.receipts()
        require((v.sha(a),v.sha(b))==(self.opened,self.industrial),'Unqualified bank')
        self.engine.audit(a,b,prefix,replay)

    def catalog(self):
        self.audit()
        grade = self.engine.Grade
        verifier = v.api.digest(grade.identity())
        for p in self.engine.design.objects():
            for k in self.engine.design.STARTS:
                spec,start = p.spec(),p.source(k)
                meta = dict(task=p.name,kind=p.family,origin=k,spec=fingerprint(spec),
                            initial=fingerprint(start),verifier=verifier)
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([self.opened,self.industrial]),
                            feedback='category',arm=k,limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                activity = ('scoreboard' if p.observer else
                            {'design':'implementation','scaffold':'completion'}.get(k,'debug'))
                item = dict(file='target.sv',config=configuration(slot,'target.sv'),
                            family=p.family,activity=activity,key=slot['condition'],runtime='direct')
                yield item,slot,p

    def bind(self,slot,root,prefix=None):
        approved = self.catalog()
        for _,s,p in approved:
            if s=={k:z for k,z in slot.items() if k!='trial'}:
                grade = self.engine.Grade(p,prefix)
                require(v.api.digest(grade.files)==s['verifier'],'Verifier changed')
                root.mkdir(parents=True,exist_ok=False)
                files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
                for file,key,text in [('spec.md','spec',p.spec()),('target.sv','initial',p.source(s['origin']))]:
                    require(fingerprint(text)==s[key],'Task changed')
                    files[file].write_bytes(text.encode())
                return dict(task_id=p.name,deliverable='target.sv'),files,grade,type(grade).replay
        raise ValueError('Unapproved condition')


PATHS = Bank(paths,'paths','dec108c8da8926e16e2c5e03cec2a09db45237bc030c9d7e234853a0c2d969ef','8741aab704f1752978524a99024d7d02ef6a2db73bab76a151f9ab3861785191')


def main(bank):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['list','start','evaluate','controls'])
    parser.add_argument('--task')
    parser.add_argument('--origin')
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--src',type=Path)
    args = parser.parse_args()
    if args.action=='controls':
        bank.audit(args.prefix,True)
        print('Verified both control panels and reran the open simulations')
        return
    matches = [(i,s,p) for i,s,p in bank.catalog() if args.task in (p.name,None)
               and args.origin in (s['origin'],None)]
    if args.action=='list':
        for i,s,p in matches:
            print(json.dumps(dict(i,slot=s),sort_keys=True))
        return
    if len(matches)!=1:
        parser.error('Choose a single task and origin')
    i,s,p = matches[0]
    if args.action=='start' and args.out:
        bank.bind(s,args.out,args.prefix)
    elif args.action=='evaluate' and args.src:
        print(json.dumps(bank.engine.Grade(p,args.prefix).evaluate(args.src,'terminal'),sort_keys=True))
    else:
        parser.error('Supply --out for start or --src for evaluate')


if __name__=='__main__':
    main(PATHS)
