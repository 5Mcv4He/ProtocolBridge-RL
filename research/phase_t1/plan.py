"""Generate immutable job plans. A fresh plan uses new output names."""
import argparse
import json
from pathlib import Path
from research.phase_t0.audit import file_digest


class Plan:
    def __init__(self,storage,assets,description):
        self.root=storage
        self.assets=assets
        self.data=storage/'data/panel-v1'
        self.description=description
        self.jobs=[]
        self.pins={}
        for item in ['freeze.json','manifest.json','train.jsonl','valid.jsonl','dev.jsonl','memory.jsonl']:
            self.pin(self.data/item)
        for name in ['fit','verify','score','contracts','queue','plan','loss_audit']:
            self.pin(Path(__file__).with_name(name+'.py').relative_to(Path.cwd()))
        for name in ['train','guard','audit']:
            self.pin(Path('research/phase_t0')/(name+'.py'))

    def pin(self,path):
        self.pins[str(path)]=file_digest(path)

    def job(self,name,module,size,options):
        assert name not in [x['name'] for x in self.jobs]
        opts=['--size',size,'--model',self.assets/'models'/f'qwen-coder-{size}-q4', *options]
        self.jobs.append(dict(name=name,module=module,min_gib=4.6 if size=='3' else 3.3,args=list(map(str,opts))))

    def score(self,name,size,adapter=None,train=None,panels=('memory','dev')):
        args=['--data',self.data,'--prefix',self.assets/'icarus','--panels',*panels]
        if adapter:
            args+=['--adapter',adapter]
        if train:
            args+=['--training',train]
        self.job(name,'score',size,args)

    def train(self,name,size,data,steps,seed=21,order_seed=21,order='shuffle',middle=True):
        self.pin(data)
        interval=steps//2
        self.job(name,'fit',size,['--train',data,'--valid',self.data/'valid.jsonl',
                                '--stop',steps,'--epochs',8,'--interval',interval,
                                '--seed',seed,'--order-seed',order_seed,'--order',order])
        for n in ([interval,steps] if middle else [steps]):
            self.score(name+f'-s{n}',size,self.root/'runs'/name/'model'/f'step-{n:04}',data)

    def save(self,path):
        with path.open('x') as f:
            json.dump(dict(study=self.description,jobs=self.jobs,pins=self.pins),f,indent=2)


def first(storage,assets):
    plan=Plan(storage,assets,'M0/M4/M10: base, one pass canonical, half and full checkpoint. Same 192 fault inputs, init and order 21. Dev only.')
    for size in ['15','05','3']:
        plan.score('baseline-'+size,size)
        plan.train('canonical-'+size+'-21',size,plan.data/'train.jsonl',96)
    return plan


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('storage','assets','plan'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    first(a.storage,a.assets).save(a.plan)
