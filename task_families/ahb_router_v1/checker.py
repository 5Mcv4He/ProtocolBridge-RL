"""Compose independent routing obligations around the frozen AHB pin ledger.

Each target has its own active APB VIP, memory, monitor and activity totals.
Vector target/local mappings are also checked against a separate SV range anchor
before any stimulus, so a jointly misrouted reference/vector cannot earn PASS.
"""
from task_families.ahb_to_apb_v1.grade_tb import render as base_render
from .contract import validate


def render(c,count):
    validate(c);nt=len(c['windows']);s=base_render(count)
    def patch(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError('Frozen ledger anchor changed: '+old[:70])
        s=s.replace(old,new,1)
    patch('svt_ahb_system_env ahb;svt_apb_system_env apb;responder response_seq;target_memory memory;',
          'svt_ahb_system_env ahb;svt_apb_system_env apb[%d];responder response_seq[%d];target_memory memory[%d];'%(nt,nt,nt))
    start=s.index('  pc=new("pc");');end=s.index('\n endfunction',start)
    old=s[start:end]
    setup=''
    for i in range(nt):
        setup+='''  pc=new("pc%d");pc.paddr_width=svt_apb_system_configuration::PADDR_WIDTH_32;
  pc.pdata_width=svt_apb_system_configuration::PDATA_WIDTH_32;pc.apb4_enable=1;pc.create_sub_cfgs(1);
  pc.is_active=0;pc.slave_cfg[0].is_active=1;pc.enable_xml_gen=0;pc.slave_cfg[0].enable_xml_gen=0;
  pc.protocol_checks_coverage_enable=1;pc.slave_cfg[0].protocol_checks_coverage_enable=1;
  uvm_config_db#(svt_apb_system_configuration)::set(this,"apb%d","cfg",pc);
  apb[%d]=svt_apb_system_env::type_id::create("apb%d",this);
  response_seq[%d]=responder::type_id::create("response%d");memory[%d]=target_memory::type_id::create("memory%d",this);memory[%d].seq=response_seq[%d];
'''%(i,i,i,i,i,i,i,i,i,i)
    patch(old,setup.rstrip())
    patch('super.connect_phase(phase);apb.slave[0].monitor.item_observed_port.connect(memory.analysis_export);',
          'super.connect_phase(phase);foreach(apb[i])apb[i].slave[0].monitor.item_observed_port.connect(memory[i].analysis_export);')
    patch(' task run_phase(uvm_phase phase);',' function int monitor_total();int n=0;foreach(response_seq[i])n+=response_seq[i].observed;return n;endfunction\n task run_phase(uvm_phase phase);')
    patch('fork response_seq.start(apb.slave[0].sequencer);join_none',
          'for(int j=0;j<%d;j++)begin automatic int k=j;fork response_seq[k].start(apb[k].slave[0].sequencer);join_none end'%nt)
    patch('response_seq.observed=0;tb.reset_exercise=0;','foreach(response_seq[i])response_seq[i].observed=0;tb.reset_exercise=0;')
    s=s.replace('response_seq.observed','monitor_total()')
    patch('tb.plan_start=1;tb.required_apb-=tb.maps[0];tb.required_errors-=tb.errors[0];',
          'tb.plan_start=1;tb.required_apb-=tb.maps[0];tb.required_errors-=tb.errors[0];tb.required_targets[tb.targets[0]]--;')
    patch('  phase.drop_objection(this);','''  for(int slot=0;slot<%d;slot++)begin
   int contrast;contrast=0;
   foreach(tb.route_response_seen[k])if((k>>32)==slot && tb.route_response_seen[k]==4'b1111)contrast++;
   if(tb.target_counts[slot]!=tb.required_targets[slot] || response_seq[slot].observed!=tb.required_targets[slot] || tb.target_wait_seen[slot]!==8'hff || contrast<2)
    `uvm_fatal("PB_INFRA","Incomplete target-specific monitor, response contrast or wait activity")
   $display("PB_ROUTE_TARGET target=%%0d completed=%%0d monitor=%%0d waits=%%02h contrast=%%0d",slot,tb.target_counts[slot],response_seq[slot].observed,tb.target_wait_seen[slot],contrast);
  end
  $display("PB_ROUTE_DONE targets=%d reset_target=%%0d",tb.reset_target);
  phase.drop_objection(this);'''%(nt,nt))
    patch('svt_ahb_if a();svt_apb_if p();','svt_ahb_if a();'+''.join('svt_apb_if p%d();'%i for i in range(nt)))
    patch(' localparam int N=%d;'%count,' localparam int N=%d,NT=%d;'% (count,nt))
    patch(' wire hreadyout,hresp,psel,penable,pwrite,pready,pslverr;',''' wire hreadyout,hresp,psel,penable,pwrite;logic pready,pslverr;
 wire[NT-1:0]target_sel,target_ready,target_error;wire[NT-1:0][31:0]target_read;''')
    patch('wire[31:0]hrdata,paddr,pwdata,prdata;','wire[31:0]hrdata,paddr,pwdata;logic[31:0]prdata;')
    start=s.index(' assign p.pclk=');end=s.index('\n int ops[N]',start)
    wiring=' assign psel=|target_sel;\n'
    for i in range(nt):
        wiring+=''' assign p%d.pclk=clk;assign p%d.presetn=rst_n;assign p%d.psel=target_sel[%d];assign p%d.penable=penable;
 assign p%d.paddr=paddr;assign p%d.pwrite=pwrite;assign p%d.pwdata=pwdata;assign p%d.pstrb=pstrb;assign p%d.pprot=pprot;
 assign target_ready[%d]=target_sel[%d]?p%d.pready[0]:1'b1;
 assign target_error[%d]=target_sel[%d]&&penable&&p%d.pready[0]?p%d.pslverr[0]:1'b1;
 assign target_read[%d]=target_sel[%d]&&penable&&p%d.pready[0]?p%d.prdata[0]:32'h%08x;
'''%(i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,i,(0xa5c30000+i*0x1357)&0xffffffff)
    wiring+=''' always_comb begin pready=0;pslverr=1;prdata=0;
  for(int i=0;i<NT;i++)if(target_sel[i])begin pready=target_ready[i];pslverr=target_error[i];prdata=target_read[i];end
 end
 bridge dut(.clk(clk),.rst_n(rst_n),.hsel(1'b1),.htrans(a.htrans_bus),.haddr(a.haddr_bus),.hwrite(a.hwrite_bus),.hsize(a.hsize_bus),.hwdata(a.hwdata_bus[31:0]),
 .hreadyout(hreadyout),.hresp(hresp),.hrdata(hrdata),.psel(target_sel),.penable(penable),.pwrite(pwrite),.paddr(paddr),.pwdata(pwdata),.pstrb(pstrb),.pprot(pprot),.pready(target_ready),.pslverr(target_error),.prdata(target_read));'''
    patch(s[start:end],wiring)
    patch('int ops[N],sizes[N],maps[N],errors[N],waits[N];','int ops[N],sizes[N],maps[N],errors[N],waits[N],targets[N];')
    patch(' bit[3:0] response_seen[bit[31:0]]; bit[7:0] wait_seen=0;', ''' bit[3:0] response_seen[bit[31:0]]; bit[7:0] wait_seen=0;
 bit[3:0] route_response_seen[bit[63:0]];bit[63:0]route_key;
 bit[7:0]target_wait_seen[NT];int target_counts[NT],required_targets[NT];
 int reset_target=0;
 function int independent_target(input logic[31:0]addr,input int bytes);
'''+''.join('  if({1\'b0,addr}>=33\'d%d && {1\'b0,addr}+bytes<=33\'d%d)return %d;\n'%(b,b+n,i) for i,(b,n) in enumerate(c['windows']))+'''  return -1;
 endfunction
 function logic[31:0] independent_base(input int slot);
  case(slot)
'''+''.join("   %d:return 32'h%08x;\n"%(i,b) for i,(b,n) in enumerate(c['windows']))+'''  default:return 0;endcase
 endfunction''')
    patch('errors[i],reads[i],waits[i]);','errors[i],reads[i],waits[i],targets[i]);')
    patch('%d %h %d %h %d %h %h %d %h %d\\n','%d %h %d %h %d %h %h %d %h %d %d\\n')
    patch('if(n!=10)','if(n!=11)')
    patch('   required_apb+=maps[i];required_errors+=errors[i];','''   begin
    int slot,bytes;logic[3:0]mask;bytes=1<<sizes[i];slot=independent_target(addresses[i],bytes);
    if(sizes[i]<0 || sizes[i]>2 || addresses[i]%%bytes)`uvm_fatal("PB_INFRA","Invalid upstream stimulus size or alignment")
    if(%d && sizes[i]!=2)slot=-1;
    mask=ops[i]?(((4'b1<<bytes)-1)<<addresses[i][1:0]):0;
    if(targets[i]!=slot || maps[i]!=(slot>=0) || (slot>=0 && (locals[i]!==((addresses[i]-independent_base(slot))&32'hfffffffc) || strobes[i]!==mask)) || (slot<0 && !errors[i]))
     `uvm_fatal("PB_INFRA","Routing oracle disagrees with independent aperture anchor")
    if(slot>=0)required_targets[slot]++;
   end
   required_apb+=maps[i];required_errors+=errors[i];'''%int(c['transfer_bytes']==[4]))
    patch('  string file;int fd,n;', '  string file;int fd,n;void\'($value$plusargs("reset_target=%d",reset_target));')
    patch('  $fclose(fd);','''  $fclose(fd);
  if(reset_target<0 || reset_target>=NT || targets[0]!=reset_target || !ops[0] || ops[1] || targets[1]!=reset_target || addresses[0]!=addresses[1])
   `uvm_fatal("PB_INFRA","Missing selected-target commit/reset prefix")''')
    patch('  response_seen.delete();wait_seen=0;', '  response_seen.delete();wait_seen=0;route_response_seen.delete();foreach(target_counts[i])begin target_counts[i]=0;target_wait_seen[i]=0;end')
    patch(' int pipeline=0,back_to_back=0;', ' int pipeline=0,back_to_back=0,switches=0;')
    patch('  back_to_back=0;', '  switches=0;back_to_back=0;')
    patch('   identity=accepted+plan_start;', '''   if(retired_this_edge && targets[identity]>=0 && targets[accepted+plan_start]>=0 &&
      targets[identity]!=targets[accepted+plan_start])switches++;
   identity=accepted+plan_start;''')
    patch('  phase.drop_objection(this);','''  if(tb.pipeline && tb.switches==0)`uvm_fatal("PB_INFRA","No target change on simultaneous retirement and acceptance")
  $display("PB_ROUTE_SWITCH observed=%0d",tb.switches);
  phase.drop_objection(this);''')
    patch('     @(negedge tb.clk);tb.rst_n=0;', '''     @(negedge tb.clk);
     if(tb.reset_phase!=3 && tb.target_sel!==(1<<tb.reset_target))
      `uvm_error("PB_FUNCTION","Wrong target at reset boundary")
     tb.rst_n=0;''')
    patch('  retired_this_edge=0;','''  retired_this_edge=0;
  if($isunknown({target_sel,penable,hresp,hreadyout}))`uvm_error("PB_TIMING","Unknown control")
  if(psel && pwrite && $isunknown(pwdata))`uvm_error("PB_FUNCTION","Undefined APB write lane")
  if(psel)begin
   if(!pending || targets[identity]<0 || target_sel!==(1<<targets[identity]))
    `uvm_error("PB_FUNCTION","Wrong, multiple or unowned APB target selection")
  end''')
    patch('wait_seen[access_waits]=1;apb_count++;apb_for_request++;in_access=0;', '''wait_seen[access_waits]=1;
    target_wait_seen[targets[identity]][access_waits]=1;target_counts[targets[identity]]++;
    route_key=(64'(targets[identity])<<32)|paddr;
    if(!route_response_seen.exists(route_key))route_response_seen[route_key]=0;
    route_response_seen[route_key][2*int'(pwrite)+int'(pslverr)]=1;
    apb_count++;apb_for_request++;in_access=0;''')
    patch('  uvm_config_db#(svt_apb_vif)::set(null,"uvm_test_top.apb","vif",p);run_test("conversion_test");',
          ''.join('  uvm_config_db#(svt_apb_vif)::set(null,"uvm_test_top.apb%d","vif",p%d);\n'%(i,i) for i in range(nt))+'  run_test("conversion_test");')
    return s
