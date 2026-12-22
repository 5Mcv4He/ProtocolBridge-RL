"""Materialize both sides of the clocked contrast under one receipt protocol."""
from dataclasses import asdict
from functools import cached_property
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import maintenance as prev,research
from .maintenance import DATA,configuration,consume,digest,require,rp,sem,v

CHECKS = '778828b43b1007f2ff1af94d12633c10b14476ef203fdb47c49f16a0ddd29188'


class Grade(prev.Grade):
    @staticmethod
    def identity():
        files = prev.Grade.identity()
        for engine in {bank.engine for bank,_,_ in rp.pairs()}:
            files.update(engine.Grade.identity())
        for mod in (sys.modules[__name__],prev,research):
            path = Path(mod.__file__).resolve()
            files[str(path.relative_to(DATA.parents[2]))] = digest(path)
        return files


class Clocked(prev.Bank):
    engine = sys.modules[__name__]

    def __init__(self,pilot=False):
        self.stem = 'bridgepair' if pilot else 'clockpairs'

    @staticmethod
    def receipts():
        return [DATA/'rule-pairs.jsonl',DATA/'rule-checks.jsonl']

    @cached_property
    def cases(self):
        manifest,checks = self.receipts()
        rows = list(consume.authenticated(manifest,rp.PIN))
        records = list(consume.authenticated(checks,CHECKS))
        parents = {x['parent'] for x in rows if x['parent']}
        texts = {}
        for bank in sorted({t.split('-')[0] for t in parents}):
            for path in sorted((DATA.parent/'development').glob(bank+'-round*/records.jsonl')):
                for doc in consume.read(path):
                    t = doc['slot']['trial']
                    if t in parents:
                        require(t not in texts and doc['audit']['reward']==0 and
                                rp.fingerprint(doc['submission'])==doc['audit']['source'],'Invalid parent')
                        texts[t] = (doc['slot']['task'],doc['submission'])
        require(texts.keys()==parents,'Missing draft')
        verifier = v.api.digest(Grade.identity())
        cases = {}
        for row,(bank,p,q) in zip(rows,rp.pairs(),strict=True):
            require([p.name,q.name]==row['tasks'] and bank.stem==row['bank'],'Task drift')
            if self.stem=='bridgepair' and (p.family!='finite_ahb_apb_v1' or p.observer):
                continue
            if row['parent']:
                name,start = texts[row['parent']]
                require(name==row['origin'],'Unmatched parent')
            else:
                start = p.source('compound')
            require(rp.fingerprint(start)==row['initial'],'Changed draft')
            for i,d in enumerate((p,q)):
                spec = rp.prompt(d)
                pin = row['specs'][i]
                problem = row['problems'][i]
                require(rp.fingerprint(spec)==pin and sem.key(bank.engine.Grade(d).files)==row['verifier']
                        and problem==sem.key('paired-clock-v1',pin,row['initial']),'Changed question')
                controls = [r for r in records if r['problem']==problem]
                require(len(controls)==5 and sum(r['reward'] for r in controls)==2 and
                        any(r['source']==row['initial'] and r['reward']==0 for r in controls),'Control drift')
                meta = dict(task='clock_'+d.name,kind=d.family,origin='shared_error',spec=pin,
                            initial=row['initial'],verifier=verifier)
                slot = dict(meta,condition=v.api.digest(meta),bank=v.api.digest([rp.PIN,CHECKS]),
                            parent_trial=row['parent'],feedback='category',arm='shared',
                            limits=asdict(v.Limits(3,False,actions=16,requests=16)))
                config = configuration(slot,'target.sv')
                item = dict(file='target.sv',config=config,family=d.family,
                            activity='scoreboard_repair' if d.observer else 'rtl_repair',
                            key=problem,runtime='direct')
                cases[config] = item,slot,(dict(problem=problem),spec,start,(row,bank,d,p,q))
        require(len(cases)==(2 if self.stem=='bridgepair' else 124),'Missing conditions')
        return cases

    def bind(self,slot,root,prefix=None):
        _,s,(info,spec,start,params) = self.cases[configuration(slot,'target.sv')]
        require(s=={k:z for k,z in slot.items() if k!='trial'},'Unexpected condition')
        grade = Grade(info,params,prefix)
        require(v.api.digest(grade.files)==s['verifier'],'Changed gate')
        root.mkdir(parents=True)
        files = {'spec.md':root/'spec.md','target.sv':root/'target.sv'}
        for name,text,key in [('spec.md',spec,'spec'),('target.sv',start,'initial')]:
            files[name].write_bytes(text.encode())
            require(digest(files[name])==s[key],'Changed workspace')
        return dict(task_id=s['task'],deliverable='target.sv'),files,grade,type(grade).replay

    def controls(self,prefix):
        for item,s,(info,spec,start,(row,bank,d,p,q)) in self.catalog():
            with TemporaryDirectory() as tmp:
                work = Path(tmp)
                _,files,grade,replay = self.bind(s,work/'ticket',prefix)
                path = files['target.sv']
                other = q if d==p else p
                a,b = bank.engine.design.LEGAL
                for label,text,expected in [('draft',start,0),('own',d.source(a),1),('alternate',d.source(b),1),
                                            ('opposite',other.source(a),0)]:
                    path.write_bytes(text.encode())
                    r = grade.grade(path,work/label,'terminal')
                    require(r['reward']==expected and r['review']['problem']==item['key'],'Control mismatch')
                    yield dict(problem=item['key'],config=item['config'],label=label,source=digest(path),
                               reward=r['reward'],checks=r['review']['checks'])


CASES = Clocked()
BRIDGE = Clocked(True)


if __name__=='__main__':
    from argparse import ArgumentParser
    from research.phase_iv6.coverage import freeze
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',required=True,type=Path)
    args = parser.parse_args()
    print(freeze(args.out,list(CASES.controls(args.prefix))))
