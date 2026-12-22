"""Prospective overlay for shared-draft sessions. Preserve every prior question and trial."""
from argparse import ArgumentParser
from functools import cached_property
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,require
from . import boundary_release as review,clocked_bank as old,pin_report


class Grade(old.Grade):
    @staticmethod
    def identity():
        files = old.Grade.identity()
        for m in (sys.modules[__name__],review,review.gate,review.gate.input_edges,review.gate.pins):
            path = Path(m.__file__).resolve()
            files[str(path.relative_to(old.DATA.parents[2]))] = digest(path)
        path = review.DATA/'combined.jsonl'
        require(digest(path)==review.PINS['combined'],'Changed boundary reference')
        files[str(path.resolve().relative_to(old.DATA.parents[2]))] = digest(path)
        return files

    def evaluate(self,path,role):
        result = super().evaluate(path,role)
        if role=='public':
            return result
        result['method'] = review.gate.VERSION
        if result['reward']==1:
            detail = result['review']
            extra = review.additional(self.c.name,path,dict(detail,category='pass'),self.prefix)
            require(extra['method']==review.gate.VERSION,'Missed boundary check')
            detail['checks'].append(extra['boundary_check']['status'])
            detail.update(reward=extra['reward'],version=extra['method'],boundary=extra['boundary_check'])
            result.update(reward=extra['reward'],verification_complete=extra['reward']==1,
                          category='pass' if extra['reward']==1 else 'transition_mismatch')
        return result


class Current(old.Clocked):
    engine = sys.modules[__name__]

    def __init__(self):
        self.stem = 'clockv4'

    @staticmethod
    def receipts():
        return [*old.CASES.receipts(),review.DATA/'combined.jsonl']

    @cached_property
    def cases(self):
        verifier = old.v.api.digest(Grade.identity())
        result = {}
        for i,s,params in old.CASES.catalog():
            if params[-1][2].name in review.gate.targets():
                s = dict(s,verifier=verifier,bank=old.sem.key(s['bank'],review.PINS['combined']),
                         condition=old.sem.key(s['condition'],verifier))
                i = dict(i,config=old.configuration(s,i['file']))
            result[i['config']] = i,s,params
        require(len(result)==124,'Panel drift')
        return result

    def bind(self,slot,root,prefix=None):
        i,s,(info,_,_,params) = self.cases[old.configuration(slot,'target.sv')]
        require(s=={k:v for k,v in slot.items() if k!='trial'},'Changed condition')
        if params[2].name not in review.gate.targets():
            return old.CASES.bind(slot,root,prefix)
        prev = old.consume.single(prev for item,prev,_ in old.CASES.catalog() if item['key']==i['key'])
        meta,files,_,_ = old.CASES.bind(prev,root,prefix)
        grade = Grade(info,params,prefix)
        require(old.v.api.digest(grade.files)==s['verifier'],'Changed boundary verifier')
        return meta,files,grade,type(grade).replay


BANK = Current()


def transitions():
    for (item,slot,_),(next_item,next_slot,_) in zip(old.CASES.catalog(),BANK.catalog(),strict=True):
        require(item['key']==next_item['key'] and all(slot[k]==next_slot[k] for k in slot
                if k not in ('condition','verifier','bank')),'Changed public problem')
        yield dict(problem=item['key'],before=item['config'],after=next_item['config'],
                   old_verifier=slot['verifier'],verifier=next_slot['verifier'],
                   updated=slot!=next_slot)


def challenge(prefix):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for meta,_,d,_,text in pin_report.tasks():
            t = meta['trial']
            for label,bank in [('before',old.CASES),('after',BANK)]:
                item,slot,_ = old.consume.single(r for r in bank.catalog() if r[2][-1][2].name==d.name)
                folder = root/(label+'-'+t)
                _,files,g,replay = bank.bind(slot,folder,prefix)
                src = files['target.sv']
                for variant,code in [('original',text),('edited',review.gate.fix(d.name,text,t))]:
                    src.write_bytes(code.encode())
                    for role in ('public','terminal','heldout'):
                        out = folder/(variant+'-'+role)
                        result = g.grade(src,out,role)
                        require(result==replay(g,out,role,digest(src)),'Replay changed')
                        if role!='public':
                            require(result['reward']==int(variant=='edited' or label=='before'),
                                    'Unexpected repair result')
                        yield dict(trial=t,variant=variant,stage=role,protocol=label,config=item['config'],
                                   problem=item['key'],source=digest(src),reward=result['reward'],
                                   category=result['category'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    print(freeze(args.out/'transition.jsonl',transitions()))
    print(freeze(args.out/'challenge.jsonl',challenge(args.prefix)))
    print(freeze(args.out/'gate.jsonl',BANK.controls(args.prefix)))
