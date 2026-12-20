module target(input logic clk,rst_n,sleep_req,idle,power_good,
              output logic enable, output logic clamp, output logic save, output logic restore);
// state
localparam OFF=0,RAMP=1,RESTORE=2,RUN=3,DRAIN=4,SAVE=5,ISOLATE=6;
logic [2:0] state;
// behavior
always_ff @(posedge clk)
  if (!rst_n) state <= OFF;
  else case (state)
    OFF: if (!sleep_req) state <= RAMP;
    RAMP: if (power_good) state <= RESTORE;
    RESTORE: if (!power_good) state <= RAMP; else state <= RUN;
    RUN: if (!power_good) state <= RAMP; else if (sleep_req) state <= DRAIN;
    DRAIN: if (!sleep_req) state <= power_good ? RUN : RAMP;
           else if (!power_good) state <= RAMP;
           else if (idle) state <= SAVE;
    SAVE: state <= power_good ? ISOLATE : RAMP;
    default: state <= OFF;
  endcase
assign enable = state != OFF;
assign clamp = state != RUN && state != DRAIN;
assign save = state == SAVE;
assign restore = state == RESTORE;
endmodule
