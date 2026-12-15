module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);

logic [31:0] reg0;
logic [31:0] reg1;
logic [2:0] wait_count;
localparam IDLE = 3'd0;
localparam WAIT1 = 3'd1;
localparam WAIT2 = 3'd2;
localparam WAIT3 = 3'd3;
localparam COMPLETE = 3'd4;

always_comb begin
 prdata = 32'h00000000;
 pready = 1'b0;
 pslverr = 1'b0;
 if (wait_count == 3'd3) begin
  pready = 1'b1;
  if (paddr == 32'h00000020) begin
   prdata = reg0;
  end else if (paddr == 32'h0000002c) begin
   prdata = reg1;
  end
  pslverr = !((paddr == 32'h00000020) || (paddr == 32'h0000002c));
 end
end

always_ff @(posedge clk) begin
 if (!rst_n) begin
  reg0 <= 32'h12345678;
  reg1 <= 32'haabbccdd;
  wait_count <= IDLE;
 end else begin
  case (wait_count)
   IDLE: begin
    if (psel && penable) wait_count <= WAIT1;
   end
   WAIT1: wait_count <= WAIT2;
   WAIT2: wait_count <= WAIT3;
   WAIT3: wait_count <= IDLE;
   default: wait_count <= IDLE;
  endcase
  if (wait_count == 3'd3) begin
   if (pwrite) begin
    if (paddr == 32'h00000020) begin
     if (pstrb[0]) reg0[7:0]   <= pwdata[7:0];
     if (pstrb[1]) reg0[15:8]  <= pwdata[15:8];
     if (pstrb[2]) reg0[23:16] <= pwdata[23:16];
     if (pstrb[3]) reg0[31:24] <= pwdata[31:24];
    end else if (paddr == 32'h0000002c) begin
     if (pstrb[0]) reg1[7:0]   <= pwdata[7:0];
     if (pstrb[3]) reg1[31:24] <= pwdata[31:24];
    end
   end
  end
 end
end
endmodule
