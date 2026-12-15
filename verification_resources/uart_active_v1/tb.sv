`timescale 1ns/1ps
`include "svt_uart.uvm.pkg"
import uvm_pkg::*;
import svt_uvm_pkg::*;
import svt_uart_uvm_pkg::*;

// Only clean, synchronous 8N1 stimuli with sixteen clocks per bit.
module capture #(parameter ALT=0)(input logic clk,reset,serial,
                                output logic valid,output logic [7:0] value);
  int age;
  logic [7:0] shift;
  always_ff @(posedge clk) begin
    valid<=0;
    if(reset) begin age<=0; shift<=0; value<=0; end
    else if(!age) begin if(!serial) age<=1; end
    else if(age==152) begin
      valid<=serial; value<=shift; age<=0;
    end else begin
      if(age>=24 && age%16==8) begin
        if(ALT) shift[age/16-1]<=serial;
        else shift<={serial,shift[7:1]};
      end
      age<=age+1;
    end
  end
endmodule

module tb;
  bit clk=0,reset=1;
  always #5 clk=!clk;
  svt_uart_if bus(clk);
  svt_uart_bfm_wrapper #(.UV_DEVICE_TYPE(`UV_DTE)) driver(bus);
  assign bus.rst=reset;
  assign bus.sin=1;
  assign bus.cts=0;
  assign bus.dsr=0;
  wire line=bus.sout;
  wire fire,alt_fire;
  wire [7:0] data,alt_data;
  capture rx(clk,reset,line,fire,data);
  capture #(.ALT(1)) other(clk,reset,line,alt_fire,alt_data);
  byte unsigned stimulus[0:7];
  integer count,offset,tick=0,received=0;
  bit previous_valid,delayed;
  logic [7:0] previous;
  always @(posedge clk) tick++;
  always @(negedge clk) begin
    if(reset) begin previous_valid=0;previous=0;end
    else begin
      if(fire!==alt_fire || (fire && data!==alt_data)) $fatal(1,"PB_ERROR structure");
      if(fire) begin
        // Output adapters: stuck bit, exchanged edge bits, lost repeat,
        // and high-to-low transition corruption. Print presence explicitly.
        $display("PB_RX %0d %02x %02x %02x %02x %0d %02x",tick,data,alt_data,
          data & 8'h7f,{data[0],data[6:1],data[7]},!(previous_valid && data==previous),
          (previous_valid && previous[7] && !data[7]) ? data^8'h01 : data);
        previous=data;previous_valid=1;received++;
      end
    end
  end

  // A separate corrupted pulse channel serves as the assertion firing control.
  always @(posedge clk) delayed<=fire;
  wire stretched=fire || delayed;
  good_pulse: assert property (@(posedge clk) disable iff(reset) fire |=> !fire)
    else $fatal(1,"PB_ERROR pulse");
  bad_pulse: assert property (@(posedge clk) disable iff(reset) stretched |=> !stretched)
    else $display("PB_STRETCH %0d",tick);
  always @(negedge clk) if(!reset && stretched) $display("PB_WIDE %0d",tick);

  // Independent bit sampler. Wait for a new frame only after sampling stop.
  initial begin
    wait(!reset);
    forever begin
      @(negedge line);
      repeat(8) @(negedge clk);
      for(integer i=0;i<10;i++) begin
        $display("PB_BIT %0d %0d %b",tick,i,line);
        if(i<9) repeat(16) @(negedge clk);
      end
    end
  end

  class send_bytes extends uvm_sequence #(svt_uart_transaction);
    `uvm_object_utils(send_bytes)
    function new(string name="send_bytes");super.new(name);endfunction
    task body();
      svt_uart_transaction item;
      for(int j=0;j<count;j++) begin
        if(j>0) wait(received==j); repeat(offset) @(negedge clk);
        item=svt_uart_transaction::type_id::create("one_frame");
        start_item(item);
        item.packet_count=1;
        item.inter_cycle_delay=0;
        item.payload=new[1];
        item.payload[0]=stimulus[j];
        finish_item(item);
      end
    endtask
  endclass

  class send_test extends uvm_test;
    `uvm_component_utils(send_test)
    svt_uart_agent agent;
    function new(string name="send_test",uvm_component parent=null);super.new(name,parent);endfunction
    function void build_phase(uvm_phase phase);
      svt_uart_agent_configuration cfg;
      super.build_phase(phase);
      cfg=svt_uart_agent_configuration::type_id::create("cfg");
      cfg.is_active=1;cfg.baud_divisor=1;cfg.enable_fractional_brd=0;
      cfg.data_width=svt_uart_configuration::EIGHT_BIT;
      cfg.stop_bit=svt_uart_configuration::ONE_BIT;
      cfg.parity_type=svt_uart_configuration::NO_PARITY;
      cfg.enable_rts_cts_handshake=0;cfg.enable_dtr_dsr_handshake=0;cfg.enable_tx_rx_handshake=0;
      cfg.set_uart_if(bus);
      uvm_config_db#(svt_uart_agent_configuration)::set(this,"agent","cfg",cfg);
      agent=svt_uart_agent::type_id::create("agent",this);
    endfunction
    task run_phase(uvm_phase phase);
      send_bytes seq;
      phase.raise_objection(this);
      repeat(8) @(negedge clk);
      reset=0;
      repeat(40) @(negedge clk);
      seq=new();
      seq.start(agent.sequencer);
      repeat(300+count*(180+offset)) @(posedge clk);
      $display("PB_DONE %0d %0d",count,offset);
      phase.drop_objection(this);
    endtask
  endclass

  initial begin
    if(!$value$plusargs("count=%d",count) || !$value$plusargs("gap=%d",offset))
      $fatal(1,"PB_ERROR arguments");
    $readmemh("input.hex",stimulus);
    run_test("send_test");
  end
  initial #1000000 $fatal(1,"PB_ERROR timeout");
endmodule
