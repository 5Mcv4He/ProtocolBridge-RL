"""Prove a next-state cut for every simulated priority hit, not just sampled stimuli."""
from pathlib import Path
import re
import gzip
import json
from tempfile import TemporaryDirectory
from .priority import CIRCUITS,solution,allowed
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import require,pin
from research.phase_vi.cones import yosys

WIDTH={'dma':8,'mail':1,'lock':2,'adc':4,'retry':3,'serializer':8}


def miter(circuit,line,winner):
    # Lift each state register to a free primary input. Do not constrain
    # combinational enables independently when they depend on actual data.
    require(allowed(line,circuit.field[0],circuit.rtl('')),'Forbidden patch')
    prefix=circuit.body.split('/*UPDATE*/')[0]
    inputs=['input wire [15:0] d','input wire rst','input wire clk']
    def lift(m):
        for name in m[2].split(','):
            inputs.append('input wire '+(m[1] or '')+' '+name.strip())
        return ''
    prefix=re.sub(r'^reg\s+(\[\d+:0\])?\s*([^;]+);',lift,prefix,flags=re.M)
    require('reg ' not in prefix and len(inputs)>3,'Unlifted state')
    golden=solution(circuit.field,winner,True).replace('assign '+circuit.field[0]+' =','assign golden =')
    width=WIDTH[circuit.name]
    return ('module cut('+','.join(inputs)+',output wire mismatch);\n'+prefix+
        f'wire [{width-1}:0] golden;\n{golden}\n{line}\nassign mismatch=|('+
        circuit.field[0]+' ^ golden);\nendmodule\n')


def audit(runs,active=False):
    circuits={c.name:c for c in CIRCUITS}
    units={}
    for run in runs:
        for e,z in zip(run['result']['rows'],run['grade']['rows'],strict=True):
            if z['category'] not in ('pass','opposite','other'):
                continue
            name,mode,win,order=e['id'].split('/')
            line=e['text'].strip()
            body=miter(circuits[name],line,int(win))
            rec=units.setdefault(body,dict(miter=pin(body),circuit=name,winner=int(win),line=pin(line),
              passed=z['passed'],predictions=[]))
            require(rec['passed']==z['passed'],'Contradictory grade')
            rec['predictions'].append([run['run'],e['id']])
    with TemporaryDirectory() as folder:
        steps=[]
        assumption='-set rst 0' if active else ''
        for i,body in enumerate(units):
            (Path(folder)/f'cut{i}.sv').write_text(body)
            steps.append(f'read_verilog -sv cut{i}.sv; hierarchy -check -top cut; proc; opt; check -assert; '
                         f'sat {assumption} -prove mismatch 0 -show-inputs; design -reset')
        rc,log,secs=yosys(folder,'; '.join(steps))
        if rc:
            raise ValueError(log[-250:])
        solutions=re.findall(r'SAT proof finished - (?:no )?model found: (SUCCESS|FAIL)!',log)
        require(len(solutions)==len(units),'Missing SAT check')
    for rec,verdict in zip(units.values(),solutions,strict=True):
        rec['equivalent']=verdict=='SUCCESS'
    return dict(records=list(units.values()),seconds=secs,log=pin(log))


if __name__=='__main__':
    trials=list(map(json.loads,gzip.open(REPORT/'prio.ndjson.gz')))
    import sys
    live='--active' in sys.argv
    results=audit(trials,live)
    from collections import Counter
    print(Counter((r['passed'],r['equivalent']) for r in results['records']),results['seconds'])
    save(REPORT/('live.ndjson.gz' if live else 'cuts.ndjson.gz'),[results])
