"""Challenge I2C delivery separately from reset, at every active data bit."""
from hashlib import sha256
from pathlib import Path
from task_families.i2c_sink_v1.isolated import controls
from verifier.i2c_sink import campaign
from research.phase_ii import i2c
from .coverage import require


def stuck(mode, lane, level):
    require(mode in ('byte', 'word') and 0 <= lane < (8 if mode == 'byte' else 16)
            and level in (0, 1), 'Invalid data lane')
    src = (Path('tasks')/f'i2c_sink_{mode}_v1/reference.sv').read_text()
    require(src.count('item_data<={') == 1 and src.count('item_data<=0;') == 1, 'Wrong template')
    op, mask = ('|', 1 << lane) if level else ('&', 65535 ^ (1 << lane))
    return src.replace('item_data<={', f"item_data<=16'h{mask:04x} {op} {{")


def cases():
    for task, mode in sorted(campaign.TASKS.items()):
        for kind, src in controls(mode).items():
            yield task, mode, kind, src, None
        for lane in range(8 if mode == 'byte' else 16):
            for level in (0, 1):
                yield task, mode, f'stuck_{lane}_{level}', stuck(mode, lane, level), (lane, level)


def industrial():
    for task, _, case, src, fault in cases():
        if fault in (None, (7, 0), (15, 1)):
            yield task+'-'+case, task, src, 0, None


def witness(mode, kind, fault):
    if kind == 'reset_only':
        return 'reset', 0, 0, 128
    for index, (_, _, due, value) in enumerate(i2c.schedule(mode == 'word')):
        if not due:
            continue
        if fault:
            lane, level = fault
            if (value >> lane) & 1 == level:
                continue
        else:
            lane = 7
        return 'payload', index, value, value ^ (1 << lane)
    raise ValueError('No sensitizing delivery')


def run(prefix):
    for task, mode, kind, src, fault in cases():
        require(campaign.source_policy(src) is None, 'Invalid mutant')
        expected = witness(mode, kind, fault)
        for phase in (1, 9):
            material = i2c.material(mode, phase)
            r = i2c.simulate(prefix, material, src)
            require(r['status'] == 'counterexample' and
                    (r['check'], r['index'], int(r['expected'], 16), int(r['actual'], 16)) == expected,
                    f'Missing or masked {task} {kind} {phase}')
            yield dict(task=task, case=kind, phase_ns=phase, source=sha256(src.encode()).hexdigest(),
                       bench=sha256(material[0].encode()).hexdigest(),
                       schedule=sha256(material[1].encode()).hexdigest(), **r)
