"""A non-editable input history. Preserve the original pin and bit obligations."""
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .contrast_entry import ALL,STUDY,Bank,PINS,Grade as Original,design,require,configuration,main,v
from .contrast_gate import fingerprint


@dataclass(frozen=True)
class Fixed:
    parent: design.Job

    @property
    def name(self):
        return self.parent.name+'_fixed'

    def spec(self):
        return self.parent.spec().replace('Keep rows exactly as supplied.',
               'The following rows are read-only and already applied. Do NOT include rows in your file.\n'
               +design.compact(self.parent.given)).replace('Keys exactly rows, pin','Keys exactly pin')

    def source(self,origin='locate'):
        require(origin=='locate','Wrong mode')
        return design.compact(dict(pin='',a=0,b=0,clear=[0,'',0]))+'\n'

    def expand(self,raw):
        require(raw.isascii() and len(raw)<=24000,'Bad size')
        try:
            obj = json.loads(raw,object_pairs_hook=design.unique)
        except RecursionError as e:
            raise ValueError('Excessive nesting') from e
        require(type(obj) is dict and set(obj)=={'pin','a','b','clear'},'Fields')
        return design.compact(dict(rows=self.parent.given,**obj))


class Grade(Original):
    @classmethod
    def identity(cls):
        return dict(Original.identity(),**{str(Path(__file__).resolve().relative_to(Path(__file__).resolve().parents[2])):v.sha(Path(__file__))})

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==self.identity(),'Contract drift')
        raw = path.read_bytes()
        start = v.sha(path)
        try:
            text = self.c.expand(raw)
        except ValueError:
            row = dict(category='invalid_submission',reward=None,verification_complete=False)
        else:
            with TemporaryDirectory() as tmp:
                p = Path(tmp)/'stimulus.json'
                p.write_bytes(text.encode())
                row = Original(self.c.parent,self.prefix).evaluate(p,role)
        require(raw==path.read_bytes() and start==v.sha(path),'Changed answer')
        return dict(row,task_id=self.c.name,method='read-only-waveform-1',verifier=self.files,
                    source_sha256=start,evaluation_role=role)


class FrozenRows(Bank):
    def catalog(self):
        parent = STUDY if self.stem=='fixedtrace' else ALL
        verifier = v.api.digest(Grade.identity())
        for item,s,p in parent.catalog():
            if p.mode!='locate':
                continue
            job = Fixed(p)
            slot = dict(s,task=job.name,initial=fingerprint(job.source()),spec=fingerprint(job.spec()),
                        verifier=verifier)
            slot['condition'] = v.api.digest([s['condition'],slot['spec'],slot['initial'],verifier])
            yield dict(item,config=configuration(slot,self.filename),key=slot['condition']),slot,job

    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        for _,s,job in self.catalog():
            require(job.parent.mode=='locate' and bool(job.parent.given),'Absent waveform')
            good = design.example(job.parent)
            rows = good.pop('rows')
            require(rows==job.parent.given,'Wrong waveform')
            for data,expected in [(good,1),(dict(good,a=good['b'],b=good['a']),0),(dict(good,rows=rows),None)]:
                raw = design.compact(data).encode()
                if expected is None:
                    try:
                        job.expand(raw)
                    except ValueError:
                        pass
                    else:
                        raise ValueError('Replaced the input')
                else:
                    parsed = design.parse(job.parent,job.expand(raw).encode())
                    require(all(design.classify(job.parent,parsed)[0].values())==expected,'Control drift')
                if replay:
                    with TemporaryDirectory() as tmp:
                        path = Path(tmp)/self.filename
                        path.write_bytes(raw)
                        require(Grade(job,prefix).evaluate(path,'terminal')['reward']==expected,'Adapter mismatch')


def bank(stem):
    return FrozenRows(sys.modules[__name__],stem,PINS['open'],PINS['industrial'],'stimulus.json','fault_isolation')


FIXED = bank('fixedtrace')
FULL = bank('allfixed')

if __name__=='__main__':
    main(FULL)
