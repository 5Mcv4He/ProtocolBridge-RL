"""Independent SVA witness for an actual property that passed the public sample."""
from research.phase_ii.audit import fingerprint,require

TRIAL = 'properties-round1-013'
SHA = 'd0f3eda59100863e8a5cb0dfaa97de0d7dd99c5447f9e94e7f71a944034f79e0'
SOURCE = '(complete && strobed) |=> (hw_set || !clear);'


def examples():
    require(fingerprint(SOURCE)==SHA,'Wrong candidate')
    # Same-cycle collision at sample 1. The candidate looks one clock late.
    src = f"""module monitor;
bit clk, rst, complete, strobed, clear, hw_set;
bit failed;
assert property (@(posedge clk) disable iff (rst) {SOURCE[:-1]}) else failed = 1;
integer i;
reg [5:0] rows [0:2];
bit expected;
initial begin
    $readmemb("input.mem",rows);
    for(i=0;i<3;i=i+1) begin
        failed=0;
        {{rst,complete,strobed,clear,hw_set,expected}}=rows[i];
        #5 clk=1;
        #2;
        if(expected!==failed) begin
            $display("DIFF %0d pins %b %b",i,expected,failed);
            $finish;
        end
        #3 clk=0;
    end
    $display("COMPLETE 3");
    $finish;
end
endmodule
"""
    mat = ('// concurrent assertion in source\n','100000\n011111\n000000\n',3)
    yield dict(task=TRIAL,control='collision',source=fingerprint(src),submission=SHA,
               vectors=fingerprint(mat[1]),bench=fingerprint(mat[0]),length=3),mat,src


def verify(info,result):
    require(result['status']=='counterexample' and result['index']==1
            and result['expected']=='1' and result['actual']=='0','Counterexample changed')


def confirmation():
    from .calibration import DATA
    from research.phase_iv6.coverage import read,digest
    path = DATA/'collision-vcs.jsonl'
    require(digest(path)=='abcd56ad6b95cb3c870af758699d396c8df5c6422ad8b2f678354d27e49559cd',
            'Changed industrial audit')
    r, = read(path)
    (info,_,_), = examples()
    require(info.items()<=r.items() and r['compile_exit']==r['run_exit']==0,'Mismatched job')
    verify(info,r)
    from task_families.event_properties.verify import compare,parse,contracts
    obj, = (o for o in contracts.objects() if o.event=='write_collision')
    rule = parse(obj,SOURCE.encode())
    require(compare(obj,rule,'public')==dict(pairs=24,hit=0,same=0,following=0)
            and compare(obj,rule,'terminal')==dict(pairs=256,hit=0,same=16,following=16),
            'Changed public or terminal check')


def reviewed(events,initial,submitted,reward):
    from research.phase_ii.audit import behavior
    try:
        return behavior(events,initial,submitted,reward)
    except ValueError as exc:
        if str(exc)!='Investigate same-byte disagreement':
            raise
        require(submitted and reward==0 and events[-1]['version']==SHA
                and {t['status'] for t in events if t.get('status') in ('PASS','FAIL')
                     and t['version']==SHA}=={'PASS'},'Unconfirmed disagreement')
        confirmation()
        return behavior(events,initial,submitted,None)
