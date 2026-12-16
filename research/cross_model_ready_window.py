"""Does the interrupted AHB handshake converge on both sides of the aperture?"""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_ready import ROOT, BENCH, read, require, sha, result

KEY = 'qwen-f9e9cfb8704ba03abe8e-01'
SOURCE = '2e0275b97c7c01da78e6261ce9fbb4368a0ba880199c5de7469b9fe7d5a3d7c1'
BASE = 0xffffffd0
ADDR = (0, BASE-4, BASE, BASE+4, 0xfffffffc)


def variants(record):
    action, = [r for r in record['trace'] if r['executed'] and r['action']['tool']=='edit']
    source = action['action']['content']
    require(record['trial']==KEY and record['category']=='infrastructure_timeout'
            and record['reward'] is None and not record['submitted']
            and record['task']['task_id']=='a2p_r2_short_top_lanes_v1'
            and record['candidate']==SOURCE==sha256(source.encode()).hexdigest()
            and record['trace'][-1]['observation']['source_sha256']==SOURCE
            and '[0xffffffd0, 0x100000000)' in record['initial']['spec.md'],
            'Wrong interruption')
    change = "if (accept && !bad_req) hreadyout = 1'b0;"
    require(source.count(change)==1,'Handshake changed')
    return dict(observed=source, control=source.replace(change,change.replace("1'b0","1'b1")))


def validate(probes, original):
    require(tuple(r['address'] for r in probes)==ADDR,'Missing address')
    for row in probes:
        loop = original and row['address']>=BASE
        require(row['idle']=='01' and row['forced']==(['01','10'] if loop else ['01','11'])
                and row['active'] in (('oscillating','timeout') if loop else ('11',)),
                'Control or handshake did not match the proposed boundary')


def run(root,compiler,runtime):
    source = root/'interruptions'/(KEY+'.json')
    records = {}
    for name, text in variants(read(source)).items():
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'proposal.sv'
            f.write_text(text)
            subprocess.run([*compiler,'-g2012','-s','ready_probe','-o','sim',BENCH.resolve(),f],
                           cwd=tmp,check=True,capture_output=True,timeout=15)
            probes = []
            for addr in ADDR:
                def measure(mode):
                    return result(mode,lambda:subprocess.run(
                        [*runtime,'sim',f'+addr={addr:x}',f'+mode={mode}'],
                        cwd=tmp,capture_output=True,text=True,timeout=2,check=True))
                probes.append(dict(address=addr,forced=[measure(0),measure(1)],
                                   idle=measure(3),active=measure(2)))
            validate(probes,name=='observed')
            records[name]=dict(source=sha(f),probes=probes)
    return dict(interruption=sha(source),bench=sha(BENCH),records=records,
                new_model_calls=0,changes_to_rewards=0)


if __name__=='__main__':
    require(run(ROOT,['iverilog'],['vvp'])==read(ROOT/'window-ready.json'),'Changed probe')
    print('Two designs, five addresses, four modes, no new reward')
