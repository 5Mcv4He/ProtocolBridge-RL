"""Combine canonical control implementations while retaining per-instance inputs.

Only allocation and selection change in the checker. The selected request count
is initialized before reading vectors; active loops and all predicates stay the
same. Arbitrary solver RTL is not an accepted assembly input.
"""
import json,tempfile
from pathlib import Path
from task_families.ahb_to_apb_v1.instance_controls import build,read,save
from task_families.ahb_to_apb_v1.control_bank import sha
from task_families.ahb_to_apb_v1.grade_tb import render


def checker(instances,rows):
    capacity=max(x['requests'] for x in instances)
    text=render(capacity)
    anchor=' localparam int N=%d;'%capacity
    if text.count(anchor)!=1 or text.count('[N]')!=10:raise ValueError('Checker allocation changed')
    text=text.replace(anchor,' localparam int CAPACITY=%d; int N=0,instance_selection=-1,control_selection=-1;'%capacity,1).replace('[N]','[CAPACITY]')
    setup='''
  if(!$value$plusargs("instance=%d",instance_selection) || !$value$plusargs("control=%d",control_selection))
    $fatal(1,"PB_INFRA missing instance/control");
  case(instance_selection)
'''
    for i,x in enumerate(instances):
        ids=[r['index'] for r in rows if r['instance']==i]
        setup+='%d:begin N=%d; if(control_selection<%d || control_selection>%d)$fatal(1,"PB_INFRA control belongs to another instance");end\n'%(i,x['requests'],min(ids),max(ids))
    setup+='default:$fatal(1,"PB_INFRA invalid instance");endcase\n'
    setup+='$display("PB_INSTANCE selected=%0d requests=%0d",instance_selection,N);\n'
    anchor='  string file;int fd,n;'
    if text.count(anchor)!=1:raise ValueError('Checker input initialization changed')
    return text.replace(anchor,anchor+setup,1)


def materialize(items,out):
    if not isinstance(items,list) or not 2<=len(items)<=4:raise ValueError('Two to four complete contracts required')
    banks=[];instances=[];rows=[];sources=[];seen=set()
    for i,item in enumerate(items):
        if set(item)!={'package','input'}:raise ValueError('Exact package/input binding required')
        p=Path(item['package']);value=item['input']
        with tempfile.TemporaryDirectory() as tmp:bank=build(p,value,Path(tmp)/'bank')
        contract=read(p/'contract.json')
        if contract['task_id'] in seen:raise ValueError('Duplicate task identity')
        seen.add(contract['task_id']);banks.append(bank)
        instances.append(dict(task_id=contract['task_id'],package_manifest_sha256=sha(p/'manifest.json'),bank=bank,requests=len(value['vectors'])))
        for r in bank['rows']:
            rows.append(dict(r,index=len(rows),local_index=r['index'],instance=i))
            sources.append((p/'controls'/(r['name']+'.sv')).read_text())
    wrapper=sources[0].split(' localparam logic')[0]+'\n integer selected=-1;\n'
    n=len(rows)
    for signal,width in [('hreadyout',''),('hresp',''),('hrdata','[31:0]'),('psel',''),('penable',''),('pwrite',''),('paddr','[31:0]'),('pwdata','[31:0]'),('pstrb','[3:0]'),('pprot','[2:0]')]:
        wrapper+=' wire %s %s_bank[%d]; assign %s=%s_bank[selected];\n'%(width,signal,n,signal,signal)
    wrapper+=' initial begin if(!$value$plusargs("control=%%d",selected)||selected<0||selected>=%d)$fatal(1,"PB_INFRA control selector");$display("PB_CONTROL selected=%%0d",selected);end\n'%n
    inputs=['clk','htrans','haddr','hwdata','hwrite','hsize','pready','pslverr','prdata']
    outputs=['hreadyout','hresp','hrdata','psel','penable','pwrite','paddr','pwdata','pstrb','pprot']
    for i in range(n):
        conn=['.%s(%s)'%(s,s) for s in inputs]+['.rst_n(rst_n && selected==%d)'%i,'.hsel(hsel && selected==%d)'%i]+['.%s(%s_bank[%d])'%(s,s,i) for s in outputs]
        wrapper+=' control_%d dut_%d(%s);\n'%(i,i,','.join(conn))
    wrapper+='endmodule\n'
    for i,s in enumerate(sources):
        if s.count('module bridge(')!=1:raise ValueError('Canonical control module required')
        wrapper+=s.replace('module bridge(','module control_%d('%i,1)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    (out/'bank.sv').write_text(wrapper);(out/'tb.sv').write_text(checker(instances,rows))
    from task_families.ahb_to_apb_v1.grade_inputs import vector_text
    for i,item in enumerate(items):
        save(out/('input-%d.json'%i),item['input']);(out/('vectors-%d.txt'%i)).write_text(vector_text(item['input']))
    m=dict(schema='ahb-cross-instance-bank-v1',instances=instances,rows=rows,assembler_sha256=sha(__file__),admitted=False,
           files={p.name:sha(p) for p in out.iterdir()})
    save(out/'manifest.json',m);return m
