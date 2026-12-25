# Pre-mapping check only. The trusted launcher binds CLASS_DB and PB_TOP.
set target_library $env(CLASS_DB)
set link_library "* $target_library"
set a [analyze -format sverilog candidate.sv]
puts "PB_ANALYZE=$a"
if {!$a} {quit}
set e [elaborate $env(PB_TOP)]
if {$e == "0" || $e == ""} {quit}
current_design $env(PB_TOP)
set l [link]
puts "PB_LINK=$l"
if {!$l} {quit}
puts "PB_DESIGN=[check_design]"
puts "PB_LATCHES=[sizeof_collection [all_registers -level_sensitive]]"
puts "PB_FLOPS=[sizeof_collection [all_registers -edge_triggered]]"
puts "PB_DONE=1"
quit
