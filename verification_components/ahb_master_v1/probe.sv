// Project-authored role qualification. Vendor VIP remains an external dependency.
`timescale 1ns/1ps
`include "uvm_macros.svh"
`include "svt_ahb.uvm.pkg"
`include "svt_ahb_if.svi"
import uvm_pkg::*;
import svt_uvm_pkg::*;
import svt_ahb_uvm_pkg::*;

module role_store(input logic clk,rst_n,input logic[1:0] trans,
 input logic wr,input logic[31:0] addr,wdata,
 output logic ready,output logic[31:0] rdata);
 logic pending,writing;logic[31:0] saved;integer waits,fault=0;
 logic[31:0] mem[3];integer slot;
 initial void'($value$plusargs("fault=%d",fault));
 always_comb begin
  slot=(saved==32'h10)?0:((saved==32'h20)?1:2);
  if(fault==1)slot=0;
  ready=!pending || waits>=2 || fault==2;
  rdata=mem[slot] ^ ((fault==3)?32'h1:32'h0);
 end
 always_ff @(posedge clk) begin
  if(!rst_n) begin pending<=0;writing<=0;saved<=0;waits<=0;for(int i=0;i<3;i++)mem[i]<=0;end
  else begin
   if(pending && !ready) waits<=waits+1;
   if(pending && ready) begin if(writing)mem[slot]<=wdata;pending<=0;end
   if(ready && trans[1]) begin saved<=addr;writing<=wr;pending<=1;waits<=0;end
  end
 end
endmodule

class role_sequence extends svt_ahb_master_transaction_base_sequence;
 `uvm_object_utils(role_sequence)
 function new(string name="role_sequence");super.new(name);endfunction
 virtual task body();
  svt_ahb_master_transaction t;svt_configuration cfg_handle;
  bit write_flag;bit[31:0]address,value;
  super.body();p_sequencer.get_cfg(cfg_handle);
  if(!$cast(cfg,cfg_handle)) `uvm_fatal("PB_INFRA","Configuration cast failed")
  for(int k=0;k<6;k++) begin
   write_flag=k<3;address=16*((k%3)+1);value=32'h13579b00+(k%3);
   t=svt_ahb_master_transaction::type_id::create($sformatf("request_%0d",k));
   start_item(t);t.cfg=cfg;
   if(!t.randomize() with {
     xact_type==(write_flag?svt_ahb_transaction::WRITE:svt_ahb_transaction::READ);
     addr==address;burst_type==svt_ahb_transaction::SINGLE;
     burst_size==svt_ahb_transaction::BURST_SIZE_32BIT;
     foreach(data[j])data[j]==value;
   }) `uvm_fatal("PB_INFRA","Directed transaction cannot randomize")
   finish_item(t);get_response(rsp);
  end
 endtask
endclass
class role_test extends uvm_test;
 `uvm_component_utils(role_test)
 svt_ahb_system_env ahb;
 function new(string name,uvm_component parent);super.new(name,parent);endfunction
 function void build_phase(uvm_phase phase);
  svt_ahb_system_configuration c;
  super.build_phase(phase);c=new("cfg");c.num_masters=1;c.num_slaves=1;c.create_sub_cfgs(1,1);
  c.ahb_lite=1;c.master_cfg[0].is_active=1;c.slave_cfg[0].is_active=0;
  c.master_cfg[0].data_width=32;c.slave_cfg[0].data_width=32;
  c.master_cfg[0].enable_xml_gen=0;c.slave_cfg[0].enable_xml_gen=0;
  c.set_addr_range(0,0,32'hffffffff);
  uvm_config_db#(svt_ahb_system_configuration)::set(this,"ahb","cfg",c);
  ahb=svt_ahb_system_env::type_id::create("ahb",this);
 endfunction
 task run_phase(uvm_phase phase);
  role_sequence seq;
  phase.raise_objection(this);wait(tb.rst_n);repeat(4)@(posedge tb.clk);
  seq=role_sequence::type_id::create("seq");seq.start(ahb.master[0].sequencer);
  repeat(8)@(posedge tb.clk);
  if(tb.accepted!=6 || tb.completed!=6 || tb.total_waits!=12 || tb.pending)
   `uvm_fatal("PB_INFRA","Role activity did not complete")
  $display("PB_AHB_ROLE_DONE accepted=%0d completed=%0d waits=%0d",tb.accepted,tb.completed,tb.total_waits);
  phase.drop_objection(this);
 endtask
endclass
module tb;
 logic clk=0,rst_n=0;always #5 clk=~clk;
 svt_ahb_if bus();wire ready;wire[31:0]rdata;
 assign bus.hclk=clk;assign bus.hresetn=rst_n;
 assign bus.haddr_bus=bus.master_if[0].haddr;
 assign bus.hburst_bus=bus.master_if[0].hburst;
 assign bus.hsize_bus=bus.master_if[0].hsize;
 assign bus.htrans_bus=bus.master_if[0].htrans;
 assign bus.hprot_bus=bus.master_if[0].hprot;
 assign bus.hwrite_bus=bus.master_if[0].hwrite;
 assign bus.hwdata_bus=bus.master_if[0].hwdata;
 assign bus.hmaster_bus=0;assign bus.hmastlock_bus=bus.master_if[0].hlock;
 assign bus.master_if[0].hgrant=1;
 assign bus.slave_if[0].hsel=1;
 assign bus.hready_bus=ready;assign bus.hresp_bus=0;assign bus.hrdata_bus=rdata;
 assign bus.slave_if[0].hready=ready;assign bus.slave_if[0].hresp=0;assign bus.slave_if[0].hrdata=rdata;
 role_store dut(clk,rst_n,bus.htrans_bus,bus.hwrite_bus,bus.haddr_bus,bus.hwdata_bus[31:0],ready,rdata);
 integer accepted=0,completed=0,total_waits=0,waited=0,identity=-1;
 bit pending=0,writing;
 always @(posedge clk) if(rst_n) begin
  if(pending) begin
   if(!ready)begin waited++;total_waits++;end
   else begin
    if(waited!=2) `uvm_error("PB_TIMING","Expected exactly two data-phase waits")
    if(writing)begin
     if(bus.hwdata_bus[31:0]!==32'h13579b00+identity) `uvm_fatal("PB_INFRA",$sformatf("VIP write data %h differs from expected %h",bus.hwdata_bus[31:0],32'h13579b00+identity))
    end else if(rdata!==32'h13579b00+identity) `uvm_error("PB_FUNCTION","Read data has wrong address identity")
    completed++;pending=0;
   end
  end
  if(ready && bus.htrans_bus[1]) begin
   if(accepted>=6 || bus.haddr_bus!==16*((accepted%3)+1) || bus.hwrite_bus!==(accepted<3) || bus.hsize_bus!==3'd2 || bus.hburst_bus!==0)
    `uvm_fatal("PB_INFRA","Actual master request differs from directed plan")
   identity=accepted%3;writing=bus.hwrite_bus;accepted++;pending=1;waited=0;
  end
 end
 initial begin repeat(8)@(negedge clk);rst_n=1;end
 initial begin repeat(5000)@(posedge clk);$display("PB_AHB_ROLE_TIMEOUT");$finish;end
 initial begin uvm_config_db#(svt_ahb_vif)::set(null,"uvm_test_top.ahb","vif",bus);run_test("role_test");end
endmodule
