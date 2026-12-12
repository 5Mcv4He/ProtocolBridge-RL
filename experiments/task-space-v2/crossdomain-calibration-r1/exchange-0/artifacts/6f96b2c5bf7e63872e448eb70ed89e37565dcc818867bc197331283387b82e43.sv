module bridge(
 input logic clk,rst_n,psel,penable,pwrite,
 input logic [31:0] paddr,pwdata,input logic [3:0] pstrb,
 output logic [31:0] prdata,output logic pready,pslverr
);
logic [31:0] rw, ro1, ro2;
logic wait_q;
logic sel40, sel48, sel104;

assign sel40  = (paddr == 32'h00000040);
assign sel48  = (paddr == 32'h00000048);
assign sel104 = (paddr == 32'h00000104);

wire access = psel && penable;

always_ff @(posedge clk) begin
  if (!rst_n) begin
    rw   <= 32'h31415926;
    ro1  <= 32'h99887766;
    ro2  <= 32'h12348765;
    wait_q <= 1'b0;
  end else begin
    wait_q <= access && !wait_q;
    if (access && wait_q) begin
      if (pwrite && sel40) begin
        for (int i = 0; i < 32; i++) begin
          if (pstrb[i/8]) rw[i] <= pwdata[i];
        end
      end
    end
  end
end

always_comb begin
  pready  = 1'b0;
  pslverr = 1'b0;
  prdata  = 32'h0;
  if (access) begin
    pready = wait_q;
    if (sel40)       prdata = rw;
    else if (sel48)  prdata = ro1;
    else if (sel104) prdata = ro2;
    else begin
      prdata  = 32'h0;
      pslverr = wait_q;
    end
  end
end
endmodule
