"""Local counterexamples do not always distinguish complete synchronous machines."""
from . import native,parity_relation
from ..archive import save
from research.phase_vi.assets import require,pin


def miter(name,source,mutant):
    if name=='uart':
        state='{phase,shift_data,sample_a,sample_b}'
        interface='input clk,rst,rx,got_valid,got_framing,input [7:0] got_byte_out'
        ports='clk,rst,rx,got_valid,got_framing,got_byte_out'
        outputs='OUT'
        width=16
        condition='u==v'
    else:
        state='{age,sticky}'
        interface='input clk,rst,enable,tick,feed,ack,mask'
        ports='clk,rst,enable,tick,feed,ack,mask'
        outputs='OUT[3],OUT[2],OUT[1],OUT[0]'
        width=4
        condition='(u==v) && u[3:1]<=4'
    def expose(key,text):
        require(text.count('module target(')==1 and text.count('endmodule')==1,'Wrong top')
        return text.replace('module target(',f'module {key}(output wire [{width-1}:0] state,').replace(
            'endmodule','assign state='+state+';\nendmodule')
    return expose('a',source)+'\n'+expose('b',mutant)+f"""
module compare({interface},output relation,output same);
wire [{width-1}:0] u,v;
wire [{0 if name=='uart' else 3}:0] x,y;
a gold(u,{ports},{outputs.replace('OUT','x')});
b trial(v,{ports},{outputs.replace('OUT','y')});
assign relation={condition};
assign same=x==y;
endmodule
"""


BASE='-seq 2 -set-at 1 rst 1 -prove-skip 1 -prove relation 1'
STEP='-seq 2 -set-at 1 relation 1 -prove-skip 1 -prove relation 1'
OUT='-seq 1 -set relation 1 -prove same 1'


def cases():
    for name,x,width,lo,hi,src,old,native_form,lifted in native.examples():
        if name not in ('window_watchdog','uart'):
            continue
        for site,template in [('native',native_form),('lifted',lifted)]:
            mutant=template.replace(native.MARK,f'{x} >= {lo} && {x} <= {hi+1}')
            control=template.replace(native.MARK,f'{x} >= {lo} && {x} < {hi}')
            for label,other,claims in [('late',mutant,[BASE,STEP,OUT]),
                                        ('early',control,[STEP if name=='uart' else OUT])]:
                text=miter(name,src,other)
                for claim in claims:
                    yield dict(name=name,site=site,variant=label,source=pin(text),claim=claim,
                               proven=label=='late'),text


def prove():
    for meta,text in cases():
        result=parity_relation.check(text,meta['claim'])
        require(all(meta[k]==result[k] for k in ('claim','source','proven')),'Unexpected induction result')
        yield dict(meta,seconds=result['seconds'])


def audit(get,validate):
    rows=get('native-masking.ndjson.gz')
    expected=prove() if validate else (meta for meta,_ in cases())
    for a,b in zip(expected,rows,strict=True):
        require({k:v for k,v in a.items() if k!='seconds'}==
                {k:v for k,v in b.items() if k!='seconds'},'Proof drift')
    return dict(inductively_equal=sum(r['claim']==BASE for r in rows),
                failed_negative=sum(not r['proven'] for r in rows),queries=len(rows))


if __name__=='__main__':
    save(native.REPORT/'native-masking.ndjson.gz',list(prove()))
