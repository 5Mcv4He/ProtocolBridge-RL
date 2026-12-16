"""Observe the change between two real proposals on the same reset boundary."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_commit_reset import ROOT, TB, generate, read, require, sha

KEY = 'qwen-5b2e2d1a34143d29cebf-02'
CONTRACT = dict(task_id='a2p_r1_zero_small_word_v1', base=0, size=16,
                transfer_bytes=[4], delivery='rtl_implementation')
BENCH = TB.replace('ffffffd0','00000000').replace(
    'if(rst_n && after_reset && psel && pwrite)reissued=1;',
    """if(rst_n && after_reset && psel && pwrite)reissued=1;
 if(rst_n && !after_reset && psel && !penable && pwrite)
   $display("SETUP %08x",pwdata);""")


def proposals(row):
    require(row['trial']==KEY and row['task']['task_id']==CONTRACT['task_id']
            and '[0x00000000, 0x10)' in row['initial']['spec.md']
            and row['reward'] is None and not row['submitted'] and row['category']=='test_timeout',
            'Changed interruption')
    events = [e for e in row['trace'] if e['executed'] and e['action']['tool'] in ('edit','test')]
    require([e['action']['tool'] for e in events]==['edit','test']*2,'Missing proposal')
    designs = {}
    for i,(label,category) in enumerate([('first','transaction_functional_error'),('second','test_timeout')]):
        edit,test = events[2*i:2*i+2]
        src = edit['action']['content']
        h = sha256(src.encode()).hexdigest()
        require(test['observation_delivered']==(i==0) and test['observation']['category']==category
                and test['observation']['source_sha256']==h==row['public'][f'public-0{4+2*i}']['source_sha256']
                and (i==0 or row['candidate']==h), 'Wrong feedback or version')
        designs[label] = src
    return designs


def replay(root, compiler, runtime):
    receipt = root/'interruptions'/(KEY+'.json')
    designs = proposals(read(receipt))
    designs.update(delayed=generate.reference(CONTRACT), registered=generate.reference(CONTRACT,True),
                   premature=generate.reference(CONTRACT,fault=3), replayed_write=generate.reference(CONTRACT,fault=11))
    results = {}
    for name,src in designs.items():
        with TemporaryDirectory() as d:
            file = Path(d)/'source.sv'
            file.write_text(src+BENCH)
            subprocess.run([*compiler,'-g2012','-s','tb','-o','sim',file],cwd=d,check=True,
                           timeout=15,capture_output=True)
            runs = {}
            for waits in (1,4,7):
                log = subprocess.check_output([*runtime,'sim',f'+waits={waits}'],cwd=d,text=True,timeout=10)
                events = [line for line in log.splitlines() if line.startswith(('SETUP ','OBS '))]
                want = {'first':'commit=1 retired=1 reads=1','second':'commit=1 retired=1 reads=1',
                        'premature':'early','replayed_write':'unexpected_setup'}.get(name,'commit=1 retired=0 reads=1')
                require(events==['SETUP '+('00000000' if name=='first' else 'ac743a1f'),'OBS '+want],
                        f'Changed pin behavior {name} {waits} {events}')
                runs[str(waits)] = events
            results[name] = dict(source=sha256(src.encode()).hexdigest(),waits=runs)
    return dict(interruption=sha(receipt),observations=results,producer=sha(__file__),
                witness=sha256(BENCH.encode()).hexdigest(),model_starts=0,reward=None)


if __name__=='__main__':
    require(replay(ROOT,['iverilog'],['vvp'])==read(ROOT/'reset-progress.json'),'Changed replay')
