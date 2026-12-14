"""Assemble a qualified conversion component with finite APB routing."""
from .contract import envelope,validate,mapped
from task_families.ahb_to_apb_v1.generate import reference as core_reference

CONTROLS=[('reference_direct',0,False),('reference_registered',0,True),
 ('wrong_target',1,False),('broadcast_select',2,False),('envelope_not_local',3,False),
 ('wrong_response_source',4,False),('hole_to_first_target',5,False),
 ('drop_target_strobes',6,False),('reissue_committed_reset',7,False),('target_changes_in_access',8,False),
 ('cross_target_read',10,False)]


def ports(c):
    n=len(c['windows']);return '''module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic[%d:0]psel,output logic penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic[%d:0]pready,pslverr,input logic[%d:0][31:0]prdata);
'''%(n-1,n-1,n-1)


def reference(c,registered=False,fault=0):
    validate(c);env=envelope(c);n=len(c['windows']);s=ports(c)
    s+=''' wire core_sel,core_enable,core_write;wire[31:0]core_addr,core_data;wire[3:0]core_strb;wire[2:0]core_prot;
 logic core_ready,core_error;logic[31:0]core_read;integer selected,response_index;
 conversion_core core(.clk(clk),.rst_n(rst_n),.hsel(hsel),.htrans(htrans),.haddr(haddr),.hwdata(hwdata),.hwrite(hwrite),.hsize(hsize),
 .hreadyout(hreadyout),.hresp(hresp),.hrdata(hrdata),.psel(core_sel),.penable(core_enable),.pwrite(core_write),.paddr(core_addr),.pwdata(core_data),.pstrb(core_strb),.pprot(core_prot),
 .pready(core_ready),.pslverr(core_error),.prdata(core_read));
 always_comb begin
  selected=-1;psel='0;paddr=0;penable=0;pwrite=core_write;pwdata=core_data;pstrb=core_strb;pprot=core_prot;
  core_ready=1;core_error=1;core_read=0;response_index=0;
'''
    for i,(base,size) in enumerate(c['windows']):
        offset=base-env['base']
        s+="  if({1'b0,core_addr}>=33'd%d && {1'b0,core_addr}<33'd%d)begin selected=%d;paddr=core_addr-32'd%d;end\n"%(offset,offset+size,i,offset)
    if fault==1:s+='  if(selected>=0)selected=(selected+1)%'+str(n)+';\n'
    if fault==5:s+='  if(selected<0)begin selected=0;paddr=core_addr;end\n'
    if fault==8:s+='  if(selected>=0 && core_enable)selected=(selected+1)%'+str(n)+';\n'
    s+='  if(core_sel && selected>=0)begin\n   psel[selected]=1;penable=core_enable;response_index=selected;\n'
    if fault==2:s+="   psel='1;\n"
    if fault==3:s+='   paddr=core_addr;\n'
    if fault==4:s+='   response_index=(selected+1)%'+str(n)+';\n'
    if fault==6:s+="   pstrb=core_write?4'hf:4'h0;\n"
    s+='   core_ready=pready[response_index];core_error=pslverr[response_index];core_read=prdata[response_index];\n  end\n end\nendmodule\n'
    if fault==10:s=s.replace("core_read=prdata[response_index]", "core_read=prdata[(response_index+1)%"+str(n)+"]")
    s+=core_reference(env,registered,11 if fault==7 else 0).replace('module bridge(','module conversion_core(',1)
    return s


def initial(c):
    return ports(c)+" always_comb begin hreadyout=1;hresp=0;hrdata=0;psel='0;penable=0;pwrite=0;paddr=0;pwdata=0;pstrb=0;pprot=0;end\nendmodule\n"


def input_rows(c,reset_target=0):
    validate(c);nt=len(c['windows'])
    if type(reset_target)!=int or not 0<=reset_target<nt:raise ValueError('Invalid reset target')
    requests=[];order=[reset_target]+[i for i in range(nt) if i!=reset_target]
    def add(w,a,n=4,data=0,error=0,wait=0):requests.append((w,a,n,data,error,wait))
    # First successful write/read pair explicitly witnesses commit surviving reset.
    for i in order:
        b,z=c['windows'][i];data=(0xa159c306^(i*0x23456789))&0xffffffff
        add(True,b,data=data,wait=4);add(False,b)
        for wait in range(8):add(False,b,wait=wait)
        for off in (0,z-4):
            add(True,b+off,data=data^off);add(True,b+off,data=(~data)&0xffffffff,error=1,wait=2)
            add(False,b+off);add(False,b+off,error=1,wait=3)
        if c['transfer_bytes']==[1,2,4]:
            for lane in range(4):add(True,b+lane,1,(0x51+i*9+lane)<<(8*lane),wait=lane%3)
            add(False,b)
            for lane in range(4):add(False,b+lane,1)
            for lane in (0,2):add(False,b+lane,2)
            for lane in (0,2):add(True,b+lane,2,(0xab32+i)<<(8*lane),wait=2)
            add(False,b)
        else:add(True,b+1,1,0x5500);add(False,b+2,2)
        # Exact aperture edges and neighboring word; shared edges may map elsewhere.
        if b>=4:add(False,b-4)
        if b+z<2**32:add(False,b+z)
    # Contrast the same local offset across targets; change targets every transaction.
    for round in range(2):
        for i,(b,z) in enumerate(c['windows']):add(True,b+4,data=(0x10203040+i*0x13579+round)&0xffffffff,wait=i+1)
        for i,(b,z) in enumerate(c['windows']):add(False,b+4,wait=i+1)
    memory={};rows=[]
    for wr,a,n,data,err,wait in requests:
        m=mapped(c,a,n,wr);target=m['target'];error=int(m['error'] or err)
        if target>=0:
            off=a-c['windows'][target][0];word=off-off%4
            if wr and not error:
                for lane in range(n):memory[target,off+lane]=(data>>(8*((a+lane)%4)))&255
            expected=sum(memory.get((target,word+k),0)<<(8*k) for k in range(4))
        else:expected=0
        rows.append(dict(write=int(wr),address=a,size_log2={1:0,2:1,4:2}[n],data=data,apb=int(target>=0),local_address=m['local_address'],strobe=m['strobe'],error=error,read_data=expected,wait=wait,target=target))
    if not 16<=len(rows)<=160:raise ValueError('Independent ledger request capacity exceeded')
    return rows


def vector_text(rows):
    keys=('write','address','size_log2','data','apb','local_address','strobe','error','read_data','wait','target')
    return ''.join('%d %08x %d %08x %d %08x %x %d %08x %d %d\n'%tuple(r[k] for k in keys) for r in rows)
