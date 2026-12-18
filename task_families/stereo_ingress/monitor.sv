// First run consecutive serial edges. Then exercise the control bus in isolation.
module monitor;
  reg [25:0] rows[0:N_ROWS-1];
  reg [12:0] injected;
  reg sd, expect_full;
  reg [2:0] expected;
  reg [7:0] expect_word;
  reg full, pending, live, saved, previous;
  reg [7:0] shifter, mailbox_word;
  integer i;
  wire rst = injected[12];
  wire take = injected[3];
  wire [12:0] in_bus = (i < N_TRACE) ?
    {injected[12:9],previous,injected[7],saved,live,full,take,injected[2],pending,injected[0]} : injected;
  wire [2:0] actual;
  policy u(in_bus[12],in_bus[11],in_bus[10],in_bus[9],in_bus[8],
           in_bus[7],in_bus[6],in_bus[5],in_bus[4],in_bus[3],in_bus[2],
           in_bus[1],in_bus[0],actual[2],actual[1],actual[0]);
  initial begin
    $readmemb("input.mem",rows);
    full=0; pending=0; live=0; saved=0; previous=0; shifter=0; mailbox_word=0;
    for(i=0;i<N_ROWS;i=i+1) begin
      {injected,sd,expected,expect_full,expect_word}=rows[i];
      #1;
      if (in_bus!==injected || ^actual===1'bx) $fatal(1,"Harness state drift");
      if (actual!==expected) begin
        if (i<N_TRACE) $display("DIFF %0d serial %h %h",i,expected,actual);
        else $display("DIFF %0d isolated %h %h",i,expected,actual);
        $finish;
      end
      if(i<N_TRACE) begin
        previous=injected[9]; saved=actual[2]; pending=actual[0];
        if (rst) begin full=0; live=0; shifter=0; end
        else begin
          if (injected[11]) live=1;
          shifter={shifter[6:0],sd};
          if(take) full=0;
          if(actual[1]) begin full=1; mailbox_word=shifter; end
        end
        if (full!==expect_full || (full && mailbox_word!==expect_word))
          $fatal(1,"Unexpected payload");
      end
    end
    $display("COMPLETE N_ROWS"); $finish;
  end
endmodule
