module bridge(
 input logic clk,
 input logic rst_n,
 input logic hsel,
 input logic [1:0] htrans,
 input logic [31:0] haddr,
 input logic [31:0] hwdata,
 input logic hwrite,
 input logic [2:0] hsize,
 output logic hreadyout,
 output logic hresp,
 output logic [31:0] hrdata,
 output logic psel,
 output logic penable,
 output logic pwrite,
 output logic [31:0] paddr,
 output logic [31:0] pwdata,
 output logic [3:0] pstrb,
 output logic [2:0] pprot,
 input logic pready,
 input logic pslverr,
 input logic [31:0] prdata);
 localparam logic[31:0] BASE=32'h0000100c;
 localparam logic[32:0] LIMIT=33'd8208;
 localparam bit SUBWORD=1,REGISTER_DATA=1;
 localparam int FAULT=0;
 typedef enum logic[2:0]{IDLE,CAPTURE,SETUP,ACCESS,DONE,ERR_LOW,ERR_HIGH} state_t;
 state_t state;
 logic[31:0] addr_q,data_q,read_q;logic write_q;logic[3:0]strb_q;
 function automatic logic legal(input logic[31:0]a,input logic[2:0]s);
  logic[32:0] ending;
  ending={1'b0,a}+(33'd1<<s);
  return s<=2 && (SUBWORD || s==2) && ((a & ((32'd1<<s)-1))==0)
    && a>=BASE && ending<=LIMIT;
 endfunction
 task automatic accept_address;
  logic[3:0]mask;
  if(hsel && htrans[1]) begin
   if(!legal(haddr,hsize)) state<=ERR_LOW;
   else begin
    addr_q<=BASE + ((haddr-BASE)&32'hfffffffc);
    write_q<=hwrite;
    mask=((4'b1<<(1<<hsize))-1)<<haddr[1:0];
    strb_q<=hwrite?((FAULT==2)?4'hf:mask):4'h0;
    state<=REGISTER_DATA?CAPTURE:SETUP;
   end
  end else state<=IDLE;
 endtask
 always_comb begin
  psel=state==SETUP || state==ACCESS;penable=state==ACCESS;
  paddr=addr_q;pwrite=write_q;pstrb=strb_q;pprot=0;
  pwdata=(state==SETUP && !REGISTER_DATA)?hwdata:data_q;
  // AHB inactive lanes may be unknown; APB output lanes must be defined.
  if(FAULT!=6)for(int lane=0;lane<4;lane++)if(!strb_q[lane])pwdata[8*lane+:8]=0;
  hreadyout=state==IDLE || state==DONE || state==ERR_HIGH;
  hresp=state==ERR_LOW || state==ERR_HIGH;
  hrdata=read_q ^ ((FAULT==5)?32'd1:32'd0);
 end
 always_ff @(posedge clk) begin
  if(!rst_n && FAULT==7 && state==ACCESS)begin state<=state;end
  else if(!rst_n && FAULT==11 && state==DONE)begin state<=SETUP;end
  else if(!rst_n) begin state<=IDLE;addr_q<=0;data_q<=0;read_q<=0;write_q<=0;strb_q<=0;end
  else case(state)
   IDLE:accept_address();
   DONE,ERR_HIGH:if(FAULT==8)state<=IDLE;else accept_address();
   CAPTURE:begin data_q<=hwdata;state<=SETUP;end
   SETUP:begin if(!REGISTER_DATA)data_q<=hwdata;state<=ACCESS;end
   ACCESS:if(pready || FAULT==3)begin
    read_q<=prdata;
    if(FAULT==10 ? addr_q==(8208-32'h0000100c-4) : (pslverr && FAULT!=4))state<=ERR_LOW;else state<=DONE;
   end
   ERR_LOW:state<=ERR_HIGH;
   default:state<=IDLE;
  endcase
 end
endmodule
