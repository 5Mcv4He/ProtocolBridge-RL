module rffe_register(
  input  logic clk,
  input  logic rst_n,
  input  logic sclk,
  input  logic sdata,
  output logic sdata_out,
  output logic sdata_oe
);

  logic sclk_q;
  logic [7:0] regs [0:15];

  logic [3:0] state;
  logic [4:0] count;
  logic [3:0] addr;
  logic [8:0] shift;
  logic parity;
  logic [8:0] tx_shift;
  logic [3:0] tx_count;

  localparam [3:0] ST_IDLE       = 4'd0;
  localparam [3:0] ST_CMD        = 4'd1;
  localparam [3:0] ST_WRITE_DATA = 4'd2;
  localparam [3:0] ST_WRITE_PAR  = 4'd3;
  localparam [3:0] ST_WPARK      = 4'd4;
  localparam [3:0] ST_READ_PARK  = 4'd5;
  localparam [3:0] ST_READ_DATA  = 4'd6;
  localparam [3:0] ST_READ_PAR   = 4'd7;
  localparam [3:0] ST_READ_PARK2 = 4'd8;

  integer i;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sclk_q    <= 1'b0;
      state     <= ST_IDLE;
      count     <= 5'd0;
      addr      <= 4'd0;
      shift     <= 9'd0;
      parity    <= 1'b0;
      tx_shift  <= 9'd0;
      tx_count  <= 4'd0;
      sdata_out <= 1'b0;
      sdata_oe  <= 1'b0;
      for (i = 0; i < 16; i = i + 1)
        regs[i] <= 8'd0;
    end else begin
      sclk_q <= sclk;

      // Register and input capture.
      if (sclk_q && !sclk) begin
        case (state)
          ST_IDLE: begin
            state  <= ST_CMD;
            count  <= 5'd2;
            shift  <= {8'b0, sdata};
            parity <= sdata;
          end

          ST_CMD: begin
            shift  <= {shift[7:0], sdata};
            parity <= parity ^ sdata;
            if (count == 5'd13) begin
              // The command/address byte is in shift before the parity bit is
              // shifted into the history register.
              addr  <= shift[3:0];
              count <= 5'd0;
              if (shift[7:0] >= 8'h40 && shift[7:0] <= 8'h4f)
                state <= ST_WRITE_DATA;
              else if (shift[7:0] >= 8'h60 && shift[7:0] <= 8'h6f)
                state <= ST_READ_PARK;
              else
                state <= ST_IDLE;
            end else begin
              count <= count + 5'd1;
            end
          end

          ST_WRITE_DATA: begin
            shift  <= {shift[7:0], sdata};
            parity <= parity ^ sdata;
            if (count == 5'd9) begin
              state <= ST_WRITE_PAR;
              count <= 5'd0;
            end else begin
              count <= count + 5'd1;
            end
          end

          ST_WRITE_PAR: begin
            parity <= parity ^ sdata;
            if ((parity ^ sdata) == 1'b1)
              regs[addr] <= shift[7:0];
            state <= ST_WPARK;
          end

          ST_WPARK: state <= ST_IDLE;

          ST_READ_PARK: begin
            tx_shift  <= {regs[addr], ^regs[addr]};
            sdata_out <= regs[addr][7];
            sdata_oe  <= 1'b1;
            tx_count  <= 4'd0;
            state     <= ST_READ_DATA;
          end

          ST_READ_DATA: begin
            if (tx_count == 4'd7) begin
              // After the eighth data bit has been sampled, the next value is
              // the odd parity bit.
              sdata_out <= ^regs[addr];
              state     <= ST_READ_PAR;
              tx_count  <= 4'd0;
            end else begin
              sdata_out <= tx_shift[7];
              tx_shift  <= {tx_shift[7:0], 1'b0};
              tx_count  <= tx_count + 4'd1;
            end
          end

          ST_READ_PAR: begin
            sdata_out <= 1'b0;
            state     <= ST_READ_PARK2;
          end

          ST_READ_PARK2: begin
            sdata_out <= 1'b0;
            sdata_oe  <= 1'b0;
            state     <= ST_IDLE;
          end

          default: begin
            state <= ST_IDLE;
            sdata_oe <= 1'b0;
            sdata_out <= 1'b0;
          end
        endcase
      end

      // Serial input must be sampled on the falling edge.  Output changes are
      // also made only at a falling edge so they are stable at the following
      // rising edge and remain stable until the next falling edge.
    end
  end

endmodule
