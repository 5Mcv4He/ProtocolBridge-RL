`timescale 1ns/1ps
// Independent finite master. SDATA changes 100 ns after an outgoing clock rise.
// Sample only the DUT's external pins. Slots 0..8 are MSB-first data and odd parity.
module tb;
  bit clk, rst_n, sclk, master, drive;
  wire oe, d;
  tri line;
  assign line = drive ? master : 1'bz;
  assign line = oe ? d : 1'bz;
  wire sense = (line === 1'b1);
  always #1 clk = !clk;
  rffe_register dut(clk, rst_n, sclk, sense, d, oe);
  integer clashes = 0;
  always @(posedge clk) if (rst_n && drive && oe !== 0) clashes = clashes + 1;
  task automatic send(input bit v);
    sclk=1; #100; master=v; #400; sclk=0; #500;
  endtask
  task automatic park;
    master=0; #50; sclk=1; #500; sclk=0; #10; drive=0; #490;
  endtask
  task automatic start(input bit rd, input logic[3:0] address);
    logic[11:0] cmd;
    integer j;
    cmd = {4'h1,rd ? 4'h6 : 4'h4,address};
    #2500;
    if (oe !== 0) clashes = clashes + 1;
    drive=1; master=1; #450; master=0; #500;
    for(j=11;j>=0;j=j-1) send(cmd[j]);
    send(~^cmd);
  endtask
  task automatic write_byte(input logic[3:0] address,input logic[7:0] data);
    integer j;
    start(0,address);
    for(j=7;j>=0;j=j-1) send(data[j]);
    send(~^data);
    park();
  endtask
  task automatic read_byte(input logic[3:0] address);
    integer j;
    start(1,address);
    park();
    for(j=0;j<9;j=j+1) begin
      sclk=1; #500; sclk=0;
      $display("PIN %d %d %b %b",address,j,oe,line);
      #500;
    end
    sclk=1; #0.002;
    $display("PIN %d 9 %b %b",address,oe,line);
    #499.998; sclk=0; #13;
    $display("PIN %d 10 %b %b",address,oe,line);
    #487;
  endtask
  task automatic reset;
    rst_n=0; #152; rst_n=1;
  endtask
  initial begin
    reset();
    read_byte(1);
    write_byte(1,8'hb5);
    write_byte(14,8'h69);
    read_byte(1);
    read_byte(14);
    read_byte(0);
    reset();
    read_byte(1);
    #2500; $display("DONE %d", clashes); $finish;
  end
endmodule
