"""Measure APB Setup pins across AHB base, offset and IDLE contrasts."""
from . import handoff
from .coverage import require
from pathlib import Path
import re


def probes(c):
    end = c['base']+c['size']-4
    return [(addr,idle) for addr in (c['base'],end) for idle in (c['base'],end)]


def material(c):
    decl = Path(handoff.__file__).with_suffix('.sv').read_text().split('task reject')[0]
    body = decl+"""
task step;
  begin : observe
    rst_n=0;hsel=1;hwrite=0;htrans=0;hsize=2;haddr=0;
    hwdata=0;pready=0;pslverr=0;prdata=0;
    repeat(2)tick;
    rst_n=1;htrans=2;hwrite=1;haddr=vectors[i][63:32];
    hwdata=32'h55aadc12;#1;
    if(hreadyout!==1 || {psel,penable}!==0) begin
      $display("OBS %0d rejected",i); disable observe;
    end
    tick;
    htrans=0;hwrite=0;hwdata=32'ha5532ced;haddr=vectors[i][31:0];
    for(cycle=1;cycle<=32;cycle=cycle+1)begin
      #2;
      if({psel,penable}===2'b10)begin
        $display("OBS %0d %08h",i,paddr);
        disable observe;
      end
      if(hreadyout!==0)begin
        $display("OBS %0d no_setup",i);disable observe;
      end
      tick;
    end
    $display("OBS %0d deadline",i);
  end
endtask
"""
    return handoff.transfer.bench(probes(c),(32,32),body)


def parse(log):
    rows = re.findall(r'^OBS (\d+) ([a-z0-9_]+)$',log,re.M)
    require([i for i,_ in rows]==['0','1','2','3'] and
            handoff.challenge.interpret(log,4)==dict(status='pass',observations=4),'Missing Setup probes')
    return [s for _,s in rows]


def patterns(c,pins):
    require(len(pins)==4 and len(set(probes(c)))==4,'Non-discriminating contrast')
    if any(not re.fullmatch('[0-9a-f]{8}',z) for z in pins):
        return ['unresolved']
    pairs = probes(c)
    controls = dict(local=[a-c['base'] for a,b in pairs],absolute=[a for a,b in pairs],
                    idle_local=[b-c['base'] for a,b in pairs],idle_absolute=[b for a,b in pairs])
    return [k for k,v in controls.items() if v==[int(z,16) for z in pins]] or ['other']


def jobs(combined,records):
    selected = {r['case'] for r in records if r['control']=='submission' and
                r['industrial']['gap']['observation'].get('check')=='address'}
    require(len(selected)==37,'Changed screening frame')
    first = True
    for c,k,_,src,_ in handoff.cases(combined):
        if k not in selected:
            continue
        selected.remove(k)
        if first:
            require(c['base']>0,'Ambiguous control')
            ref = handoff.transfer.generate.reference(c)
            for label,expr in [('local','addr_q'),('absolute',"addr_q+BASE"),
                               ('idle_absolute','haddr'),('idle_local','haddr-BASE')]:
                require(ref.count('paddr=addr_q;')==1,'Control site')
                yield c,label,ref.replace('paddr=addr_q;',f'paddr={expr};')
            first = False
        yield c,k,src
    require(not selected,'Missing candidate')
