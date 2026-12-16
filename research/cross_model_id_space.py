"""Enumerate every allowed single-ID edit on a real FIFO failure and compare actual search."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research import cross_model_fifo_edit as fifo
from research.cross_model_v1 import exchange
from research.cross_model_checkpoint import require, read, sha

KEY = '3a9f1c06b0e69c82935c-01'
OUT = fifo.ROOT/'id-search.json'


def records():
    rows = {}
    for provider in ('deepseek','qwen'):
        f = fifo.ROOT/'training'/f'{provider}-{KEY}.json'
        row = read(f)
        info = exchange.analyze(row)
        require(info['task']=='repair_id_fifo_checker_d5_v1' and info['trial']==f.stem
                and info['provider']==provider and info['reward'] in (0,1), 'Not the paired repair')
        rows[provider] = row
    data = rows['deepseek']['initial']
    require(data==rows['qwen']['initial'], 'Unmatched start')
    return rows,json.loads(data['tests.json'])


def variants(start):
    require(len(start)==13 and all(len(r)==3 for r in start),'Different task')
    yield (), start
    for i,row in enumerate(start):
        for j in (1,2):
            for val in range(256):
                if row[j]==val:
                    continue
                new=[v[:] for v in start]
                new[i][j]=val
                yield (i,j,val),new


def hardware(start,compiler,runtime):
    # Independent reset before every 13-row candidate. Emit all six registered error pins.
    tb=fifo.bench.render(fifo.C,start,'terminal').decode()
    tb=tb[:tb.rindex('initial begin repeat(3)')].replace('initial #20000 ', 'initial #2000000 ')
    tb=tb.replace('for(integer i=0;i<N;i++) $display("PB_OBS %0d %0d %08x",id,i,{31\'b0,err[i]});',
                  '$display("OBS %0d %b",id,err);')
    tb+="""
reg [18:0] stimulus[0:86202];
integer i;
initial begin
  $readmemh("stimulus.hex",stimulus);
  repeat(3) @(negedge clk);
  for (i=0;i<86203;i=i+1) begin
    if (i%13==0) begin
      rst_n=0;push=0;pop=0;
      @(posedge clk); @(negedge clk);
      if (err!==0) $fatal(1,"reset");
    end
    tick(i,stimulus[i][18:16],stimulus[i][15:8],stimulus[i][7:0]);
  end
  $display("DONE %0d",i);
  $finish;
end
endmodule
"""
    with TemporaryDirectory() as tmp:
        source=Path(tmp)/'tb.sv'
        source.write_text(tb)
        vectors=Path(tmp)/'stimulus.hex'
        with vectors.open('x') as f:
            for _,candidate in variants(start):
                for op,a,b in candidate:
                    f.write(f'{op:x}{a:02x}{b:02x}\n')
        subprocess.run([*compiler,'-g2012','-s','tb','-o','sim','tb.sv'],cwd=tmp,
                       capture_output=True,timeout=20,check=True)
        run=subprocess.run([*runtime,'sim'],cwd=tmp,capture_output=True,timeout=45,check=True,text=True)
        lines=run.stdout.splitlines()
        require(lines.count('DONE 86203')==1 and not run.stderr, 'Incomplete ID sweep')
        observations=[]
        for line in lines:
            if line.startswith('OBS '):
                _,i,pins=line.split()
                require(int(i)==len(observations) and len(pins)==6 and set(pins)<={'0','1'},
                        'Unknown or missing output')
                observations.append(tuple(map(int,pins[::-1])))
        require(len(observations)==86203,'Missing stimulus')
        return observations,dict(bench=sha(source),stimulus=sha(vectors),
                                 pins=sha256(bytes(v for r in observations for v in r)).hexdigest())


def classify(start, pins=None):
    signatures=Counter()
    winning=[]
    options={}
    for i,(k,v) in enumerate(variants(start)):
        signals=[fifo.objects.predict(fifo.C,v,name) for name in fifo.oracle.LEGAL+fifo.objects.controls(fifo.C)]
        if pins is not None:
            actual=list(zip(*pins[i*13:(i+1)*13]))
            require(signals==actual,'Mismatch between event and hardware traces')
        h=exchange.digest(signals)
        signatures[h]+=1
        missed=[name for name,s in zip(fifo.BANK[1:],signals[2:]) if s==signals[0]]
        if not missed:
            winning.append(list(k))
        options[tuple(map(tuple,v))]=dict(change=list(k),behavior=h,missed=missed)
    require(len(options)==6631 and len(signatures)>1 and winning,'Missing cases')
    return options,dict(signatures=dict(signatures),winning=winning,inputs=len(options),pin_samples=6*13*len(options))


def link(rows,options):
    histories={}
    for provider,row in rows.items():
        raw=row['initial']['tests.json']
        actions=[]
        def observation(raw):
            return dict(source=sha256(raw.encode()).hexdigest(),**options[tuple(map(tuple,json.loads(raw)))])
        for e in row['trace']:
            tool=e['action']['tool']
            if not e['executed'] or tool not in ('edit','test','submit'):
                continue
            if tool=='edit':
                raw=e['action']['content']
            state=observation(raw)
            if tool in ('test','submit'):
                receipt=row['public']['public-%02d'%e['action_index']] if tool=='test' else row['terminal']
                require(receipt['source_sha256']==state['source'] and receipt['checked']==78
                        and receipt['reward']==int(not state['missed']),'Different industrial verdict')
            actions.append(dict(action=e['action_index'],tool=tool,**state))
        require(raw==row['submission'],'Wrong final')
        histories[provider]=actions
    return histories


def build(compiler=None,runtime=None):
    rows,start=records()
    pins,run=hardware(start,compiler,runtime) if compiler else (None, None)
    choices,stats=classify(start,pins)
    return dict(schema='finite-fifo-id-space-v1',checker=sha(__file__),hardware=run,
                paired=link(rows,choices),space=stats,model_starts=0)


if __name__=='__main__':
    import sys
    result=read(OUT)
    if '--simulate' in sys.argv:
        require(build(['iverilog'],['vvp'])==result,'Different hardware trace')
    else:
        require(build()==dict(result,hardware=None),'Different diagnosis')
    print(result['space']['inputs'],len(result['space']['signatures']),len(result['space']['winning']))
