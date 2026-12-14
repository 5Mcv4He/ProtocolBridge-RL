module bridge(
 input logic clk,rst_n,hsel,input logic[1:0]htrans,
 input logic[31:0]haddr,hwdata,input logic hwrite,input logic[2:0]hsize,
 output logic hreadyout,hresp,output logic[31:0]hrdata,
 output logic[2:0]psel,output logic penable,pwrite,output logic[31:0]paddr,pwdata,
 output logic[3:0]pstrb,output logic[2:0]pprot,
 input logic[2:0]pready,pslverr,input logic[2:0][31:0]prdata);

  typedef enum logic [2:0] {
    ST_IDLE,
    ST_APB_SETUP,
    ST_APB_ACCESS,
    ST_RSP_OK,
    ST_ERR1,
    ST_ERR2
  } state_t;

  state_t state;
  logic [2:0]  target;
  logic [31:0] saved_word_addr;
  logic        write_q;
  logic [31:0] write_data_q;
  logic [3:0]  strb_q;
  logic [31:0] read_data_q;
  logic        keep_data;

  logic [2:0]  sel_target;
  logic [31:0] sel_word_addr;
  logic        sel_valid;
  logic [31:0] sel_delta;

  always_comb begin
    sel_target    = 3'd0;
    sel_word_addr = 32'd0;
    sel_valid     = 1'b0;
    sel_delta     = haddr;

    if ((haddr >= 32'hffff_ffe0) && (haddr <= 32'hffff_fffc)) begin
      sel_valid     = 1'b1;
      sel_target    = 3'd0;
      sel_delta     = haddr - 32'hffff_ffe0;
      sel_word_addr = {sel_delta[31:2], 2'b00};
    end else if ((haddr >= 32'hffff_c004) && (haddr <= 32'hffff_c010)) begin
      sel_valid     = 1'b1;
      sel_target    = 3'd1;
      sel_delta     = haddr - 32'hffff_c004;
      sel_word_addr = {sel_delta[31:2], 2'b00};
    end else if ((haddr >= 32'hffff_d000) && (haddr <= 32'hffff_d03c)) begin
      sel_valid     = 1'b1;
      sel_target    = 3'd2;
      sel_delta     = haddr - 32'hffff_d000;
      sel_word_addr = {sel_delta[31:2], 2'b00};
    end
  end

  always_comb begin
    hreadyout = 1'b1;
    hresp     = 1'b0;
    hrdata    = 32'd0;
    psel      = 3'b000;
    penable   = 1'b0;
    pwrite    = 1'b0;
    paddr     = 32'd0;
    pwdata    = 32'd0;
    pstrb     = 4'b0000;
    pprot     = 3'b000;

    case (state)
      ST_APB_SETUP: begin
        hreadyout    = 1'b0;
        psel[target] = 1'b1;
        penable      = 1'b0;
        pwrite       = write_q;
        paddr        = saved_word_addr;
        pwdata       = write_data_q;
        pstrb        = write_q ? strb_q : 4'b0000;
      end

      ST_APB_ACCESS: begin
        hreadyout    = 1'b0;
        psel[target] = 1'b1;
        penable      = 1'b1;
        pwrite       = write_q;
        paddr        = saved_word_addr;
        pwdata       = write_data_q;
        pstrb        = write_q ? strb_q : 4'b0000;
      end

      ST_RSP_OK: begin
        hreadyout = 1'b1;
        hrdata    = read_data_q;
      end

      ST_ERR1: begin
        hreadyout = 1'b0;
        hresp     = 1'b1;
      end

      ST_ERR2: begin
        hreadyout = 1'b1;
        hresp     = 1'b1;
      end

      default: begin
      end
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state           <= ST_IDLE;
      target          <= 3'd0;
      saved_word_addr <= 32'd0;
      write_q         <= 1'b0;
      write_data_q    <= 32'd0;
      strb_q          <= 4'b0000;
      read_data_q     <= 32'd0;
      keep_data       <= 1'b0;
    end else begin
      case (state)
        ST_IDLE: begin
          keep_data <= 1'b0;
          if (hsel && htrans[1] && hreadyout) begin
            if (sel_valid && (hsize == 3'd2) &&
                (haddr[1:0] == 2'b00)) begin
              target          <= sel_target;
              saved_word_addr <= sel_word_addr;
              write_q         <= hwrite;
              strb_q          <= 4'b1111;
              state           <= ST_APB_SETUP;
            end else begin
              state <= ST_ERR1;
            end
          end
        end

        ST_APB_SETUP: begin
          if (write_q && !keep_data) begin
            write_data_q <= hwdata;
            keep_data    <= 1'b1;
          end
          state <= ST_APB_ACCESS;
        end

        ST_APB_ACCESS: begin
          case (target)
            3'd0: begin
              if (pready[0]) begin
                read_data_q <= prdata[0];
                state <= pslverr[0] ? ST_ERR1 : ST_RSP_OK;
              end
            end
            3'd1: begin
              if (pready[1]) begin
                read_data_q <= prdata[1];
                state <= pslverr[1] ? ST_ERR1 : ST_RSP_OK;
              end
            end
            3'd2: begin
              if (pready[2]) begin
                read_data_q <= prdata[2];
                state <= pslverr[2] ? ST_ERR1 : ST_RSP_OK;
              end
            end
            default: state <= ST_ERR1;
          endcase
        end

        ST_RSP_OK: state <= ST_IDLE;
        ST_ERR1:   state <= ST_ERR2;
        ST_ERR2:   state <= ST_IDLE;
        default:   state <= ST_IDLE;
      endcase
    end
  end
endmodule
