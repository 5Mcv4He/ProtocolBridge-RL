"""Re-execute three scan grids and regenerate each selected pin contrast.

Use an isolated, resource-limited host. The frozen archive contains historical RTL.
"""
from pathlib import Path
import argparse
from .archive import load
from . import legal, multiscan, serial
from .scan_report import summarize
from .targeted import generate
from research.phase_vi.pipeline import read, database
from research.phase_vi.assets import require


def recheck(index, dest):
    dest.mkdir(parents=True,exist_ok=False)
    for name,make in [('scan',legal.vectors),('serial',serial.material),('multi',multiscan.material)]:
        folder = dest/name
        legal.run(index,folder,make)
        with database(index) as db:
            stats,rows = summarize(db,folder,name=='scan')
        expected = {x['key']:x for x in load(name)}
        for row in rows:
            prior = expected.pop(row['key'])
            if name=='multi':
                row['output'] = read(folder/'measured'/row['task']/row['sha']).get('output')
            require(row==prior,'Changed scan evidence')
        require(not expected,'Incomplete set')
        controls = list(load('multi-controls')) if name=='multi' else [
            x for x in load('controls') if x['grid']==('legal2' if name=='scan' else name)]
        for control in controls:
            actual = read(folder/'controls'/control['task']/control['label'])
            require(all(control[k]==actual[k] for k in ('sha','status','failed','output')),
                    'Control drift')
        print(name,len(controls),len(rows),stats['counts'],flush=True)
        if name=='scan':
            with database(index) as db:
                independent = list(generate(rows,list(load('wave')),db))
            require(independent==list(load('transfer')), 'Contrast drift')
            print('Independent contrasts',len(independent),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('index',type=Path)
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    recheck(args.index,args.destination)
