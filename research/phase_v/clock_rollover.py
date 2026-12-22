"""From a rejected stereo sample buffer to a repair and two stimulus objectives."""
from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require, freeze
from . import channel_change as gate, clock_wave as wave, clock_cross

TRIAL = 'clockv5-w1-007'
PARENT = 'f9f755d1506a5fa8bf7b58ddbf91afcf3e7182b68551d3f9e90d501e6128a6af'
BASE = '5beacb9cd27f5c123aec14e03a3f4431676bad80bc92cd10c868f1bb3b829ad0'
NAME = 'stereo_mailbox_direct_drop_clear_design_v1'
TASKS = ('repair', 'detect', 'separate')


def original(folder):
    path = folder/'clockv5-w1-002'/'records.jsonl'
    doc = wave.consume.single(d for d in wave.consume.authenticated(path, PARENT)
                              if d['slot']['trial']==TRIAL)
    require(doc['slot']['task']=='clock_'+NAME and doc['audit']['reward']==0
            and fingerprint(doc['submission'])==BASE, 'Changed counterexample')
    return doc


def fixes(text):
    old = 'count_q <= next_count;'
    require(fingerprint(text)==BASE and text.count(old)==1, 'Unrelated edit target')
    yield 'restart', text.replace(old, "count_q <= byte_done ? 4'd0 : next_count;")
    yield 'mask', text.replace(old, "count_q <= {1'b0, next_count[2:0]};")


def programs():
    # Alternate the first left byte and two distinct replacements. No backpressure.
    return product(range(1, 25), range(1, 10))


def byte(i):
    return (0x35, 0xCA, 0x69, 0x96)[i]


