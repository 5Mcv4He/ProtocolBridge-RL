"""Frozen runs and their exact local MLX inputs. Offline input preparation only."""
from pathlib import Path
from functools import lru_cache
from . import handoff as tasks, handoff_training, handoff_frame
from .review import signature
from ..archive import digest
from research.phase_vi.assets import require
from research.phase_vi.pipeline import write

FIRST = ('712-base', '712-unique', '712-shared', '942-shared', '942-unique')
SECOND = ('712-shape', '712-sign', '942-sign', '942-shape')
BALANCED = ('712-sign', '712-shape', '712-connect', '942-connect', '942-shape', '942-sign')
REPLICA = ('712-base', '712-linked', '712-crossed', '942-crossed', '942-linked',
           '712-shape', '942-shape')
STUDIES = {
    'replica': ('replica', 'edit', REPLICA),
    'balanced': ('historical', 'edit', BALANCED),
    'matched': ('blind', 'edit', BALANCED),
    'camouflage': ('camouflage', 'edit', BALANCED),
    'first': ('historical', 'edit', FIRST),
    'second': ('historical', 'edit', SECOND),
    'transfer': ('blind', 'edit', FIRST + SECOND),
    'context': ('blind', 'context', FIRST[:1] + SECOND),
    'full': ('blind', 'full', FIRST[:1] + SECOND),
}


@lru_cache(None)
def material(study):
    panel, mode, arms = STUDIES[study]
    if study == 'replica':
        from .handoff_cross import generate
        train = generate()
    elif study in ('balanced', 'matched', 'camouflage'):
        train = handoff_training.generate(balanced=True)[0]
    elif study == 'first':
        train = tasks.training()
    elif study == 'second':
        train = handoff_training.generate()[0]
    elif study == 'transfer':
        train = {**material('first')[0], **material('second')[0]}
    else:
        train = handoff_frame.build(mode)[0]
    test = tasks.inputs(panel, mode)
    require(not {r['prompt'] for rows in train.values() for r in rows} &
            {r['prompt'] for r in test['test']}, 'Repeated question')
    return train, test


def parent(study, name):
    if study == 'replica' and name.endswith('-shape'):
        return 'balanced-' + name
    if study in ('matched', 'camouflage'):
        return 'balanced-' + name
    if study == 'transfer' and not name.endswith('-base'):
        return ('first-' if name in FIRST else 'second-') + name


def plan(study, name, adapter=None):
    require(name in STUDIES[study][2], 'Unexpected arm')
    train, test = material(study)
    seed, arm = name.split('-')
    full = study == 'full'
    code = Path(__file__).with_name('module_fit.py' if full else 'sft.py')
    cfg = dict(train=study+'-train.json', test=study+'-test.json', size='15', seed=int(seed),
               arm=arm, lr=5e-5, max_tokens=1280 if full else 112, code=digest(code))
    cfg['files'] = {cfg['train']: signature(train), cfg['test']: signature(test)}
    if full:
        cfg['short_tokens'] = cfg['max_tokens']
    if origin := parent(study, name):
        require(bool(adapter), 'Need completed source fit')
        cfg.update(arm='base', start=origin, adapter=adapter)
    return cfg


def prepare(root, study):
    train, test = material(study)
    for name in STUDIES[study][2]:
        origin = parent(study, name)
        adapter = digest(root / origin / 'final/adapters.safetensors') if origin else None
        cfg = plan(study, name, adapter)
        for file, data in ((cfg['train'], train), (cfg['test'], test), (study+'-'+name+'.json', cfg)):
            if (root / file).exists():
                require(digest(root / file) == signature(data), 'Frozen input mismatch')
            else:
                write(root / file, data)
    return [study+'-'+name for name in STUDIES[study][2]]


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', choices=STUDIES)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    print(*prepare(args.output, args.study), sep='\n')
