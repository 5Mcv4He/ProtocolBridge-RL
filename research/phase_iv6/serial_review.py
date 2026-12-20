"""Audit W1 serial rechecks against original submissions, traffic and independent pin monitors."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from research.phase_ii import i2c, swd
from research.phase_iii.lineage import PRIOR, consumer
from verifier.i2c_sink import campaign as sink
from verifier.swd_read import campaign as debug
from . import serial_bits
from .coverage import ROOT, read, require, digest

PIN = '89c3252022d74f9d4595c9e5adb64649cd6cbb225ef8098873cee6361db9d735'
BITS = 'b24972bb3d4c3e7e4a4c58828a2c1cb57575f1047a82d39be7c2ca875ba078e4'
REASONS = {
    'late_release': 'return turnaround driven', 'parity_inverted': 'data parity',
    'live_data': 'read payload', 'repeat_needs_reset': 'ACK or output ownership',
    'data_bit_loss': 'reset outputs', 'ack_too_early': 'ack hold window',
    'valid_stuck': 'valid wider than one clock', 'wrong_address': 'missing physical ACK',
    'partial_word_crosses_stop': 'early or extra delivery', 'reset_only': 'reset outputs',
    'payload_only': 'item identity or order', 'stuck_7_0': 'item identity or order',
    'stuck_15_1': 'item identity or order'
}


def inputs(combined):
    for task in [debug.TASK, *sorted(sink.TASKS)]:
        if task == debug.TASK:
            errors = ('late_release','parity_inverted','live_data','repeat_needs_reset')
        else:
            errors = ('data_bit_loss','ack_too_early','valid_stuck',
                      'partial_word_crosses_stop' if 'word' in task else 'wrong_address')
        for case in ('reference', 'alternate', *errors):
            legal = case in ('reference', 'alternate')
            folder = Path('tasks')/task if legal else Path('tasks')/task/'controls'
            yield task+'-'+case, task, (folder/(case+'.sv')).read_text(), int(legal), None
    for t, r in consumer.load(combined, PRIOR):
        task = t['task']
        if (task == debug.TASK or task.replace('completion','sink') in sink.TASKS
                ) and r['cohort'] == 'primary' and r['submitted']:
            require(sha256(r['submission'].encode()).hexdigest() == r['source'], 'Changed submission')
            yield r['trial'], task, r['submission'], r['reward'], r['category']
    yield from serial_bits.industrial()


def binding(task):
    if task == debug.TASK:
        rows, activity = debug.corpus('terminal')
        data = str(len(rows))+'\n'+''.join('%d %08x %08x\n' % row for row in rows)
        return debug, data, activity
    mode = sink.TASKS[task.replace('completion','sink')]
    frames = sink.corpus(mode,'terminal')
    return sink, sink.encode(mode, frames), dict(frames=8, bytes=51, acks=59, odd_frames=5,
                                                items=51 if mode == 'byte' else 23)


def observe(task, src, prefix):
    gate, _, _ = binding(task)
    require(gate.source_policy(src) is None, 'Ineligible source')
    for phase in (1,9):
        material = swd.material(phase) if gate == debug else i2c.material(task.split('_')[2], phase)
        result = i2c.simulate(prefix, material, src)
        yield dict(phase_ns=phase, bench=sha256(material[0].encode()).hexdigest(),
                   schedule=sha256(material[1].encode()).hexdigest(), **result)


def check(row, case):
    key, task, src, reward, original = case
    gate, data, activity = binding(task)
    r = row['industrial']
    require((row['case'], r['task'], row['original'], r['reward']) == (key, task, original, reward)
            and r['source'] == sha256(src.encode()).hexdigest()
            and r['inputs'] == sha256(data.encode()).hexdigest() and r['grader'] == digest(gate.__file__)
            and r['verifier'] == digest(Path(gate.__file__).with_name('tb.sv'))
            and r['compile_exit'] == r['simulation_exit'] == 0, 'Wrong attachment or incomplete run')
    require(r['category'] in ('pass','protocol_timing_error','transaction_mismatch')
            and (r['category'] == 'pass') == bool(reward), 'Unexpected classification')
    if original:
        require(original == r['category'], 'Changed historical outcome')
    if reward:
        require(r['activity'] == activity and not r.get('first_failure'), 'Incomplete pin evidence')
    elif not original:
        name = key.removeprefix(task+'-')
        require(r['first_failure'] == REASONS[name], 'Unexpected or masked detection')
    require([x['phase_ns'] for x in row['open']] == [1,9], 'Missing phase')
    for result in row['open']:
        if reward:
            require(result['status'] == 'pass', 'Missing open pass')
        else:
            require(result['status'] == 'counterexample' and result['actual'] != result['expected'],
                    'Missing open witness')


def compare(old, new):
    def stable(row):
        return {k:v for k,v in row.items() if k not in ('compile_s','simulation_s')}
    require(stable(old) == stable(new), 'Changed independent observation')


def replay(combined, prefix=None):
    path, bits = ROOT/'serial.jsonl', ROOT/'serial-bits.jsonl'
    require(digest(path) == PIN and digest(bits) == BITS, 'Changed serial evidence')
    rows = list(read(path))
    require(len(rows) == len({r['case'] for r in rows}) == 53, 'Incomplete recheck')
    for row, case in zip(rows, inputs(combined), strict=True):
        check(row, case)
        for old, new in zip(row['open'], observe(case[1],case[2],prefix), strict=True):
            compare(old,new)
    for old, new in zip(read(bits), serial_bits.run(prefix), strict=True):
        compare(old,new)
    return Counter(r['original'] for r in rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('combined', type=Path)
    p.add_argument('--prefix', type=Path)
    args = p.parse_args()
    print(replay(args.combined, args.prefix))
