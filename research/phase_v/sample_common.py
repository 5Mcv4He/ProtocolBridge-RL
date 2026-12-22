"""Freeze an independent public-feedback intervention; keep all strict tests."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from research.phase_iv6.coverage import digest, freeze, read, require
from task_families.sample_history.common import Grade, design, material, score
from . import sample_entry as parent
from .channels import Bank


def challenge(prefix):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        for c in design.objects():
            other = next(d for d in design.objects() if d.family==c.family and
                         d.observer==c.observer and d.mode!=c.mode)
            require(material(c,'public')==material(other,'public'), 'Rules distinguishable')
            for phase in ('terminal','heldout'):
                require(material(c,phase)==score.material(c,phase),'Strict test drift')
            grade = Grade(c,prefix)
            for kind in (*design.LEGAL,*design.STARTS[2:],'opposite'):
                path.write_text(other.source('primary') if kind=='opposite' else c.source(kind))
                r = grade.evaluate(path,'public')
                require(r['category'] in ('pass','transition_mismatch'), 'Inconclusive public check')
                if kind in (*design.LEGAL,'opposite'):
                    require(r['reward']==1, 'Public test rejects an approved rule')
                if kind=='opposite':
                    for phase in ('terminal','heldout'):
                        require(grade.evaluate(path,phase)['category']=='transition_mismatch',
                                'Non-discriminating strict grade')
                yield dict(task=c.name,kind=kind,source=r['source_sha256'],reward=r['reward'],
                           bench=r['bench'],vectors=r['vectors'],category=r['category'])


class Intervention(Bank):
    def receipts(self):
        return [parent.DATA/'common.jsonl',parent.DATA/'panel.jsonl']

    def audit(self,prefix=None,replay=False):
        parent.DEVICES.audit(prefix,replay)
        path,anchor = self.receipts()
        require(digest(path)==self.opened and digest(anchor)==self.industrial==parent.PANEL,
                'Changed ablation')
        if replay:
            require(list(read(path))==list(challenge(prefix)), 'Changed public controls')

    def catalog(self):
        base = list(parent.DEVICES.catalog())
        for (i,s,p),(j,t,q) in zip(super().catalog(),base,strict=True):
            require(p==q and all(s[k]==t[k] for k in ('task','origin','spec','initial','limits','feedback'))
                    and i['config']!=j['config'], 'Unmatched ablation')
            yield dict(i,partition='feedback_control',parent_config=j['config']),s,p


BANK = Intervention(sys.modules[__name__],'common',
                    '792323f0602b7488b04c0d2c73075976b22e8e3b3c0c31c6e316b2f86117fc65',parent.PANEL)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    a = parser.parse_args()
    print(freeze(a.out,challenge(a.prefix)))
