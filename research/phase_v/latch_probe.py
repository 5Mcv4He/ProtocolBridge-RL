"""Distinguish frontend rejection, retained storage, and pin discrepancies."""
from .symbolic import panel, strip_comments, require, fingerprint

TRIALS = ('vstd-3-v-ee582824534ea6','vstd-4-v-2388b88f02c3c8',
          'vstd-5-v-d41d551b9acacd','vstd-5-v-2388b88f02c3c8')


def script():
    return '''set target_library $env(CLASS_DB)
set link_library "* $target_library"
set a [analyze -format sverilog candidate.sv]
puts "PB_ANALYZE=$a"
if {!$a} {quit}
set e [elaborate target]
if {$e == "0" || $e == ""} {quit}
current_design target
set l [link]
puts "PB_LINK=$l"
if {!$l} {quit}
puts "PB_PRE=[sizeof_collection [all_registers -level_sensitive]]"
create_clock -period 10 [get_ports clk]
set c [compile -map_effort medium]
puts "PB_COMPILE=$c"
if {!$c} {quit}
puts "PB_REGISTERS=[sizeof_collection [all_registers]]"
puts "PB_LATCHES=[sizeof_collection [all_registers -level_sensitive]]"
puts "PB_UNMAPPED=[sizeof_collection [get_cells -hierarchical -filter is_unmapped]]"
puts "PB_DONE=1"
quit
'''


def edited(src):
    require(src.count('always_comb begin')==1,'Unexpected combinational block')
    return src.replace('always_comb begin',"""always_comb begin
    valid_return = 1'b0;
    return_last = 1'b0;""")


def cases():
    jobs = {x.key:x for x in panel() if x.key in TRIALS}
    for key in TRIALS:
        yield key,strip_comments(jobs[key].text)
    case = jobs[TRIALS[0]]
    yield 'defaults',strip_comments(edited(case.text))
    yield 'reference',strip_comments(case.reference(0))
    # Deliberately infer an observable level-sensitive storage element.
    yield 'storage',"""module target(input clk,input a,input en,output reg q,output reg sampled);
always @* if(en) q = a;
always @(posedge clk) sampled <= q;
endmodule
"""
