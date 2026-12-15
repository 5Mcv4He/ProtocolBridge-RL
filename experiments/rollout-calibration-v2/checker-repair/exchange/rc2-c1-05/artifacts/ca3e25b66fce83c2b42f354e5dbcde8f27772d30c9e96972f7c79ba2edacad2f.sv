module fifo_checker(input logic clk,rst_n,push,pop,
 input logic [7:0] push_id,pop_id,output logic error);
  logic [7:0] entries [0:4];
  logic [2:0] head,tail,count;

  always_ff @(posedge clk) begin
    if(!rst_n) begin
      head<=3'd0;
      tail<=3'd0;
      count<=3'd0;
      error<=1'b0;
    end
    else if(!error) begin
      if((pop && count==3'd0) ||
         (push && !pop && count==3'd5) ||
         (pop && count!=3'd0 && pop_id!=entries[head])) begin
        error<=1'b1;
      end
      else begin
        if(push) begin
          entries[tail]<=push_id;
          tail<=(tail==3'd4)?3'd0:tail+3'd1;
        end
        if(pop)
          head<=(head==3'd4)?3'd0:head+3'd1;
        case({push,pop})
          2'b10: count<=count+3'd1;
          2'b01: count<=count-3'd1;
          default: count<=count;
        endcase
      end
    end
  end
endmodule
