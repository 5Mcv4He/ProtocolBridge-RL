"""Single-target AHB consumers with ordered ANSI ports.

Keep both original functional receipt validators and the native v5 transaction
sequence. Only the candidate precheck changes. Mechanism calls never grant
model access; the latter requires a pinned release in task_pool_v13.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

from environment import ahb_admission_v1 as layered, ahb_banked_admission_v1 as banked
from environment import material_consumer_qualification_v5 as qualification
from environment.ahb_backend_v1 import ROOT, Backend, read, sha
from environment.ahb_semantic_v2 import SemanticBackend, PROFILE
from environment.native_tools import run_material_v5 as native
from verification_components.ahb_source_v2 import source_policy, lexical_policy

DOMAINS = {'ahb_to_apb_v1': layered, 'ahb_to_apb_banked_v1': banked}
RUNNER = 'environment.ahb_consumer_v3'


def validate_instance(domain, path, config):
    """Reuse only fully replayed controls for the unchanged finite contract."""
    if domain not in DOMAINS:
        raise ValueError('Wrong AHB admission profile')
    a = DOMAINS[domain].validate(path, config)
    package = Path(a['package'])
    if sha(package/'manifest.json') != a['package_manifest_sha256']:
        raise ValueError('Changed AHB material')
    controls = sorted((package/'controls').glob('*.sv'))
    if not controls or any(source_policy(p.read_text()) for p in controls + [package/'workspace/bridge.sv']):
        raise ValueError('Control or starter outside semantic profile')
    return dict(a, runtime=a.get('runtime', a.get('runtime_qualification')))


def backend(*args):
    return SemanticBackend(Backend(*args))


def load(domain):
    if domain not in DOMAINS:
        raise ValueError('Unsupported AHB domain')
    sources = layered.RECEIPT_SOURCES if DOMAINS[domain] is layered else banked.GATE_SOURCES
    return SimpleNamespace(
        Backend=backend, validate=lambda path, config: validate_instance(domain, path, config),
        sources=list(sources) + PROFILE + ['environment/ahb_consumer_v3.py',
                                          'environment/material_consumer_qualification_v5.py'])


def _profile(module):
    # Separate module namespaces keep frozen v5 callers (including concurrent
    # audits) on their original dispatch. No plan can choose code to import.
    spec = spec_from_file_location(module.__name__ + '_ansi', module.__file__)
    adapter = module_from_spec(spec)
    spec.loader.exec_module(adapter)
    adapter.load = load
    return adapter


_runtime = _profile(native)
required_sources = _runtime.required_sources
_proof = _profile(qualification)
_proof.required_sources = required_sources
_proof.unchanged = _runtime.unchanged


def regroup(package, header, control):
    if control not in ('reference_direct', 'address_identity'):
        raise ValueError('Unqualified control')
    original = (Path(package)/'controls'/(control+'.sv')).read_text()
    text = header.split(');', 1)[0] + ');' + original.split(');', 1)[1]
    if lexical_policy(text) != 'fixed_interface' or source_policy(text) is not None:
        raise ValueError('Challenge must distinguish the two source policies')
    return text


def qualify(planfile, episode, out):
    plan = read(planfile)
    if plan['runner'] != RUNNER or plan['mode'] != 'mechanism':
        raise ValueError('Expected zero-model qualification')
    return _proof.qualify(planfile, episode, out)


def verify(path, config, domain):
    """Require both the complete file inventory and the exact three grades."""
    path = Path(path).resolve()
    receipt = _proof.validate(path, config, domain)
    episode = path.parent/'episode'
    planfile = path.parent/'plan.json'
    plan = read(planfile)
    files = {str(p) for p in episode.rglob('*') if p.is_file()
             and '__pycache__' not in p.parts and 'build' not in p.parts}
    if (set(receipt['evidence_files']) != files | {str(planfile)}
            or not _runtime.unchanged(plan) or plan['mode'] != 'mechanism'
            or plan['domain'] != domain or plan['runner'] != RUNNER or read(episode/'freeze.json') != plan
            or receipt['actual_sdk_calls'] != 6 or receipt['model_inference_requests'] != 0):
        raise ValueError('Incomplete SDK evidence')
    submitted = sha(episode/'session/submission/bridge.sv')
    expected = []
    for role, sub in [('public','session/public-04'), ('terminal','session/terminal'),
                      ('heldout','reserved-evaluation')]:
        file = episode/sub/'result.json'
        grade = read(file)
        if (grade['evaluation_role'] != role or grade['reward'] != 1 or grade['source_sha256'] != submitted
                or grade['verification_complete'] is not True or len(grade['runs']) != 5
                or sha(file.parent/'evidence.tgz') != grade['evidence_sha256']):
            raise ValueError('Incomplete or unrelated independent grade')
        expected.append(dict(role=role, reward=1, result_sha256=sha(file), source_sha256=submitted))
    if receipt['actual_independent_grades'] != expected:
        raise ValueError('Qualification grade mismatch')
    return receipt


def run(planfile, trial_id, out, sudo_password=None):
    plan = read(planfile)
    if plan.get('runner') != RUNNER:
        raise ValueError('Unexpected consumer')
    if plan['mode'] == 'model':
        from environment.task_pool_v13 import authorize
        authorize(plan)
    return _runtime.run(planfile, trial_id, out, sudo_password)
