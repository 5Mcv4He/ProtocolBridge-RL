"""Single local entry point. All outputs are private unless separately reviewed."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('storage',type=Path)
    p.add_argument('assets',type=Path)
    p.add_argument('stage',choices=['prepare','first','history','online','confirm','run','check'])
    p.add_argument('plans',nargs='*')
    a=p.parse_args()
    root=a.storage
    assets=a.assets
    assert sys.flags.optimize==0
    assert root.resolve()!=assets.resolve()
    assert Path('research/phase_t1').is_dir(), 'Start at the repository root'
    os.environ.update(HF_HUB_OFFLINE='1',HF_HOME=str(root/'cache'),TOKENIZERS_PARALLELISM='false',
                      OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    plans=root/'plans'
    data=root/'data'
    panel=data/'panel-v1'
    def call(module,*args):
        subprocess.run([sys.executable,'-m','research.phase_t1.'+module,*map(str,args)],check=True)
    def run(names):
        assert names
        for name in names:
            assert name==Path(name).name
            call('queue',root,plans/(name+'.json'))
    if a.stage=='prepare':
        root.mkdir(parents=True,exist_ok=True)
        for path in (plans,root/'runs',data,root/'audit'):
            path.mkdir(exist_ok=False)
        call('build',panel,'--prefix',assets/'icarus')
        call('freeze',panel,assets/'models/qwen-coder-15-q4')
        call('strategies',panel,assets,data/'strategies-v1')
        call('counterfactual',root,assets,data/'r1-v1')
        call('ambiguity',root,assets)
        call('native',assets/'icarus',data/'native-v1')
        call('blocked',root,assets)
        call('coverage',root,assets)
        call('alignment',root,assets)
        call('shortcut',root,assets,root/'audit/shortcut.json')
        call('contrast_plan',root,assets,plans/'c1.json')
        call('confirm',root,'declare')
        call('overlap',root,assets,root/'audit/overlap.json')
    elif a.stage=='first':
        from .plan import first
        plan=first(root,assets)
        # Keep compatibility with the published successful 3B trial identifiers.
        for job in plan.jobs:
            job['name']=job['name'].replace('canonical-3-','canonical-3v2-')
            job['args']=[x.replace('/canonical-3-','/canonical-3v2-')for x in job['args']]
        plan.save(plans/'first.json')
    elif a.stage=='history':
        call('repairs',assets,data/'history-v1')
        call('repair_plan',root,assets)
        call('legacy',root,assets)
    elif a.stage=='online':
        for name in ('smoke','observe','continue','strict','dense','mean'):
            call('online_plan',root,assets,name,plans/('o1-'+name+'.json'))
    elif a.stage=='confirm':
        call('confirm',root,'seal','--assets',assets)
        print('Run the printed batches in the indicated order.')
    elif a.stage=='run':
        run(a.plans)
    else:
        call('receipts',root)
        if (root/'release').exists():
            call('confirm',root,'verify')


if __name__=='__main__':
    main()