def pins(a, b):
    yield (1,0,0,0,0,0)
    for ws, n in enumerate((a,b)):
        for pos in range(n):
            bit = (byte(3 if ws else pos//8) >> (7-pos%8)) & 1
            yield (0,1,ws,bit,0,0)
    yield (0,0,0,0,0,0)


def expected(a, b, mode):
    """Predict the entire pin history by byte position, without a shift counter."""
    require(mode in ('good','skip','first'), 'Unknown hypothesis')
    ready = a>=8 and b>=8
    index = (a//8)-1
    if mode=='skip':
        index -= int(index%2==1)
    if mode=='first':
        index = 0
    for i in range(a+b+2):
        full = int(ready and i>a+8)
        yield (full,0,(byte(index)<<8 | byte(3)) if full else 0,int(ready and i==a+8))


def material(words, mode='good'):
    bank, device = gate.targets()[NAME]
    seq, outputs = [], []
    for a,b in words:
        seq.extend(pins(a,b))
        outputs.extend(expected(a,b,mode))
    if mode=='good':
        require(list(bank.engine.Grade(device).steps.predict(device,seq))==outputs, 'Oracle drift')
    return gate.sim.edge_audit.separate(gate.sim.pack(device,seq,outputs,1))


def signatures(a,b):
    return [list(expected(a,b,k)) for k in ('good','skip','first')]


def meets(kind,word):
    good, skip, first = signatures(*word)
    if kind=='detect':
        return good!=skip
    require(kind=='separate', 'Unknown objective')
    return good==skip and skip!=first


def judge(kind,raw):
    try:
        word = json.loads(raw) if len(raw)<=128 else None
    except (ValueError,UnicodeError):
        word = None
    if not (type(word) is list and len(word)==2 and all(type(x) is int for x in word)
            and tuple(word) in programs()):
        return dict(category='invalid_submission',reward=None)
    minimum = min(sum(x) for x in programs() if meets(kind,x))
    hit = meets(kind,word)
    category = 'no_witness' if not hit else 'pass' if sum(word)==minimum else 'nonminimal'
    return dict(category=category,reward=int(category=='pass'))


def start(folder,kind,out):
    doc = original(folder)
    spec = doc['initial']['spec.md']
    if kind=='repair':
        file, text = 'target.sv', doc['submission']
    else:
        file, text = 'stimulus.json', '[8,8]\n'
        # A different deliverable, not the original implementation instructions.
        spec = """Return only stimulus.json, a JSON array [L,R] with integer lengths.
After reset, drive L valid left bits (1..24), then R valid right bits (1..9),
then one idle sample. No take or clear. Left bytes 35 CA 69 hex in order.
Right byte 96 hex repeats. MSB first. Each complete left byte replaces the saved left.
At completion of a right byte publish a pair with the latest complete left if any.
A partial left does not count. Compare the entire output sequence including idle.
Receiver X retains only odd-numbered completed left bytes (1,3).
Receiver Y retains only the first complete left byte.
Minimize L+R subject to the following objective.\n"""
        spec += ('Detect X against the correct receiver.\n' if kind=='detect' else
                 'X must agree with the correct receiver while Y differs.\n')
    out.mkdir(parents=True)
    (out/'spec.md').write_bytes(spec.encode())
    (out/file).write_bytes(text.encode())
    return wave.sem.identity(spec,file,text,'stereo_mailbox','byte-boundary-v1',NAME,kind,[TRIAL])


def score(folder,kind,src,prefix):
    doc = original(folder)
    require(src.is_file() and not src.is_symlink(), 'Provide one regular candidate')
    if kind=='repair':
        bank = wave.clocked_entry.qualified(channels=True)
        return clock_cross.grade(bank,doc['slot'],src.read_bytes().decode(),prefix)
    return judge(kind,src.read_bytes())


def controls(folder):
    doc = original(folder)
    text = doc['submission']
    yield 'observed', text, 'skip'
    yield 'first', dict(fixes(text))['restart'].replace('left_q <= next_shift;',
                  'if (!have_left_q) left_q <= next_shift;'), 'first'
    for label,code in fixes(text):
        yield label,code,'good'
    bank,d = gate.targets()[NAME]
    for style in bank.engine.design.LEGAL:
        yield style,d.source(style),'good'


def examples(folder):
    # Against each matching independent oracle all 216 programs must pass.
    # Then discriminate the two faults with focused cross-checks.
    for key,code,kind in controls(folder):
        rtl = gate.sim.ports.strip_comments(code)
        for tag,words,mode in [('full',list(programs()),kind), ('detect',[(16,8)],'good'),
                               ('separate',[(24,8)],'good')]:
            mat = material(words,mode)
            defect = (tag=='detect' and kind!='good') or (tag=='separate' and kind=='first')
            if defect:
                good,skip,first = signatures(*words[0])
                def bits(event):
                    full,lost,pair,publish = event
                    return f'{full}{lost}{pair:016b}{publish}'
                expect = dict(status='counterexample', check='pins', index=mat[2]-1,
                              expected=bits(good[-1]), actual=bits((skip if kind=='skip' else first)[-1]))
            else:
                expect = dict(status='pass',observations=mat[2])
            info = dict(task=NAME, control=key+'-'+tag, source=fingerprint(rtl),
                        delivery=fingerprint(code), parent=TRIAL, vectors=fingerprint(mat[1]),
                        bench=fingerprint(mat[0]),length=mat[2],expect=expect)
            yield info,mat,rtl


def verify(info,result):
    require(gate.sim.observation(result)==info['expect'], 'Counter behavior mismatch')


def exercise(folder,prefix):
    for info,mat,rtl in examples(folder):
        result = gate.sim.challenge.simulate(prefix,mat,rtl)
        verify(info,result)
        yield info
    doc = original(folder)
    bank = wave.clocked_entry.qualified(channels=True)
    for tag,code,kind in controls(folder):
        r = clock_cross.grade(bank,doc['slot'],code,prefix)
        require(r['reward']==int(kind=='good'),'Unconfirmed full repair')
        yield dict(trial=TRIAL, control=tag, delivery=fingerprint(code), **r)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('start','score','check'))
    cli.add_argument('path',type=Path)
    cli.add_argument('--kind',choices=TASKS,default='repair')
    cli.add_argument('--folder',type=Path,default=wave.DATA/'sessions')
    cli.add_argument('--prefix',type=Path)
    a = cli.parse_args()
    if a.action=='start':
        print(json.dumps(start(a.folder,a.kind,a.path)))
    elif a.action=='score':
        print(json.dumps(score(a.folder,a.kind,a.path,a.prefix)))
    else:
        print(freeze(a.path, exercise(a.folder,a.prefix)))
