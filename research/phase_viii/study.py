"""Build content-pinned prompts without running a model."""
from pathlib import Path
from functools import lru_cache
from dataclasses import dataclass
import sys

from research.phase_vi.pipeline import write
from research.phase_vi.assets import require
from research.phase_vii.archive import digest
from research.phase_vii.generalization.review import signature
from . import tasks, curriculum

FIRST = ('712-base', '712-unique', '712-shared', '942-shared', '942-unique')


@dataclass(frozen=True)
class Study:
    arms: tuple
    panel: str = 'dev'
    mode: str = 'edit'
    layout: str = 'plain'
    train: str = 'first'


SECOND = ('712-logic', '712-varied', '942-varied', '942-logic')
MIX = ('712-mixed', '942-mixed')
FRAME = ('712-unique','712-varied','942-varied','942-unique')
STUDIES = {'third': Study(MIX, train='third'),
           'table': Study(MIX, layout='rows', train='third'),
           'context': Study(FRAME, mode='context', train='context'),
           'full': Study(FRAME, mode='full', train='full'),
           'first': Study(FIRST), 'second': Study(SECOND, train='second'),
           'rows': Study(SECOND, layout='rows', train='second')}


# Frozen transfer. Same adapters for every representation of a rule.
VARIED = ('712-varied', '942-varied')
for prefix, panel in [('new', 'reserve'), ('rare', 'exotic')]:
    STUDIES.update({
        prefix+'a': Study(FIRST, panel),
        prefix+'b': Study(SECOND, panel, train='second'),
        prefix+'c': Study(MIX, panel, train='third'),
        prefix+'table': Study(VARIED, panel, layout='rows', train='second'),
        prefix+'mixrows': Study(MIX, panel, layout='rows', train='third'),
        prefix+'natural': Study(VARIED, panel, layout='original', train='second'),
        prefix+'mixwords': Study(MIX, panel, layout='original', train='third'),
        prefix+'patch': Study(('712-base',)+FRAME, panel, mode='context', train='context'),
        prefix+'file': Study(('712-base',)+FRAME, panel, mode='full', train='full'),
    })


# Separate, exploratory cross-domain test on actual earlier model files.
# Preserve STUDIES as the initial frozen denominator.
HISTORY = {'field': Study(('712-base',)+FRAME, 'field', 'context', 'original', 'context')}
ALL = {**STUDIES, **HISTORY}


@lru_cache(None)
def material(study):
    info = ALL[study]
    if info.train in ('context','full'):
        train = curriculum.framed(info.train)[0]
    else:
        train = {'first': tasks.training, 'second': tasks.diversity,
                 'third': curriculum.mixed}[info.train]()
    if info.panel == 'field':
        from . import field
        test = field.questions()
    else:
        test = tasks.questions(info.panel, info.mode, info.layout)
    require(not {t['prompt'] for t in test['test']} &
            {t['prompt'] for arm in train.values() for t in arm}, 'Prompt contamination')
    return train, test


def parent(study, name):
    info = ALL[study]
    if study != info.train and not name.endswith('-base'):
        return info.train+'-'+name


def plan(study, name, adapter=None):
    require(name in ALL[study].arms, 'Unknown arm')
    train, test = material(study)
    seed, arm = name.split('-')
    full = ALL[study].mode == 'full'
    code = Path(__file__).parents[1]/'phase_vii/generalization'/('module_fit.py' if full else 'sft.py')
    cfg = dict(train=study+'-train.json', test=study+'-test.json', size='15', seed=int(seed),
               arm=arm, lr=5e-5, max_tokens=768 if full else 112, code=digest(code))
    cfg['files'] = {cfg['train']: signature(train), cfg['test']: signature(test)}
    if full:
        cfg['short_tokens'] = cfg['max_tokens']
    if origin := parent(study, name):
        require(bool(adapter), 'Need completed fit')
        cfg.update(arm='base', start=origin, adapter=adapter)
    return cfg


def prepare(root, study):
    train, test = material(study)
    jobs = []
    for name in ALL[study].arms:
        origin = parent(study, name)
        adapter = digest(root / origin / 'final/adapters.safetensors') if origin else None
        cfg = plan(study, name, adapter)
        job = study+'-'+name
        for file, data in ((cfg['train'], train), (cfg['test'], test), (job+'.json', cfg)):
            write(root / file, data)
        jobs.append(job)
    return jobs


if __name__ == '__main__':
    print(*prepare(Path(sys.argv[2]), sys.argv[1]), sep='\n')
