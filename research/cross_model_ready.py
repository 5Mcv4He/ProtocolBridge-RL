"""Offline fixed-point check of an address phase. Never converts an interrupted trial into a reward."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_checkpoint import HOME, read, sha, require

ROOT = HOME/'paired-study'
BENCH = Path(__file__).with_suffix('.sv')
OUT = ROOT/'ready-probe.json'
ORIGINS = {
    'qwen-001512a49acf7c78ea96-01': (0xffff0000, 2,
        'b37178c6de13cb16f54cdac30050264d60b615b5997e01274488b6118cbeba6a'),
    'qwen-3a47e18c3b90bcc74b1a-01': (0x1ffc, 1,
        '3cbe9c3000033ae0f752a2d96388c54cbb15d6b8fa8522f3392d7b05aa386010'),
}


def variants(key):
    data = read(ROOT/'interruptions'/(key+'.json'))
    addr, changes, digest = ORIGINS[key]
    edits = [e for e in data['trace'] if e['executed'] and e['action']['tool']=='edit']
    edit, = edits
    source = edit['action']['content']
    require(data['trial']==key and data['reward'] is None and not data['submitted']
            and digest==sha256(source.encode()).hexdigest()==data['candidate']==edit['observation']['source_sha256'],
            'Not the exact interrupted candidate')
    require(source.count('wire accept = hsel && htrans[1] && hreadyout;')==1, 'Unrecognized handshake')
    start = source.rindex('IDLE: begin') if changes==1 else source.index('IDLE: begin')
    end = source.index('SETUP: begin',start)
    idle = source[start:end]
    require(idle.count("hreadyout = 1'b0;")==changes,'Unrecognized IDLE path')
    yield 'observed',source
    yield 'local_control',source[:start]+idle.replace("hreadyout = 1'b0;","hreadyout = 1'b1;")+source[end:]


def result(mode, run):
    try:
        process = run()
    except subprocess.TimeoutExpired:
        require(mode==2, 'Control did not settle')
        return 'timeout'
    lines = [s.split() for s in process.stdout.splitlines() if s.startswith(('SETTLED ','LOOP '))]
    row, = lines
    if row==['LOOP','20','64']:
        require(mode==2,'Unexpected oscillation')
        return 'oscillating'
    require(row[:2]==['SETTLED','24'] and len(row)==4 and set(row[2:])<={'0','1'},'Unknown pin value')
    return ''.join(row[2:])


def simulate(compiler,runtime):
    records = {}
    for key,(addr,_,_) in ORIGINS.items():
        records[key] = {}
        for label,source in variants(key):
            with TemporaryDirectory() as tmp:
                candidate = Path(tmp)/'candidate.sv'
                candidate.write_text(source)
                subprocess.run([*compiler,'-g2012','-s','ready_probe','-o','sim',BENCH.resolve(),candidate],
                               cwd=tmp,capture_output=True,timeout=10,check=True)
                rows = []
                for address in (addr,0):
                    def measure(mode):
                        return result(mode,lambda:subprocess.run(
                            [*runtime,'sim',f'+addr={address:x}',f'+mode={mode}'],
                            cwd=tmp,capture_output=True,text=True,timeout=1,check=True))
                    pins = [measure(i) for i in (0,1)]
                    rows.append(dict(address=address,forced=pins,
                                     fixed_points=[i for i,v in enumerate(pins) if v[0]==v[1]],
                                     idle=measure(3),active=measure(2)))
                records[key][label]=dict(source=sha(candidate),probes=rows)
    return dict(schema='ahb-accept-feedback-v1',bench=sha(BENCH),checker=sha(__file__),
                cases=records,new_model_calls=0,changes_to_rewards=0)


def verify(report):
    require(report['checker']==sha(__file__) and report['bench']==sha(BENCH)
            and set(report['cases'])==set(ORIGINS) and report['changes_to_rewards']==report['new_model_calls']==0,
            'Changed scope')
    for key,data in report['cases'].items():
        require(set(data)=={'observed','local_control'}, 'Incomplete controls')
        for name,source in variants(key):
            record=data[name]
            require(record['source']==sha256(source.encode()).hexdigest()
                    and [r['address'] for r in record['probes']]==[ORIGINS[key][0],0], 'Changed stimulus')
            for r in record['probes']:
                observed = name=='observed'
                require(r['idle']=='01' and r['forced']==(['01','10'] if observed else ['01','11'])
                        and r['fixed_points']==([] if observed else [1])
                        and r['active'] in (('oscillating','timeout') if observed else ('11',)),
                        'Expected transfer or control absent')
    return dict(compiles=4,runs=32,interrupted_sources=2)


if __name__=='__main__':
    import sys
    data=read(OUT)
    if '--simulate' in sys.argv:
        print(verify(simulate(['iverilog'],['vvp'])))
    print(verify(data))
