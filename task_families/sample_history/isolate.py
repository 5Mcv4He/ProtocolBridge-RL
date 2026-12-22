"""Resolve whether a production failure is in test synthesis or in its response table."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, read, require
from . import fixture, screen

PARENTS = Path(__file__).resolve().parents[2]/'experiments/phase-v/sample-history/wave/faults.jsonl'
PIN = '3774de063651ca0ec6df9ba328442eb7c98c548e4412a1be48b9fd34bb94d448'
STARTS = ('draft',)


@dataclass(frozen=True)
class Exercise:
    base: screen.Job
    parent: dict | None

    @property
    def family(self):
        return self.base.family

    @property
    def name(self):
        tag = 'predict_'+self.parent['trial'] if self.parent else 'search'
        return self.base.name+'_'+tag

    @property
    def program(self):
        if self.parent:
            return screen.parse(self.base,self.parent['submission'].encode())[0]
        return json.loads(self.base.source('draft'))[0]

    def spec(self):
        prior = self.base.spec()
        left,rest = prior.split('Issue the same fixed program',1)
        contract,report = rest.split('Submit stimulus.json',1)
        if self.parent:
            return ('Audit the first observed differences. No detection target applies. '
                    'Keep the supplied program exactly '+json.dumps(self.program)+
                    ' even if it separates no variants. Change the differences only. '
                    'Issue the same fixed program'+contract+'Submit stimulus.json'+report)
        return (left+'Issue the same fixed program'+contract+
                f'Submit stimulus.json as a single JSON array of 1 to {self.base.limit} command indices. '
                'No difference report is required. Use ASCII JSON up to 1024 bytes.\n')

    def source(self,k):
        require(k in STARTS,'Unknown origin')
        return self.parent['submission'] if self.parent else json.dumps(self.program)+'\n'

    def parse(self,raw):
        if self.parent:
            words,diff = screen.parse(self.base,raw)
            require(words==self.program,'Changed stimulus')
            return words,diff
        require(0<len(raw)<=1024 and raw.isascii(),'Bad program')
        try:
            words = json.loads(raw.decode('ascii'))
        except RecursionError as e:
            raise ValueError('Nested input') from e
        require(type(words) is list and 1<=len(words)<=self.base.limit and
                all(type(i) is int and 0<=i<len(screen.WORDS[self.base.device]) for i in words),
                'Bad commands')
        return words,None

    def repaired(self):
        d,goal = self.base.device,self.base.goal
        if self.parent:
            return json.dumps([self.program,screen.differences(d,goal,self.program)])+'\n'
        return json.dumps(screen.shortest(d,goal)[0])+'\n'


def objects():
    by_name = {job.name:job for job in screen.objects()}
    require(digest(PARENTS)==PIN,'Unapproved starting files')
    for base in by_name.values():
        yield Exercise(base,None)
    for p in read(PARENTS):
        job = Exercise(by_name[p['task']],p)
        initial = job.source('draft')
        require(fingerprint(initial)==p['source'] and not screen.classify(job.base,
                *job.parse(initial.encode()))['predicted'],'Not a prediction error')
        yield job


class Grade(fixture.Grade):
    @classmethod
    def identity(cls):
        root = Path(__file__).resolve().parents[2]
        return {**super().identity(), **{str(p.relative_to(root)):digest(p)
                for p in [Path(__file__),Path(fixture.__file__),PARENTS]}}

    def evaluate(self,path,role):
        require(role in fixture.verify.score.STAGES and self.files==self.identity(),'Grade drift')
        raw = path.read_bytes()
        base = dict(source_sha256=sha256(raw).hexdigest(),task_id=self.c.name,verifier=self.files,
                    evaluation_role=role,method='sample-isolation-1')
        try:
            words,labels = self.c.parse(raw)
        except ValueError:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        obj = self.c.base
        expected = screen.differences(obj.device,obj.goal,words)
        passed = labels==expected if self.c.parent else screen.accept(obj.goal,expected)
        material,rtl = fixture.bench(obj,[words])
        result = fixture.simulate(material,rtl,self.prefix)
        require(digest(path)==base['source_sha256'],'Program changed')
        return dict(base,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                    verification_complete=bool(passed),observation=result,bench=fingerprint(material[0]),
                    vectors=fingerprint(material[1]),emitted=fingerprint(rtl))
