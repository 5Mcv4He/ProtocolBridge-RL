"""Distinguish connectivity through storage from combinational reachability."""
import json
from pathlib import Path
from subprocess import run,DEVNULL
from tempfile import TemporaryDirectory
from time import monotonic
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read
from task_families.mapped_audit import cells
from task_families.mapped_audit.verify import Grade,design,check


def golden(design,a,b):
    if design=='carry':
        # Carry out of each full adder.
        carry = 0
        for i in range(4):
            carry = ((a>>i&1)+(b>>i&1)+carry)//2
            yield carry
    if design=='syndrome':
        for mask in (1,2,4,0):
            yield sum(((a*16+b)>>(n-1))&1 for n in range(1,9) if mask==0 or n&mask)%2
    if design=='arbitrate':
        allowed = a&b
        for i in range(4):
            yield int(allowed&(1<<i) and not allowed%2**i or 0)
    if design=='level':
        for i in range(4):
            yield int((a+b)//4>i)


def vectors(design,pins,mode,legacy=False):
    n = len(pins)
    rows = []
    for enable in (1,0):
        for a in range(16):
            for b in range(16):
                expected = list(golden(design,a,b))
                val = sum(expected[j]<<i for i,j in enumerate(pins)) if enable else 0
                rows.append(f'{a:04b}{b:04b}{enable}{val:0{n}b}')
    if not legacy:
        # Start with an observable one, then close the enable without changing data.
        i = next(i for i in range(128,256) if int(rows[i][9:],2))
        rows = [rows[i],rows[i+256]]+[r for j,r in enumerate(rows) if j not in (i,i+256)]
    bench = f"""module monitor;
reg [{8+n}:0] rom [0:511];
reg [3:0] a,b;
reg qual;
reg [{n-1}:0] answer;
wire [{n-1}:0] actual;
target dut(a,b,qual,actual);
integer i;
initial begin
 $readmemb("input.mem",rom);
 for(i=0;i<512;i=i+1) begin
  {{a,b,qual,answer}}=rom[i]; #1;
  if(actual!==answer) begin
   $display("DIFF %0d result %b %b",i,answer,actual);
   $finish;
  end
 end
 $display("COMPLETE 512");
 $finish;
end
endmodule
"""
    return bench,'\n'.join(rows)+'\n',512


def paths(module):
    nets = module['cells'].values()
    q = module['ports']['qual']['bits'][0]
    target = set(module['ports']['result']['bits'])
    found = {q}
    while True:
        old = len(found)
        for cell in nets:
            ports = cell['connections']
            if any(found.intersection(bits) for k,bits in ports.items() if cell['port_directions'][k]=='input'):
                found.update(ports['Y'] if 'Y' in ports else ports['Q'])
        if len(found)==old:
            break
    return dict(latches=sum(c['type']=='$dlatch' for c in nets),
                control=target.issubset(found))


def synthesis(tool):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        lines = []
        for x in cells.cases():
            key = cells.key(*x)
            (root/(key+'.sv')).write_text(cells.rtl(*x))
            lines += ['design -reset','read_verilog -sv '+key+'.sv','proc','opt',
                      'check -assert','write_json '+key+'.json']
        script = '\n'.join(lines)+'\n'
        (root/'check.ys').write_text(script)
        start = monotonic()
        proc = run([str(Path(tool).resolve()),'-Q','-s','check.ys'],cwd=tmp,stdin=DEVNULL,
                   timeout=150,capture_output=True,text=True)
        seconds = monotonic()-start
        require(proc.returncode==0,'Incomplete synthesis')
        for x in cells.cases():
            file = root/(cells.key(*x)+'.json')
            net = json.loads(file.read_text())['modules']['target']
            yield dict(paths(net),script=fingerprint(script),log=fingerprint(proc.stdout),
                       batch_seconds=seconds)


def opened(prefix,tool):
    for case,a in zip(cells.cases(),synthesis(tool),strict=True):
        mat = vectors(*case)
        src = cells.rtl(*case)
        r = challenge.simulate(prefix,mat,src)
        yield dict(task=cells.key(*case),open_net=a,source=fingerprint(src),
                   bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),observation=r)


def audit(opened,industrial,prefix=None,replay=False):
    require(opened.resolve()==design.OPEN and industrial.resolve()==design.DC,'Wrong report source')
    for case,a,b in zip(cells.cases(),read(opened),read(industrial),strict=True):
        src = cells.rtl(*case)
        m = vectors(*case)
        st = b['structure']
        storage = int(case[-1] in ('hold','both'))
        control = case[-1] not in ('bypass','both')
        require(a['task']==b['control']==cells.key(*case) and a['source']==fingerprint(src)
                and a['bench']==fingerprint(m[0]) and a['vectors']==fingerprint(m[1])
                and b['files']=={'dc.tcl':fingerprint(cells.script()),'candidate.sv':a['source']}
                and b['dc']['rc']==0 and b['dc']['seconds']>0 and len(b['dc']['digest'])==64
                and all(st[k]=='1' for k in ('ANALYZE','ELABORATE','LINK','COMPILE','DONE','WRITE'))
                and st['UNMAPPED']=='0' and int(st['CELLS'])>0,'Incomplete map')
        require(a['open_net']['latches']==storage==int(st['REGISTERS']) and
                a['open_net']['control']==control and int(st['QUAL'])==int(control and not storage),
                'Unexpected fanin')
        r = a['observation']
        if case[-1]=='clean':
            require(observation(r)==dict(status='pass',observations=512),'Missing comparison')
        else:
            require(r['status']=='counterexample' and r['actual']!=r['expected'] and
                    set(r['actual'])<={'0','1'} and r['index']==int(case[-1]!='wrong'),
                    'Wrong failure witness')
        if replay:
            require(observation(challenge.simulate(prefix,m,src))==observation(r),'Map simulation drift')


def panels(prefix):
    for c in design.objects():
        for k in ('answer','alternate','repair'):
            text = c.source(k)
            require(check(c,text.encode())==(k!='repair'),'Unexpected gate outcome')
            info = dict(task=c.name,control=k,source=fingerprint(text),spec=fingerprint(c.spec()))
            if c.goal!='diagnose' and k!='repair':
                src = c.assemble(json.loads(text)).replace('module assembled(','module target(')
                m = vectors(c.design,range(4),'clean')
                r = challenge.simulate(prefix,m,src)
                require(r['status']=='pass' and r['observations']==512,'Bad assembly')
                info.update(rtl=fingerprint(src),observation=r)
            yield info


if __name__=='__main__':
    from argparse import ArgumentParser
    from .mapping_entry import MAPPING
    from research.phase_iv6.coverage import freeze
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--yosys',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    MAPPING.audit()
    args.out.mkdir(parents=True)
    data = list(opened(args.prefix,args.yosys))
    for r,old in zip(data,read(design.OPEN),strict=True):
        require(all(r[k]==old[k] for k in ('task','source','bench','vectors')) and
                all(r['open_net'][k]==old['open_net'][k] for k in ('latches','control','script')) and
                observation(r['observation'])==observation(old['observation']),'Open audit changed')
    print(freeze(args.out/'rebuild.jsonl',data))
    print(freeze(args.out/'assembled.jsonl',panels(args.prefix)))
