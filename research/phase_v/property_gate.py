"""Check each bounded property against true concurrent assertions in the industrial simulator."""
from itertools import product

from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import read
from task_families.event_properties.verify import contracts,CONTROLS,compare,effect,parse,oracle


def controls(obj):
    for kind in CONTROLS:
        text = obj.source(kind)
        r = parse(obj,text.encode())
        require(parse(obj,r.render().encode())==r,'Normalized semantics changed')
        delta = compare(obj,r,'terminal')
        require((kind in ('reference','alternate'))==(
            not any(delta[k] for k in ('hit','same','following'))),'Vacuous or equivalent fault')
        if kind=='phase':
            require(not delta['hit'] and delta['same'] and delta['following'],'Fault did not move the check')
        if kind=='trigger':
            require(delta['hit']>0,'No coverage difference')
        yield dict(control=kind,source=fingerprint(text),delta=delta),r


def stream(obj):
    # Consecutive antecedents, cancellation before the consequent, and all ordered pairs.
    for x,y in product(obj.vectors(),repeat=2):
        yield 1,x
        yield 0,x
        yield 0,y
    yield 1,(0,)*4


def industrial(obj):
    data = list(stream(obj))
    bank = list(controls(obj))
    rules = [r for _,r in bank]
    declarations = []
    for j,r in enumerate(rules):
        expr = r.render()
        declarations.append(f"""
    hit{j}: cover property (@(posedge clk) disable iff(rst) {expr.partition(' |=>' if r.later else ' |->')[0]})
        hit[{j}] = 1;
    rule{j}: assert property (@(posedge clk) disable iff(rst) {expr})
        else fail[{j}] = 1;
""")
    # The Python semantics predicts each rule, including faulty rules. Check
    # the two reference predictions independently against the event contract.
    lines = []
    previous = None
    n = len(bank)
    for reset,row in data:
        bits = [str(reset),*map(str,row)]
        hit,fail = [],[]
        for j,r in enumerate(rules):
            fire,now,_ = effect(obj,r,row,row)
            due = previous is not None and effect(obj,r,previous,row)[2]
            if j<2:
                require((fire,now)==oracle(obj,row,row)[:2] and
                        (previous is None or due==oracle(obj,previous,row)[2]),'Reference mismatch')
            hit.append(str(int(not reset and fire)))
            fail.append(str(int(not reset and (now or due))))
        lines.append(''.join(bits+hit[::-1]+fail[::-1]))
        previous = None if reset else row
    names = ','.join(obj.pins.split())
    source = f"""module monitor;
    bit clk, rst, {names};
    bit [{n-1}:0] hit,fail,want_hit,want_fail;
    reg [{4+2*n}:0] traces [0:{len(data)-1}];
    integer i;
    {''.join(declarations)}
    initial begin
        $readmemb("input.mem",traces);
        for (i=0; i<{len(data)}; i=i+1) begin
            hit=0; fail=0;
            {{rst,{names},want_hit,want_fail}}=traces[i];
            #5 clk=1;
            #2;
            if ({{hit,fail}}!=={{want_hit,want_fail}}) begin
                $display("DIFF %0d pins %b %b",i,{{want_hit,want_fail}},{{hit,fail}});
                $finish;
            end
            #3 clk=0;
        end
        $display("COMPLETE {len(data)}");
        $finish;
    end
endmodule
"""
    return source,('/* monitor defined in compiled source */\n','\n'.join(lines)+'\n',len(data))


def examples():
    for obj in contracts.objects():
        src,m = industrial(obj)
        info = dict(task=obj.name,control='sva',stage='terminal',spec=fingerprint(obj.spec()),
                    source=fingerprint(src),bench=fingerprint(m[0]),vectors=fingerprint(m[1]),length=m[2],
                    checks=[d for d,r in controls(obj)])
        yield info,m,src


def verify(info,result):
    require(result['status']=='pass' and result['observations']==info['length'],
            'VCS and bounded semantics disagree')


def audit(path):
    for (info,m,src),row in zip(examples(),read(path),strict=True):
        require(info.items()<=row.items() and all(row[k+'_exit']==0 and row[k+'_seconds']>0
                and len(row[k+'_sha256'])==64 for k in ('compile','run')),'Stale SVA controls')
        verify(info,row)
