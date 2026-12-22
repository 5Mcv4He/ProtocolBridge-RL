"""Keep frozen shared drafts and public feedback, add a versioned terminal rule."""
from argparse import ArgumentParser
from functools import cached_property
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import digest,freeze,require
from . import channel_release as review, clocked_current as previous, consume

old = previous.old


class Grade(previous.Grade):
    @staticmethod
    def identity():
        files = previous.Grade.identity()
        for m in (sys.modules[__name__],review,review.gate):
            p = Path(m.__file__).resolve()
            files[str(p.relative_to(old.DATA.parents[2]))] = digest(p)
        review.records('changes')
        path = review.DATA/'changes.jsonl'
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
            check = extra['channel_check']
            detail['checks'].append(check['status'])
            detail.update(reward=extra['reward'],version=extra['method'],channel=check)
            result.update(reward=extra['reward'],verification_complete=extra['reward']==1,
                          category='pass' if extra['reward']==1 else 'transition_mismatch')
        return result


class Current(previous.Current):
    engine = sys.modules[__name__]

    def __init__(self):
        self.stem = 'clockv5'

    @staticmethod
    def receipts():
        return [*previous.BANK.receipts(),review.DATA/'changes.jsonl']

    @cached_property
    def cases(self):
        verifier = old.v.api.digest(Grade.identity())
        result = {}
        for i,s,params in previous.BANK.catalog():
            if params[-1][2].name in review.gate.targets():
                s = dict(s,verifier=verifier,bank=old.sem.key(s['bank'],review.PINS['changes']),
                         condition=old.sem.key(s['condition'],verifier))
                i = dict(i,config=old.configuration(s,i['file']))
            result[i['config']] = i,s,params
        require(len(result)==124,'Panel drift')
        return result

    def bind(self,slot,root,prefix=None):
        i,s,(info,_,_,params) = self.cases[old.configuration(slot,'target.sv')]
        require(s=={k:v for k,v in slot.items() if k!='trial'},'Changed condition')
        if params[2].name not in review.gate.targets():
            return previous.BANK.bind(slot,root,prefix)
        prev = consume.single(prev for item,prev,_ in previous.BANK.catalog() if item['key']==i['key'])
        meta,files,_,_ = previous.BANK.bind(prev,root,prefix)
        grade = Grade(info,params,prefix)
        require(old.v.api.digest(grade.files)==s['verifier'],'Changed channel verifier')
        return meta,files,grade,type(grade).replay


BANK = Current()


def transitions():
    for (i,s,_),(item,slot,_) in zip(previous.BANK.catalog(),BANK.catalog(),strict=True):
        require(item['key']==i['key'] and all(slot[k]==s[k] for k in s
                if k not in ('condition','verifier','bank')),'Changed problem')
        yield dict(problem=i['key'],before=i['config'],after=item['config'],updated=s!=slot,
                   verifier=slot['verifier'],old_verifier=s['verifier'])


def challenge(root,prefix):
    names = {r['trial'] for r in review.records('changes') if r.get('prior') and r['status']=='counterexample'}
    for row,text in review.gate.inputs(root):
        trial = row['trial']
        if trial not in names:
            continue
        names.remove(trial)
        variants = [('original',text)]
        if trial==review.gate.TRIAL:
            variants.append(('edited',review.gate.repaired(text)))
        for variant,code in variants:
            for role in ('public','terminal','heldout'):
                pair = []
                for tag,bank in [('before',previous.BANK),('after',BANK)]:
                    i,s,_ = consume.single(e for e in bank.catalog() if e[2][-1][2].name==row['task'])
                    with TemporaryDirectory() as tmp:
                        path = Path(tmp)
                        _,files,g,replay = bank.bind(s,path/'initial',prefix)
                        src = files['target.sv']
                        src.write_bytes(code.encode())
                        result = g.grade(src,path/'result',role)
                        require(result==replay(g,path/'result',role,digest(src)),'Inconsistent replay')
                        pair.append(dict(trial=trial,variant=variant,stage=role,protocol=tag,
                                         problem=i['key'],config=i['config'],source=digest(src),
                                         reward=result['reward'],category=result['category']))
                require(pair[0]['problem']==pair[1]['problem'],'Changed parent')
                if role=='public':
                    require(pair[0]['category']==pair[1]['category'] and pair[0]['reward']==pair[1]['reward'],
                            'Changed public outcome')
                else:
                    require(pair[1]['reward']==int(variant=='edited'),'Changed channel result')
                yield from pair
    require(not names,'Missing archived counterexample')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for k in ('prior','out','prefix'):
        cli.add_argument(k,type=Path)
    a = cli.parse_args()
    a.out.mkdir(parents=True)
    for name,records in [('transition',transitions()),('challenge',challenge(a.prior,a.prefix)),
                         ('gate',BANK.controls(a.prefix))]:
        print(name,freeze(a.out/(name+'.jsonl'),records),flush=True)
