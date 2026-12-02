"""Versioned grading adaptation of the qualified interface ledger.

The historical control template remains byte-identical. Every adaptation has
an exact anchor; changes to the base cannot silently delete an obligation.
"""
from pathlib import Path


def render(count):
    if type(count) is not int or not 16 <= count <= 160:
        raise ValueError('Bounded active request count required')
    source = Path(__file__).with_name('tb.sv.in').read_text()
    patches = [
        ('@COUNT@', str(count)),
        ('int ops[N],sizes[N],maps[N],errors[N];', 'int ops[N],sizes[N],maps[N],errors[N],waits[N];'),
        ('errors[i],reads[i]);', 'errors[i],reads[i],waits[i]);'),
        ('%d %h %d %h %d %h %h %d %h\\n', '%d %h %d %h %d %h %h %d %h %d\\n'),
        ('if(n!=9)', 'if(n!=10)'),
        ('target_wait=reset_exercise?4:identity%3;', 'target_wait=reset_exercise?4:waits[identity];'),
        ('bit[3:0] response_seen[bit[31:0]];', 'bit[3:0] response_seen[bit[31:0]]; bit[7:0] wait_seen=0;'),
        ('response_seen.delete();', 'response_seen.delete();wait_seen=0;'),
        ('apb_count++;apb_for_request++;in_access=0;', 'wait_seen[access_waits]=1;apb_count++;apb_for_request++;in_access=0;'),
        ('  contrast_addresses=0;', '  if(tb.wait_seen!==8\'hff)`uvm_fatal("PB_INFRA","Incomplete wait-boundary activity")\n  $display("PB_A2P_WAIT_BINS mask=%02h",tb.wait_seen);\n  contrast_addresses=0;'),
        ('required_apb+=maps[i];required_errors+=errors[i];',
         'if(waits[i]<0 || waits[i]>7)`uvm_fatal("PB_INFRA","Wait input outside contract")\n   required_apb+=maps[i];required_errors+=errors[i];'),
        ('repeat(10000)@(posedge clk);$display("PB_A2P_TIMEOUT");',
         'repeat(10000)@(posedge clk);$display("PB_A2P_TIMEOUT accepted=%0d completed=%0d",accepted,completed);'),
    ]
    for old, new in patches:
        if source.count(old) != 1:
            raise ValueError('Checker adaptation anchor changed')
        source = source.replace(old, new, 1)
    return source
