"""Replay the two tested edits on the same reset boundary, without rescoring."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_commit_reset import ROOT, TB, generate, read, require

TRIAL = 'qwen-bba900b00cf196f9480a-03'
TASK = dict(task_id='a2p_r1_word_offset_word_v1', base=0x1004, size=20,
            transfer_bytes=[4], delivery='rtl_implementation')
SOURCES = ('19cea40d109d1dafea02b4e2d8815f8b33147ac892ccf5bfb551d7f2c19791ef',
           '943d7fc6b72f48dcab0ec49915f3dc325151132c9f4ae21691da43b3e23529d1')
WAITS = (1, 4, 7)


def tested_edits(row):
    require(row['trial']==TRIAL and row['task']['task_id']==TASK['task_id']
            and '[0x00001004, 0x1018)' in row['initial']['spec.md']
            and row['candidate']==SOURCES[-1] and row['submitted'] is False
            and row['reward'] is None and row['category']=='test_timeout',
            'Interrupted condition mismatch')
    steps = [e for e in row['trace'] if e['executed'] and e['action']['tool']!='read']
    require([e['action']['tool'] for e in steps]==['edit','test','edit','test'],
            'Expected two separately tested edits')
    sources = []
    for i, category in enumerate(('transaction_functional_error', 'test_timeout')):
        edit, test = steps[2*i:2*i+2]
        text = edit['action']['content']
        require(sha256(text.encode()).hexdigest()==SOURCES[i]==edit['observation']['source_sha256']
                ==test['observation']['source_sha256'] and test['observation']['category']==category
                and test['observation_delivered']==(i==0), 'Unmatched source or feedback')
        sources.append(text)
    return sources


def run(root, compiler, runtime):
    first, second = tested_edits(read(root/'interruptions'/(TRIAL+'.json')))
    require(TB.count('ffffffd0')==1, 'Unexpected reset probe')
    bench = TB.replace('ffffffd0','00001004')
    designs = dict(first=first, second=second, delayed=generate.reference(TASK),
                   registered=generate.reference(TASK,True), early=generate.reference(TASK,fault=3),
                   replayed=generate.reference(TASK,fault=11))
    results = {}
    for role, rtl in designs.items():
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/'source.sv'
            src.write_text(rtl+bench)
            subprocess.run([*compiler,'-g2012','-s','tb','-o','sim',src.name],cwd=tmp,
                           capture_output=True,check=True,timeout=15)
            outcomes = []
            for wait in WAITS:
                log = subprocess.check_output([*runtime,'sim',f'+waits={wait}'],cwd=tmp,
                                              text=True,timeout=10)
                result, = [line[4:] for line in log.splitlines() if line.startswith('OBS ')]
                expected = {'second':'commit=1 retired=1 reads=1', 'early':'early',
                            'replayed':'unexpected_setup'}.get(role,'commit=1 retired=0 reads=1')
                require(result==expected, f'Unexpected observation for {role} wait={wait}')
                outcomes.append(result)
            results[role] = dict(source=sha256(rtl.encode()).hexdigest(), waits=outcomes)
    return dict(model_starts=0, trial=TRIAL, witness=sha256(bench.encode()).hexdigest(),
                reward=None, results=results)


if __name__=='__main__':
    require(run(ROOT,['iverilog'],['vvp'])==read(ROOT/'retirement-change.json'), 'Replay changed')
    print('Two real edits and four controls, three wait lengths, no terminal verdict')
