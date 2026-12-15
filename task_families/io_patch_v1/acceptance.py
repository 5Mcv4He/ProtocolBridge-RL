"""Exercise the accepted timing SDK sequence against the sparse correction format."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from task_families.io_timing_v1 import acceptance as old
from . import task
from .patch import require, sha, origins, samples, apply


def engine(key):
    spec = spec_from_file_location(old.__name__+'_patch',old.__file__)
    worker = module_from_spec(spec)
    spec.loader.exec_module(worker)
    worker.material = lambda:task.material(key)
    table, = [t for k,t,_ in origins() if k==key]
    worker.controls = lambda: [('sign' if k=='single_miss' else k,r,b,v)
                               for k,r,b,v in samples(table)]
    return worker


def validate(key,row):
    meta,files,_,_ = task.material(key)
    table, = [t for k,t,_ in origins() if k==key]
    require(row['source']==sha(old.__file__) and row['task']==meta['task_id']
            and row['gate']==meta['gate_sha256'] and row['accepted'] and row['submitted']
            and row['model_inference_requests']==row['observations_exposed_to_model']==0
            and row['registered_calls']==row['sdk_results']==10,'Missing SDK evidence')
    examples = {k:b for k,r,b,v in samples(table)}
    raw = [files['workspace/patch.json'].encode(),examples['single_miss'],examples['reordered']]
    require(len(row['jobs'])==3,'Missing public action')
    seen = set()
    for i,(job,b,want) in enumerate(zip(row['jobs']+[row['terminal']],raw+raw[-1:],[None,0,1,1])):
        require(job['source_sha256']==sha256(b).hexdigest() and job['reward']==want and job['origin']==key
                and job['evaluation_role']==('terminal' if i==3 else 'public')
                and job['verification_complete']==(want is not None),'Wrong delivered file')
        if want is not None:
            require(job['archive'] not in seen and job['checks']==8
                    and job['expanded_sha256']==sha256(apply(table,b)).hexdigest()
                    and job['period_ns']==(8 if i==3 else 10),'Stale measurement')
            seen.add(job['archive'])
