set link_path "* $env(CLASS_DB)"
read_verilog mapped.v
current_design bridge
if {![link_design bridge]} {exit 1}
create_clock -name sample -period @PERIOD@ [get_ports clk]
puts "PB_CLOCK [get_attribute [get_clocks sample] period]"
puts "PB_FLOPS [sizeof_collection [all_registers -edge_triggered]]"
proc inspect_paths {phase} {
    update_timing
    foreach port {a b y z} {
        foreach delay {min max} {
            if {$port == "a" || $port == "b"} {
                set paths [get_timing_paths -from [get_ports $port] -delay_type $delay -max_paths 1]
            } else {
                set paths [get_timing_paths -to [get_ports $port] -delay_type $delay -max_paths 1]
            }
            if {[sizeof_collection $paths] != 1} {exit 2}
            set start [get_object_name [get_attribute $paths startpoint]]
            set end [get_object_name [get_attribute $paths endpoint]]
            set margin [get_attribute $paths slack]
            puts "PB_PATH $phase $port $delay $start $end $margin"
        }
    }
}
set_input_delay -clock sample 0 [get_ports {a b}]
set_output_delay -clock sample 0 [get_ports {y z}]
inspect_paths zero
remove_input_delay [get_ports {a b}]
remove_output_delay [get_ports {y z}]
source selected.sdc
inspect_paths delivered
puts "PB_DONE"
exit
