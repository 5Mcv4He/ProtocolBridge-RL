"""Recover a clean MLX input and its run plan without network access."""
import argparse
from pathlib import Path
import json
from .archive import load,digest
from .windows import route
from .layout import layout
from .binding import bind
from .transfer import transfer
from .corpus import material
from research.phase_vi.assets import require
from research.phase_vi.pipeline import write


def rebuild(name,dest):
    panel = list(load('wave'))
    extra = list(load('transfer'))
    run, = [x for x in load('learning') if x['run']==name]
    config = run['config']
    require(digest(Path(__file__).with_name('learn.py'))==config['trainer'],'Changed trainer')
    base = bind(panel)
    if name.startswith('layout-'):
        data = layout(panel,extra)
    elif name.startswith('window-'):
        data = route(panel,extra)
    elif name.startswith('size3-'):
        data = dict(train=base['train'],test={k:v for k,v in base['test'].items()
                                            if k in ('external-direct','external-reverse')})
    elif name.startswith('transfer15-'):
        data = transfer(panel, extra)
    elif name in ('floor05','floor15','pilot05'):
        data = material(panel)
    else:
        data = base
    path = dest/'corpus.json'
    write(path,data)
    require(digest(path)==config['sha'],'Training corpus mismatch')
    write(dest/'plan.json',config)
    return config


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run')
    cli.add_argument('destination',type=Path)
    args=cli.parse_args()
    print(json.dumps(rebuild(args.run,args.destination)))
