module target(input logic clk,rst_n,sleep_req,idle,power_good,
              output logic enable, output logic clamp, output logic save, output logic restore);
logic off, ramp, on, drain, isolate;
always_ff @(posedge clk) begin
  off <= !rst_n || isolate || (off && sleep_req);
  ramp <= rst_n && ((off && !sleep_req) || (!power_good && !off && !isolate));
  restore <= rst_n && ramp && power_good;
  on <= rst_n && power_good && (restore || (!sleep_req && (on || drain)));
  drain <= rst_n && power_good && sleep_req && (on || (drain && !idle));
  save <= rst_n && drain && power_good && idle && sleep_req;
  isolate <= rst_n && power_good && save;
end
assign enable = !off;
assign clamp = off | ramp | save | isolate | restore;
endmodule
