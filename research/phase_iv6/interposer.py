"""Research-only retest. Subtract the aperture base solely at the APB address port."""
from . import handoff
from .coverage import require


def material(c, mode):
    tb, vec, n = handoff.material(c,mode)
    old = "bridge dut(.*);"
    require(tb.count(old)==1, 'Bridge instance drift')
    cut = ("wire [31:0] raw_address;\n"
           "bridge dut(.paddr(raw_address),.*);\n"
           f"assign paddr=raw_address - 32'h{c['base']:08x};")
    return tb.replace(old,cut),vec,n


def jobs(combined,setup):
    # Include the nonmatching address pattern as a specificity control.
    selected = {r['case'] for r in setup if '-' in r['case']}
    require(len(selected)==37, 'Changed selection')
    first = True
    for c,key,label,src,reward in handoff.cases(combined):
        if key not in selected:
            continue
        selected.remove(key)
        if first:
            require(c['base']!=0, 'Cannot observe translation')
            ref = handoff.transfer.generate.reference(c)
            require(ref.count('paddr=addr_q;')==1,'Changed reference')
            yield c,'double_offset',ref
            yield c,'undo_offset',ref.replace('paddr=addr_q;', 'paddr=addr_q+BASE;')
            first = False
        yield c,key,src
    require(not selected, 'Unknown original delivery')
