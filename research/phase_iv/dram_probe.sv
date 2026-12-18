`define MC test_top.dfi_match_freq_if
module dram_capture;
 integer n = 0;
 always @(posedge `MC.dfi_clk) begin
   if (n < 16384) $display("D %0d %b %b %b%b%b %h %h %h %h %h %h %h %h",
     n, `MC.dfi_reset_n_p,`MC.dfi_cs_p,`MC.dfi_ras_n_p,`MC.dfi_cas_n_p,`MC.dfi_we_n_p,
     `MC.dfi_bank_p,`MC.dfi_address_p,`MC.dfi_wrdata_en_p,`MC.dfi_rddata_en_p,
     `MC.dfi_rddata_valid_w,`MC.dfi_wrdata_p,`MC.dfi_rddata_w,`MC.dfi_wrdata_mask_p);
   n=n+1;
 end
 final $display("DRAM_END %0d",n);
endmodule
bind test_top dram_capture sampled();
`undef MC
