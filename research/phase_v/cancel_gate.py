"""Cross two archived RTL structures with all combinations of the two measured faults."""
from functools import lru_cache
from itertools import product
from pathlib import Path
import json

from research.phase_ii.audit import fingerprint, require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import digest, read
from task_families.response_slots import cancellation as design, probe_grade
from . import response_mechanism as model, response_gate

base = model.base


@lru_cache(maxsize=1)
def implementations():
    return tuple(model.originals())


def pin_result(word):
    seq = design.stimulus(word)
    streams = []
    for flags in design.PROFILES:
        pins = list(model.prediction(seq,*flags))
        streams.append([(last, owned) for _,_,last,_,owned in pins])
    pairs = design.probes.distinguish(streams)
    for goal, original in [('progress','admission'),('reset','error'),('joint','joint')]:
        if pairs==design.probes.expected(original):
            return goal
    require(len(pairs)==5,'Unexpected trace partition')
    return 'partial'


def legal_by_pins(word):
    if not set(word).intersection('AB'):
        return False
    seq = design.stimulus(word)
    faulty = list(model.prediction(seq,False,True))
    good = list(design.probes.score.predict(model.DEVICE,seq))
    for i,c in enumerate(word,1):
        if (c in 'AB' and not faulty[i][0]) or (c in '01' and good[i][1]):
            return False
    return not good[-1][-1]


def exhaustive():
    expected = dict(design.legal())
    for size in range(1,design.LIMIT+1):
        count = 0
        for w in product(design.OPS,repeat=size):
            require(legal_by_pins(w)==(w in expected),'Schedule predictors disagree')
            if w in expected:
                count += 1
                require(pin_result(w)==expected[w],'Pair prediction mismatch')
        yield dict(size=size,checked=len(design.OPS)**size,legal=count)


def hardware(impl,flags,words,substitute=None):
    trial, text = implementations()[impl]
    src = model.ports.strip_comments(model.variant(trial,text,*(substitute or flags)))
    # Prime once before reading the pre-edge ownership pins of an unmasked design.
    cycles = [(1,0,0,0,0,0,0,0)]
    want = [(0,)*5]
    for word in words:
        seq = design.stimulus(word)
        cycles.extend(seq)
    want.extend(model.prediction(cycles[1:],*flags))
    tb,vectors,n = base.edge_audit.separate(base.packer.pack(model.DEVICE,cycles,want,1))
    require(tb.count('if(answer!==actual)')==1,'Unexpected monitor')
    return (tb.replace('if(answer!==actual)','if(i>0 && answer!==actual)'),vectors,n),src


@lru_cache(maxsize=1)
def cases():
    jobs = []
    for impl,flags in product((0,1),design.PROFILES):
        for flip in (None,0,1):
            other = tuple(v^(k==flip) for k,v in enumerate(flags))
            words = [w for w,_ in design.legal()] if flip is None else [tuple('ACA00')]
            mat,src = hardware(impl,flags,words,other)
            if flip is None:
                expect = dict(status='pass',observations=mat[2])
            else:
                altered = hardware(impl,other,words)[0]
                for i,(a,b) in enumerate(zip(mat[1].splitlines(),altered[1].splitlines(),strict=True)):
                    if a!=b:
                        expect = dict(status='counterexample',check='pins',index=i,
                                      expected=a[-13:],actual=b[-13:])
                        break
                else:
                    raise ValueError('Missed swapped profile')
            info = dict(task='burst_cancellation',control=f"rtl{impl}-{int(flags[0])}{int(flags[1])}-{flip}",
                        parent=implementations()[impl][0],source=fingerprint(src),vectors=fingerprint(mat[1]),
                        bench=fingerprint(mat[0]),length=mat[2],expect=expect)
            jobs.append((info,mat,src))
    return tuple(jobs)


def verify(info,r):
    require(observation(r)==info['expect'],'Incorrect profile response')


def opened(prefix):
    for info,mat,src in cases():
        r = base.challenge.simulate(prefix,mat,src)
        verify(info,r)
        yield dict(info,**r)


def audit(opened,industrial,prefix=None,replay=False):
    response_gate.production_gate.audit(opened,industrial,prefix,replay,cases)
    require(all(r[k+'_seconds']>0 and len(r[k+'_sha256'])==64
                for r in read(industrial) for k in ('compile','run')), 'Missing cost')


def parse(raw):
    if len(raw)>256 or not raw.isascii():
        return None
    try:
        w = json.loads(raw.decode('ascii'))
    except ValueError:
        return None
    if isinstance(w,list) and 1<=len(w)<=design.LIMIT and all(c in tuple(design.OPS) for c in w):
        return tuple(w)


class Grade(probe_grade.Grade):
    @classmethod
    def identity(cls):
        paths = [Path(m.__file__) for m in (model,design)]+[Path(__file__)]
        return {**super().identity(),**{str(p.relative_to(Path(__file__).resolve().parents[2])):
                digest(p) for p in paths},'parents':[fingerprint(text) for _,text in implementations()]}

    def evaluate(self,path,role):
        require(self.files==self.identity() and role in ('public','terminal','heldout'),'Verifier drift')
        rec = dict(task_id=self.c.name,source_sha256=digest(path),verifier=self.files,
                   evaluation_role=role,method='cancellation-v1')
        w = parse(path.read_bytes())
        if not w:
            return dict(rec,reward=None,category='invalid_submission',verification_complete=False)
        event = design.schedule(w)
        sims = []
        require(legal_by_pins(w)==(event is not None),'Legality mismatch')
        if event is not None:
            require(pin_result(w)==event,'Incorrect witness')
            for flags in design.PROFILES:
                mat,rtl = hardware(int(role!='public'),flags,[w])
                sims.append(dict(source=fingerprint(rtl),vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),
                                 result=base.simulate(mat,rtl,self.prefix)))
        passed = w in design.solutions(self.c)
        require(rec['source_sha256']==digest(path),'Submission changed')
        return dict(rec,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=passed,checks=sims)

    def replay(self,dest,role,h):
        def stable(row):
            return dict(row,checks=[dict(x,result=observation(x['result'])) for x in row.get('checks',[])])
        receipt = base.v.read(dest/'result.json')
        require(receipt['source_sha256']==h and receipt['evaluation_role']==role
                and stable(receipt)==stable(self.evaluate(dest/self.filename,role)), 'Changed test receipt')
        return receipt


def controls(prefix):
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'stimulus.json'
        for p in design.objects():
            best = design.solutions(p)
            for other in design.objects():
                for word in design.solutions(other):
                    path.write_text(design.probes.encode(word))
                    result = Grade(p,prefix).evaluate(path,'terminal')
                    require(result['reward']==int(word in best),'Cross-contract acceptance error')
                    yield dict(task=p.name,proposal=other.name,source=result['source_sha256'],
                               reward=result['reward'])
