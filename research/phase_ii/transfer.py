"""Challenge accepted AHB control vs live IDLE pins. Isolated and write-to-read transfers."""
import re
from pathlib import Path

from task_families.ahb_to_apb_v1 import generate
from verification_components.ahb_source_v2 import source_policy
from .challenge import bench, require


def contract(task, text):
    match = re.search(r'Aperture: \[0x([0-9a-f]+), .*?byte size (\d+).*?bytes: (\[.*?\])',text)
    require(match is not None, 'Missing aperture')
    c = dict(task_id=task, base=int(match[1],16), size=int(match[2]),
             transfer_bytes=[int(v) for v in match[3][1:-1].split(',')],delivery='rtl_implementation')
    generate.validate(c)
    require(generate.spec(c)==text, 'AHB spec drift')
    return c


def transactions(c, enhanced=True):
    for width in c['transfer_bytes']:
        for offset in sorted({0, 4-width, c['size']-width}):
            lanes = sum(1 << (byte%4) for byte in range(offset,offset+width))
            for write in (0,1):
                for wait in (0,7):
                    for inject in (0,1):
                        for flip in (0,1):
                            yield (c['base']+offset, {1:0,2:1,4:2}[width], write,
                                   offset//4*4,lanes,0xd37804ab ^ offset,wait,inject,flip,0,int(enhanced))
    if enhanced:
        # Nonzero write followed by an IDLE address phase, then a read.
        # This task explicitly requires write-data stability through Access.
        for follow in (0,1):
            yield (c['base'],2,1-follow,0,15,0x13572468,1,0,1,follow,0)


def assemble(row, text, enhanced=True):
    c = contract(row['task'],text)
    tb = Path(__file__).with_name('ahb.sv').read_text()
    controls = dict(reference=generate.reference(c),alternate=generate.reference(c,True))
    for label,number in [('address',1),('early',3),('error',4),('readback',5)]:
        controls[label] = generate.reference(c,fault=number)
    if 1 in c['transfer_bytes']:
        controls['strobe'] = generate.reference(c,fault=2)
    ref = controls['reference']
    require(ref.count('pwrite=write_q;')==1,'Direction injection site')
    controls['live_direction'] = ref.replace('pwrite=write_q;','pwrite=hwrite;')
    if enhanced and 1 in c['transfer_bytes']:
        controls['undefined_lanes'] = generate.reference(c,fault=6)
    return bench(transactions(c,enhanced),(32,3,1,32,4,32,4,1,1,1,1),tb),controls,source_policy
