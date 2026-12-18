"""Supplementary reset and ownership guard for word apertures. No admission or reward."""
import argparse
import json
from pathlib import Path

from task_families.router_aperture import RULE, windows
from task_families.router_v2.generate import verify
from . import aperture
from .audit import fingerprint, require
from .challenge import simulate

LEGAL = ('reference', 'reference_fallthrough')
# First observable deviation under this driver, checked on all three word maps.
FAULTS = {
    'bad_address_alias': 'unowned', 'bad_base_mask': 'offset',
    'bad_broadcast': 'target', 'bad_independent_handshake': 'w_wait',
    'bad_local_bit12': 'offset', 'bad_miss_okay': 'response',
    'bad_miss_read_data': 'read', 'bad_miss_side_effect': 'unowned',
    'bad_reset_half': 'cancelled_aw', 'bad_strobe_loss': 'lanes',
    'bad_wrong_error_mux': 'response', 'bad_wrong_local_address': 'offset',
    'bad_wrong_read_mux': 'read', 'bad_wrong_read_response': 'owner',
    'bad_wrong_ready': 'early', 'bad_wrong_target': 'target',
    'bad_wrong_write_response': 'owner',
}


def check_control(name, result, count):
    if name in LEGAL:
        require(result['status'] == 'pass' and result['observations'] == count,
                'Missing legal activity')
    else:
        require(name in FAULTS and result['status'] == 'counterexample'
                and result['check'] == FAULTS[name] and 0 <= result['index'] < count
                and result['actual'] != result['expected'], 'Missing functional witness')



def material(table):
    bench, vectors, count = aperture.material(table, 'toggle')
    setup = Path(__file__).with_suffix('.sv').read_text()
    anchor = ' for(i=0;i<N;i=i+1) begin'
    require(bench.count(anchor) == setup.count('FIRST_MAPPED') == 1, 'Driver drift')
    setup = setup.replace('FIRST_MAPPED', f"32'h{table[0][0]:08x}")
    return bench.replace(anchor, setup + anchor), vectors, count


def package(root):
    m = verify(root)
    task = m['task_id']
    text = (root/'tasks'/task/'spec.md').read_text()
    require(m.get('spec_revision') == 'word-ends-v1' and RULE in text and
            m['family'] == 'x2p_three_target_router_v5' and
            m['files'][f'tasks/{task}/spec.md'] == fingerprint(text), 'Not a revised word package')
    table = windows(text)
    require(table == [(a,a+n-1) for a,n in m['parameters']['windows']], 'Map drift')
    return task, fingerprint(text), material(table), m['files']


def cases(root, candidate=None):
    task, spec, drive, files = package(root)
    if candidate is None:
        fixtures = sorted((root/'fixtures/task002').glob('*.sv'))
        require({p.stem for p in fixtures} == {*LEGAL, *FAULTS},
                'Incomplete reset controls')
    else:
        fixtures = [candidate]
    for path in fixtures:
        text = path.read_text()
        if candidate is None:
            require(files[str(path.relative_to(root))] == fingerprint(text), 'Changed fixture')
        aperture.check(text)
        yield dict(task=task, spec=spec, case=path.stem if candidate is None else 'candidate',
                   source=fingerprint(text), bench=fingerprint(drive[0]),
                   vectors=fingerprint(drive[1])), text, drive


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('package', type=Path)
    p.add_argument('--candidate', type=Path)
    p.add_argument('--prefix', type=Path)
    args = p.parse_args()
    for identity, text, drive in cases(args.package, args.candidate):
        result = simulate(args.prefix, drive, text)
        print(json.dumps(dict(identity, **result), sort_keys=True), flush=True)
        require(result['status'] in ('pass','counterexample'), 'No functional conclusion')
        if args.candidate is None:
            check_control(identity['case'], result, drive[2])


if __name__ == '__main__':
    main()
