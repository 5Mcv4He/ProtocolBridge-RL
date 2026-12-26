"""A measured prefix is evidence about prior cycles, never about the final cycle."""
from dataclasses import asdict, dataclass
import json
import random
import sys
from pathlib import Path
from research.phase_vi.activity import Activity, objectives, transitions
from research.phase_vi.storage import Storage, signals
from research.phase_vi.factory import Job, identity, pin, require
from research.phase_vi.sequences import Sequence, WORDS, fresh
from research.phase_vi.pipeline import read, write


@dataclass
class Variant:
    base: dict
    kind: str
    report: str

    def parent(self):
        cls = {'shortest': Sequence, 'switching': Activity, 'storage': Storage}
        return cls.get(self.base['kind'], Job)(**self.base)

    @property
    def name(self):
        return 'variant_'+identity(['measure-1', self.parent().name, self.kind, self.report])[:20]

    @property
    def file(self):
        return self.parent().file

    @property
    def parents(self):
        return self.parent().parents

    def grade(self, src):
        return self.parent().grade(src)

    def spec(self):
        return self.report+self.parent().spec()

    def initial(self):
        return self.parent().initial()


def follow(v, root):
    dest = root/'follow'
    rng = random.Random(839)
    groups = {}

    def add(phase, source, base, reports, bad, good):
        checks = [base.grade(x) for x in (bad,good)]
        require([x[0] for x in checks]==[0,1], 'Invalid controls')
        order = []
        for name, report in reports.items():
            job = Variant(asdict(base), name, report)
            write(dest/job.name/'job',asdict(job))
            write(dest/job.name/'gate',dict(name=job.name, spec=pin(job.spec()),
                  start=pin(job.initial()), parents=job.parents, base=base.name,
                  family=source, results=checks))
            order.append(job.name)
        rng.shuffle(order)
        groups.setdefault(phase, []).extend(order)

    for name in read(root/'probes/order.json')[::4]:
        g = read(root/'probes'/name/'gate')
        j = Sequence(**read(v/'allpairs'/g['base']/'job'))
        a,b = fresh(j.ref), fresh(j.second)
        i = next(i for i in range(len(a)) if a[i]!=b[i])
        word = WORDS[i]
        require(len(word)==3 and j.name==g['base'], 'Parent changed')
        hint = 'One shortest input word is '+json.dumps(word)+'. All shortest solutions still count.\n'
        trajectory = [int(a[WORDS.index(word[:n])],2) for n in (1,2)]
        prefix = 'Both designs produced the following packed decimal values after cycles 1 and 2 of that word: '
        add('given',g['family'],j,dict(given=hint, prior=hint+prefix+json.dumps(trajectory)+'.\n'),
            '[[0],0,0]',json.dumps([word,int(a[i],2),int(b[i],2)]))
    write(dest/'given.json',groups['given'])
    by_family = {}
    for gate in sorted((v/'activities').glob('*/gate')):
        item = read(gate)
        family = item['parents'][0]['family']
        by_family.setdefault(family,[]).append(gate)
    for family in rng.sample(sorted(by_family),16):
        d = rng.choice(by_family[family]).parent
        j = Activity(**read(d/'job'))
        table = fresh(j.ref)
        scores = transitions(table)
        require(scores==objectives(table) and max(scores.values())==read(d/'gate')['maximum'], 'Toggle disagreement')
        report = 'Measured packed output (unsigned decimal) after each one- and two-symbol word: '
        report += json.dumps({''.join(map(str,w)):int(bits,2) for w,bits in zip(WORDS,table) if len(w)<3})+'.\n'
        add('toggle',family,j,dict(raw='', table=report),json.dumps(min(scores,key=scores.get)),
            json.dumps(max(scores,key=scores.get)))
    write(dest/'toggle.json',groups['toggle'])
    for d in sorted((v/'tasks').glob('*/decision.json')):
        c = read(d).get('control',{})
        if c.get('kind')!='both':
            continue
        job = Job(**read(d.parent/'job.json'))
        require(job.name==c['name'] and pin(job.second)==c['positive'], 'Optimizer parent drift')
        a = c['results'][0][2]
        report = f"Measured initial design under the specified flow: {a['cells']} cells, depth {a['depth']}.\n"
        add('rewrite',job.parents[0]['task'],job,dict(original='', original_metrics=report),job.ref,job.second)
    write(dest/'rewrite.json',groups['rewrite'])
    for gate in sorted((v/'storage').glob('*/gate')):
        j = Storage(**read(gate.parent/'job'))
        target, lint = signals(j.ref)
        require(set(target)<=set(lint) and target, 'Lost inference')
        desc = 'Lint candidates (may contain extras): '+json.dumps(sorted(lint))+'.\n'
        add('storage',j.parents[0].get('family','storage'),j,dict(infer='', lint=desc),
            json.dumps(target[:-1]),json.dumps(target))
    write(dest/'storage.json',groups['storage'])


if __name__=='__main__':
    follow(*map(Path,sys.argv[1:]))
