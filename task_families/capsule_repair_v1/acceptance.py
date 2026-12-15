"""Exercise post-PASS regression on each capsule; require live full terminal paths by shape."""
from importlib.util import module_from_spec, spec_from_file_location
from hashlib import sha256
from pathlib import Path

from task_families.bridge_sites_v1 import acceptance as previous
from . import task
from .pins import ROOT, HOME, require, read, sha, PLAN, variant

POSITIVE = HOME/'repair-terminal'


def fixture(key, reference=False):
    raw = (ROOT/'tasks'/(key+'_repair')/'workspace/bridge.sv').read_text()
    options = variant(read(PLAN)['objects'][key]['spec'],raw)
    return next(iter(options.values())).decode() if reference else raw


spec = spec_from_file_location(previous.__name__+'_capsule',previous.__file__)
impl = module_from_spec(spec)
spec.loader.exec_module(impl)
impl.task = task
impl.fixture = fixture
prepare, verify, validate = impl.prepare, impl.verify, impl.validate


def representative(key):
    rows = read(task.full.PLAN)['cohorts']
    shape, = [r for r in rows if r['task']==key]
    sample, = [rows[i] for i in read(task.FAMILY)['positive_indices'] if rows[i]['count']==shape['count']]
    return sample['task']


def positive(key,receipt):
    meta,_,_,shape = task.material(key)
    raw = fixture(key,True).encode()[:-1]
    result = receipt['job']
    full = result['campaign']
    prior = read(HOME/'campaigns'/(key+'-reference.json'))
    require(key==representative(key) and receipt['gate']==meta['gate_sha256']
            and result['verification_complete'] and result['evaluation_role']=='terminal'
            and result['reward']==1 and result['category']=='pass' and result['compile_calls']==2
            and result['goal']==meta['goal'] and result['source_sha256']==full['source']==sha256(raw).hexdigest()
            and full['archive']!=prior['archive'] and full['source']!=prior['source']
            and full['suite']==prior['suite'] and full['cases']==shape['count'] and full['bins']==prior['bins']
            and result['handoff']['source']==full['source'] and result['handoff']['checked_edges']==100
            and result['handoff']['reward']==1 and result['handoff']['manifest']==shape['manifest'],
            'Unverified exact-byte terminal path')


def eligible(key):
    meta,_,deps,_ = task.material(key)
    sdk = task.SDK/(key+'.json')
    validate(key,meta,read(sdk))
    sample = representative(key)
    proof = POSITIVE/(sample+'.json')
    positive(sample,read(proof))
    deps.update(task.material(sample)[2])
    deps.update({str(f.relative_to(ROOT)):sha(f) for f in [sdk,proof]})
    return meta,deps
