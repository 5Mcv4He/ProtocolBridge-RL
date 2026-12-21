"""Cross-check every single-fault signature at every legal input before enrollment."""
from research.phase_ii import challenge
from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read
from research.phase_iii.challenges import observation
from task_families.fault_separation.verify import Grade as PatternGrade,design,parse,unresolved


class Grade(PatternGrade):
    """Normalize signature pairs to JSON arrays before writing or comparing reports."""

    def evaluate(self,path,role):
        r = super().evaluate(path,role)
        if 'unresolved' in r:
            r['unresolved'] = [list(pair) for pair in r['unresolved']]
        return r


def adapter(c,f):
    address = 'a[2:1]' if c.name=='stripe' else '(a>=6 ? a-6 : a>=3 ? a-3 : a)'
    target = 'a[0]' if c.name=='stripe' else 'a>=3'
    select = '1' if f=='full' else 'a<6'
    enable = dict(cross='{s[0],s[1]}',lost_high="{1'b0,s[0]}",drop="s==3 ? 0 : s").get(f,'s')
    payload = "{d[0],d[1]}" if f=='reverse' else 'd'
    position = "p & 2'b01" if f=='alias' else 'p'
    return f"""wire [2:0] a = stimulus[6:4];
wire [1:0] s = stimulus[3:2], d = stimulus[1:0];
wire [1:0] p = {address};
wire [1:0] m = {enable};
wire [1:0] v = {payload};
wire b = {target};
assign result = {select} ? {{1'b1,{'~b' if f=='wrong_bank' else 'b'},
    {position},m,{'v' if f=='stale' else 'v & m'}}} : 0;
"""


def net(c,f):
    n,w = len(c.pins),len(c.outputs)
    if isinstance(c,design.Adapter):
        return adapter(c,f)
    def force(pin,wire):
        return "1'b"+f[1] if f and f[0]==pin else wire
    args = [force(pin,f'stimulus[{n-1-i}]') for i,pin in enumerate(c.pins)]
    args.extend(f'y[{w-1-i}]' for i in range(w))
    outs = [force(pin,f'y[{w-1-i}]') for i,pin in enumerate(c.outputs)]
    return (f'wire [{w-1}:0] y;\n'+c.name+' dut('+','.join(args)+');\n'+
            'assign result = {'+','.join(outs)+'};\n')


def examples():
    for c in design.devices():
        n,w = len(c.pins),len(c.outputs)
        table = design.dictionary(c)
        width = w*len(table)
        src = '' if isinstance(c,design.Adapter) else c.netlist()
        wires = []
        for i,f in enumerate(table):
            src += f'module site{i}(input [{n-1}:0] stimulus, output [{w-1}:0] result);\n'
            src += net(c,f)+'endmodule\n'
            wires.append(f'site{i} unit{i}(stimulus,actual[{width-i*w-1}:{width-(i+1)*w}]);')
        rows = ''.join(format(x,f'0{n}b')+''.join(r[x] for r in table.values())+'\n' for x in range(1<<n))
        tb = f"""module monitor;
reg [{n+width-1}:0] rom[0:{(1<<n)-1}];
reg [{n-1}:0] stimulus;
reg [{width-1}:0] expected;
wire [{width-1}:0] actual;
{chr(10).join(wires)}
integer i;
initial begin
  $readmemb("input.mem",rom);
  for(i=0;i<{1<<n};i=i+1) begin
    {{stimulus,expected}}=rom[i]; #1;
    if(actual!==expected) begin
      $display("DIFF %0d signature %b %b",i,expected,actual);
      $finish;
    end
  end
  $display("COMPLETE {1<<n}");
  $finish;
end
endmodule
"""
        yield dict(task=c.name,control='dictionary',length=1<<n,sites=len(table)-1,
                   behaviors=len(set(table.values())),bench=fingerprint(tb),vectors=fingerprint(rows),
                   source=fingerprint(src)),(tb,rows,1<<n),src


def verify(info,r):
    require(observation(r)==dict(status='pass',observations=info['length']),'Incorrect fault signature')


def run(prefix):
    for info,m,src in examples():
        r = challenge.simulate(prefix,m,src)
        verify(info,r)
        yield dict(info,**r)


def challenges():
    for job in design.objects():
        for k in ('answer','alternate','partial'):
            text = job.source(k)
            unknown = unresolved(job,parse(job,text.encode()))
            require(bool(unknown)==(k=='partial'),'Incorrect diagnostic gate')
            yield dict(task=job.name,control=k,source=fingerprint(text),spec=fingerprint(job.spec()),
                       target=design.label(job.fault),patterns=job.limit,unresolved=unknown)


def audit(opened,industrial,prefix=None,replay=False):
    for (info,m,src),a,b in zip(examples(),read(opened),read(industrial),strict=True):
        for row in (a,b):
            require(info.items()<=row.items(),'Unexpected fault model')
            verify(info,row)
        require(all(b[k+'_exit']==0 and b[k+'_seconds']>0 and len(b[k+'_sha256'])==64
                    for k in ('compile','run')),'Incomplete industrial execution')
        if replay:
            verify(info,challenge.simulate(prefix,m,src))
    require(list(challenges()),'Empty challenge set')
