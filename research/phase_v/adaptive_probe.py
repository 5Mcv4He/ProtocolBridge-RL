"""Ablate lot composition, not device knowledge. Operator experiments only."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import require, freeze
from . import diagnostic, public_probe
from .adaptive_entry import gate


def uniform(c):
    # The solver gets the entire hardware model and fault list, but no lot
    # counts. Resolve ties without knowing which condition will be scored.
    tables = gate.design.frontier(c)
    return gate.encode(tables[min(tables, key=lambda lengths: (sum(lengths), lengths))])


def measure(prefix):
    registry = diagnostic.register(adaptive=True)
    by_id = {(e[3].name, e[2]['origin']): e for e in registry.values()}
    require(len(by_id) == len(registry), 'Duplicate task and origin')
    for a, b in gate.design.pairs():
        if (a.name, 'blank') not in by_id:
            continue
        default = uniform(a.base)
        candidates = sorted([gate.encode(gate.witness(p)) for p in (a, b)], key=public_probe.pin)
        for origin in gate.design.STARTS:
            pair = [by_id.pop((p.name, origin)) for p in (a, b)]
            require(pair[0][2]['initial'] == pair[1][2]['initial'], 'Different starting bytes')
            for entry in pair:
                with TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    path = root/'policy.json'
                    path.write_bytes(default.encode())
                    score = diagnostic.grade_file(entry, path, prefix)
                    require(score['terminal'] == score['heldout'] and
                            score['terminal']['reward'] in (0, 1), 'Control not scored')
                    result = public_probe.probe(entry, candidates, root/'session', prefix)
                    require(result['reward'] == result['heldout'] == 1 and
                            sum(s == 'PASS' for s, _ in result['feedback']) == 1,
                            'Wrong selection or public/terminal disagreement')
                    yield dict(result, task=entry[3].name, parent=a.base.name, start=origin,
                               uniform_source=score['source'], uniform=score['terminal']['reward'],
                               candidates=list(map(public_probe.pin, candidates)))
    require(not by_id, 'Missing study arm')


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out', type=Path)
    cli.add_argument('--prefix', type=Path, required=True)
    args = cli.parse_args()
    print(freeze(args.out, measure(args.prefix)))
