module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic[1:0]psel,output logic penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic[1:0]pready,pslverr,input logic[1:0][31:0]prdata);

  typedef enum logic [2:0] {
    S_IDLE, S_SETUP, S_ACCESS, S_RETIRE, S_ERR1, S_ERR2
  } state_t;
  state_t state;

  function automatic logic [31:0] word_address(input logic [31:0] a);
    word_address = {a[31:2], 2'b00};
  endfunction

  function automatic logic [3:0] make_strb(input logic [2:0] sz,
                                            input logic [1:0] lo);
    begin
      case (sz)
        3'd1: make_strb = 4'b0001 << lo;
        3'd2: make_strb = 4'b0011 << lo;
        default: make_strb = 4'b1111;
      endcase
    end
  endfunction

  logic [1:0] dec_target;
  logic [1:0] dec_lo;
  logic [31:0] dec_addr;
  logic dec_fits;

  always_comb begin
    dec_lo = haddr[1:0];
    dec_addr = word_address(haddr);
    dec_fits = 1'b0;
    if (hsize == 3'd1)
      dec_fits = 1'b1;
    else if (hsize == 3'd2)
      dec_fits = (haddr[1:0] <= 2'd2);
    else if (hsize == 3'd4)
      dec_fits = (haddr[1:0] == 2'd0);

    dec_target = 2'd0;
    if (dec_fits) begin
      if (haddr >= 32'h0000100c && haddr < 32'h00001020)
        dec_target = 2'd1;
      else if (haddr >= 32'h0000200c && haddr < 32'h00002028)
        dec_target = 2'd2;
    end
  end

  logic [1:0] target_q;
  logic write_q;
  logic [31:0] paddr_q;
  logic [3:0] strb_q;
  logic error_q;
  logic [31:0] read_q;
  logic selected_ready;
  logic selected_error;
  logic [31:0] selected_rdata;

  always_comb begin
    selected_ready = 1'b0;
    selected_error = 1'b0;
    selected_rdata = 32'd0;
    case (target_q)
      2'd1: begin
        selected_ready = pready[0];
        selected_error = pslverr[0];
        selected_rdata = prdata[0];
      end
      2'd2: begin
        selected_ready = pready[1];
        selected_error = pslverr[1];
        selected_rdata = prdata[1];
      end
      default: begin
        selected_ready = 1'b0;
        selected_error = 1'b0;
        selected_rdata = 32'd0;
      end
    endcase
  end

  always_comb begin
    hreadyout = 1'b1;
    hresp = 1'b0;
    hrdata = 32'd0;
    psel = 2'b00;
    penable = 1'b0;
    pwrite = 1'b0;
    paddr = 32'd0;
    pwdata = 32'd0;
    pstrb = 4'b0000;
    pprot = 3'b000;

    case (state)
      S_SETUP: begin
        hreadyout = 1'b0;
        psel = (target_q == 2'd1) ? 2'b01 : 2'b10;
        pwrite = write_q;
        paddr = paddr_q;
        pwdata = hwdata;
        pstrb = write_q ? strb_q : 4'b0000;
      end
      S_ACCESS: begin
        hreadyout = 1'b0;
        psel = (target_q == 2'd1) ? 2'b01 : 2'b10;
        penable = 1'b1;
        pwrite = write_q;
        paddr = paddr_q;
        pwdata = hwdata;
        pstrb = write_q ? strb_q : 4'b0000;
      end
      S_RETIRE: begin
        hreadyout = 1'b1;
        hresp = error_q;
        hrdata = (write_q || error_q) ? 32'd0 : read_q;
      end
      S_ERR1: begin
        hreadyout = 1'b0;
        hresp = 1'b1;
      end
      S_ERR2: begin
        hreadyout = 1'b1;
        hresp = 1'b1;
      end
      default: hreadyout = 1'b1;
    endcase
  end

  task automatic accept_request;
    begin
      paddr_q <= dec_addr;
      write_q <= hwrite;
      strb_q <= make_strb(hsize, dec_lo);
      error_q <= 1'b0;
      read_q <= 32'd0;
      if (dec_target == 2'd1) begin
        target_q <= 2'd1;
        state <= S_SETUP;
      end else if (dec_target == 2'd2) begin
        target_q <= 2'd2;
        state <= S_SETUP;
      end else begin
        target_q <= 2'd0;
        state <= S_ERR1;
      end
    end
  endtask

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state <= S_IDLE;
      target_q <= 2'd0;
      write_q <= 1'b0;
      paddr_q <= 32'd0;
      strb_q <= 4'b0000;
      error_q <= 1'b0;
      read_q <= 32'd0;
    end else begin
      case (state)
        S_IDLE: if (hsel && htrans[1]) accept_request();
        S_SETUP: state <= S_ACCESS;
        S_ACCESS: if (selected_ready) begin
          error_q <= selected_error;
          if (!write_q && !selected_error) read_q <= selected_rdata;
          state <= S_RETIRE;
        end
        S_RETIRE: if (hsel && htrans[1]) accept_request(); else state <= S_IDLE;
        S_ERR1: state <= S_ERR2;
        S_ERR2: if (hsel && htrans[1]) accept_request(); else state <= S_IDLE;
        default: state <= S_IDLE;
      endcase
    end
  end
endmodule
