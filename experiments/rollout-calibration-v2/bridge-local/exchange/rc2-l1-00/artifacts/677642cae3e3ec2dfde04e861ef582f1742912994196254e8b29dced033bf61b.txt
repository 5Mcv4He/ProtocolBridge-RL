// Project-owned finite converter.
module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic psel,penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic pready,pslverr,input logic[31:0]prdata);

 localparam logic[31:0] BASE  = 32'h0000100c;
 localparam logic[31:0] LIMIT = 32'h00002010;

 typedef enum logic[2:0] {
  IDLE,
  CAPTURE,
  SETUP,
  ACCESS,
  DONE,
  ERR_LOW,
  ERR_HIGH
 } state_t;

 state_t state;
 logic [31:0] addr_q;
 logic [31:0] data_q;
 logic [31:0] read_q;
 logic        write_q;
 logic [3:0]  strb_q;

 function automatic logic legal(input logic [31:0] a,
                                input logic [2:0]  s);
  logic [32:0] ending;
  logic [31:0] size_mask;
  begin
   if (s != 3'd0 && s != 3'd1 && s != 3'd2) begin
    legal = 1'b0;
   end else begin
    size_mask = (32'd1 << s) - 32'd1;
    ending = {1'b0, a} + {30'd0, (1 << s)};
    legal = ((a & size_mask) == 32'd0) &&
            (a >= BASE) && (ending <= {1'b0, LIMIT});
   end
  end
 endfunction

 task automatic accept_address;
  logic [3:0] mask;
  begin
   if (hsel && htrans[1]) begin
    if (!legal(haddr, hsize)) begin
     state <= ERR_LOW;
    end else begin
     addr_q <= ((haddr - BASE) & 32'hfffffffc);
     write_q <= hwrite;
     mask = ((4'b0001 << (1 << hsize)) - 4'b0001) << haddr[1:0];
     strb_q <= hwrite ? mask : 4'b0000;
     state <= CAPTURE;
    end
   end else begin
    state <= IDLE;
   end
  end
 endtask

 always_comb begin
  psel = (state == SETUP) || (state == ACCESS);
  penable = (state == ACCESS);
  paddr = addr_q;
  pwrite = write_q;
  pstrb = strb_q;
  pprot = 3'b000;

  pwdata = data_q;
  // Unselected write lanes have defined values and no update semantics.
  for (int lane = 0; lane < 4; lane++) begin
   if (!strb_q[lane]) pwdata[8*lane +: 8] = 8'h00;
  end

  hreadyout = (state == IDLE) || (state == DONE) || (state == ERR_HIGH);
  hresp = (state == ERR_LOW) || (state == ERR_HIGH);
  hrdata = read_q;
 end

 always_ff @(posedge clk) begin
  if (!rst_n) begin
   state <= IDLE;
   addr_q <= 32'd0;
   data_q <= 32'd0;
   read_q <= 32'd0;
   write_q <= 1'b0;
   strb_q <= 4'b0000;
  end else begin
   case (state)
    IDLE: begin
     accept_address();
    end

    CAPTURE: begin
     data_q <= hwdata;
     state <= SETUP;
    end

    SETUP: begin
     state <= ACCESS;
    end

    ACCESS: begin
     if (pready) begin
      read_q <= prdata;
      if (pslverr) begin
       state <= ERR_LOW;
      end else begin
       state <= DONE;
      end
     end
    end

    DONE: begin
     accept_address();
    end

    ERR_LOW: begin
     state <= ERR_HIGH;
    end

    ERR_HIGH: begin
     accept_address();
    end

    default: begin
     state <= IDLE;
    end
   endcase
  end
 end

endmodule
