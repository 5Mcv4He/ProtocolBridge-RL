"""Replay the shared-build watchdog on the unchanged candidate and four controls."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_commit_reset import ROOT, TB, generate, read, require, sha

KEY = 'qwen-adfad62948271a4e4712-01'
CONTRACT = dict(task_id='a2p_bank_top_word_v1', base=0xfffffff0, size=16,
                transfer_bytes=[4], delivery='rtl_implementation')
# Exit the sequence before calling finish. A simulator may still execute
# statements in the same time slot, including the missing-read check.
BENCH = (TB.replace('ffffffd0', 'fffffff0')
         .replace('initial begin', 'initial begin begin : sequence_body')
         .replace('$finish;', 'disable sequence_body;')
         .replace('end\nalways @(posedge clk)', 'end $finish; end\nalways @(posedge clk)'))


REPEAT = KEY[:-2]+'02'


def original(record, key=KEY):
    last = record['trace'][-1]
    edits = [e['action']['content'] for e in record['trace']
             if e['executed'] and e['action']['tool']=='edit']
    require(key in (KEY,REPEAT) and edits and record['trial']==key and record['task']['task_id']==CONTRACT['task_id']
            and '[0xfffffff0, 0x100000000)' in record['initial']['spec.md']
            and record['reward'] is None and not record['submitted']
            and last['executed'] and last['action']['tool']=='test' and not last['observation_delivered']
            and last['observation']['category']==record['category']=='test_timeout'
            and sha256(edits[-1].encode()).hexdigest()==record['candidate']==last['observation']['source_sha256'],
            'Not the interrupted banked execution')
    return edits[-1]


def observation(log, expected):
    require([line[4:] for line in log.splitlines() if line.startswith('OBS ')]==[expected]
            and '$finish' in log and not any(s in log for s in ('%Fatal','%Error','Assertion failed')),
            'Missing, conflicting or failed observation')
    return expected


def replay(root, key=KEY):
    receipt = root/'interruptions'/(key+'.json')
    variants = dict(observed=original(read(receipt),key), delayed=generate.reference(CONTRACT),
                    registered=generate.reference(CONTRACT, True),
                    premature=generate.reference(CONTRACT, fault=3),
                    replayed_write=generate.reference(CONTRACT, fault=11))
    observations = {}
    for name, source in variants.items():
        expected = dict(observed='commit=1 retired=1 reads=1', premature='early',
                        replayed_write='unexpected_setup').get(name, 'commit=1 retired=0 reads=1')
        with TemporaryDirectory() as temp:
            (Path(temp)/'source.sv').write_text(source+BENCH)
            subprocess.run(['verilator','--binary','-j','2','-Wno-fatal','--top-module','tb','source.sv'],
                           cwd=temp,check=True,timeout=120,capture_output=True)
            waits = {}
            for delay in (1,4,7):
                log = subprocess.run(['obj_dir/Vtb',f'+waits={delay}'],cwd=temp,timeout=10,check=True,
                                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True).stdout
                waits[str(delay)] = observation(log,expected)
            observations[name] = dict(source=sha256(source.encode()).hexdigest(),waits=waits)
    return dict(interruption=sha(receipt), observations=observations,
                witness=sha256(BENCH.encode()).hexdigest(), model_starts=0, reward=None)


if __name__=='__main__':
    require(replay(ROOT)==read(ROOT/'banked-reset.json'),'Changed replay')
    if (ROOT/'banked-reset-repeat.json').exists():
        require(replay(ROOT,REPEAT)==read(ROOT/'banked-reset-repeat.json'),'Changed repeat')
    print('Five designs per session, three wait lengths, no replacement verdict')
