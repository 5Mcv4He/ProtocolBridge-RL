"""Comparable RTL starts on frozen Phase IV contracts. Never inherit a grade."""
from dataclasses import asdict
from pathlib import Path
import re
import tempfile
import time

from research.phase_iv import boundary, burst_suite, page_path, page_revision, scan_suite
from research.phase_iv.audio_suite import v, require, fingerprint

FAMILIES = dict(scan=scan_suite, display=boundary, flash=page_path.a, memory=burst_suite)
ARMS = ('design', 'scaffold', 'single', 'compound')
GATE = Path('experiments/phase-iv5/matched.json')


def scaffold(domain, src):
    # Keep the transport path, remove one stateful consumer.
    patterns = {
        'scan': (r'    if \((?:done && op==3|host_we).*?(?=   end\n end\nendmodule)', '    // TODO live register updates\n'),
        'display': (r'bad<=flags; fresh<=.*?; seen<=old\|flags;', 'bad<=0; fresh<=0; // TODO report and track errors'),
        'flash': (r'      if\(wrong \|\| mismatch\).*?(?=     end\n    endcase)', '      // TODO publication policy\n'),
        'memory': (r'if\(rc\) begin snap<=image; valid<=tags;', 'if(rc) begin snap<=0; valid<=0; /* TODO read snapshot */'),
    }
    pattern, stub = patterns[domain]
    result, count = re.subn(pattern, stub, src, flags=re.S)
    require(count == 1, 'Scaffold does not match producer')
    return result


def items():
    for domain, lib in FAMILIES.items():
        for i, p in enumerate(lib.inventory().values()):
            check = page_path.Grader if domain == 'flash' else lib.check.Grader
            identity = check.identity() if domain == 'flash' else lib.check.identity()
            spec = page_revision.spec(p, 'design') if domain == 'flash' else p.spec('design')
            spec += '\nThe starting file may be incomplete or incorrect. You can rewrite the entire module.\n'
            src = {k: p.program(k) for k in lib.c.LEGAL}
            src.update(design=p.program('design'), scaffold=scaffold(domain, src[lib.c.LEGAL[0]]),
                       single=p.program(lib.c.FAULTS[i % (len(lib.c.FAULTS)-1)]),
                       compound=p.program(lib.c.FAULTS[-1]))
            require(len(set(src.values())) == 6, 'Aliased starting material')
            yield domain, p, check, v.api.digest(identity), spec, src


def controls(prefix):
    for domain, p, check, identity, spec, sources in items():
        grader = check(p, prefix)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = root/'target.sv'
            for k, source in sources.items():
                file.write_bytes(source.encode())
                for role in ('public', 'terminal', 'heldout'):
                    begin = time.monotonic()
                    result = grader.grade(file, root/(k+role), role)
                    obs = result.get('observation', {})
                    expected = 'counterexample' if k in ARMS else 'pass'
                    require(obs.get('status') == expected and result['reward'] == int(k not in ARMS)
                            and result['source_sha256'] == fingerprint(source),
                            f'{domain} {p.name} {k} {role} {result.get("category")}')
                    yield dict(task=p.name, domain=domain, origin=k, verifier=identity,
                               spec=fingerprint(spec), initial=fingerprint(source), role=role,
                               status=expected, seconds=round(time.monotonic()-begin, 6),
                               evidence=v.api.digest(result))


def catalog():
    bank = v.read(GATE)
    digest = v.sha(GATE)
    require(len(bank) == 576, 'Incomplete gate')
    for domain, p, check, identity, spec, sources in items():
        for k, source in sources.items():
            row = dict(task=p.name, kind=domain, origin=k, verifier=identity,
                       spec=fingerprint(spec), initial=fingerprint(source))
            for role in ('public', 'terminal', 'heldout'):
                z = bank.pop(0)
                require(z['role'] == role and z['domain'] == domain
                        and all(z[key] == row[key] for key in row if key != 'kind')
                        and z['status'] == ('counterexample' if k in ARMS else 'pass'),
                        'Stale control')
            if k in ARMS:
                yield dict(row, bank=digest, condition=v.api.digest(row)), spec, source, p, check


def panel(label, indices, repetitions, seed, tests=2, actions=10):
    from random import Random
    rng = Random(seed)
    blocks = {}
    for row, *_ in catalog():
        i = list(FAMILIES[row['kind']].inventory()).index(row['task'])
        if i in indices:
            blocks.setdefault((row['kind'], i), []).append(row)
    require(len(blocks) == len(indices)*len(FAMILIES), 'Incomplete selection')
    for repeat in range(repetitions):
        for key in rng.sample(sorted(blocks), len(blocks)):
            for row in rng.sample(blocks[key], len(ARMS)):
                yield dict(row, trial=f"{label}-{repeat}-{row['kind']}-{key[1]}-{row['origin']}",
                           feedback='category', arm=row['origin'],
                           limits=asdict(v.Limits(tests, False, actions=actions, requests=actions)))


def materialize(slot, root, prefix=None):
    for row, spec, src, p, check in catalog():
        if row.items() <= slot.items():
            require(slot['feedback'] == 'category' and slot['arm'] == row['origin'], 'Changed treatment')
            root.mkdir(parents=True, exist_ok=True)
            files = {}
            for name, text in [('spec.md', spec), ('target.sv', src)]:
                path = root/name
                if not path.exists():
                    path.write_bytes(text.encode())
                require(path.read_bytes() == text.encode(), 'Changed material')
                files[name] = path
            return dict(task_id=p.name, deliverable='target.sv'), files, check(p,prefix), check.replay
    raise ValueError('Unknown matched start')
