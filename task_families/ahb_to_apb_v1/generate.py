"""Materialize a finite AHB-Lite/APB4 candidate; generation is not admission."""
import argparse
import hashlib
import json
from pathlib import Path
from .contract import validate, map_request, obligations

HERE = Path(__file__).parent
PRODUCER_FILES = ("__init__.py", "contract.py", "generate.py", "bridge.sv.in", "tb.sv.in")


def reference(c, registered=False, fault=0):
    text = (HERE / 'bridge.sv.in').read_text()
    values = dict(BASE="32'h%08x" % c['base'], LIMIT=c['base'] + c['size'],
                  SUBWORD=int(len(c['transfer_bytes']) > 1), REGISTER_DATA=int(registered), FAULT=fault)
    for key, value in values.items():
        text = text.replace('@' + key + '@', str(value))
    return text


def vectors(c):
    """Independent byte-store oracle; APB target uses a separate word-store model.

Response injection is independent of address; each endpoint receives successful
and failed reads and writes. Failed writes must not update storage.
The directed sequence is deterministic; later random inputs are additional tests.
"""
    base, size = c['base'], c['size']
    offsets = sorted(set([0, 4, size // 2 // 4 * 4, size - 8, size - 4]))
    offsets = [x for x in offsets if 0 <= x < size]
    requests = []
    for i, off in enumerate(offsets):
        requests += [(True, base + off, 4, (0xA159C306 ^ (i * 0x1234)) & 0xffffffff),
                     (False, base + off, 4, 0)]
    if len(c['transfer_bytes']) > 1:
        for lane in range(4):
            requests += [(True, base + lane, 1, (0x51 + lane) << (8 * lane)),
                         (False, base, 4, 0), (False, base + lane, 1, 0)]
        for lane in (0, 2):
            requests += [(True, base + lane, 2, 0x29e7 << (8 * lane)), (False, base, 4, 0), (False, base + lane, 2, 0)]
    else:
        requests += [(True, base + 1, 1, 0x00005500), (False, base + 2, 2, 0)]
    if base >= 4:
        requests += [(False, base - 4, 4, 0)]
    if base + size < 2**32:
        requests += [(True, base + size, 4, 0xbad00bad)]
    requests += [(False, base, 4, 0), (True, base, 4, 0x71d12fab), (False, base, 4, 0)]
    requests = [r + (False,) for r in requests]
    # Same address/direction can succeed or fail. A fixed-address ERROR decoder
    # must not satisfy the response contract, including at either aperture end.
    for off in (0, size - 4):
        requests += [(True, base + off, 4, 0x19a6d47b, False),
                     (True, base + off, 4, 0xe6592b84, True),
                     (False, base + off, 4, 0, False),
                     (False, base + off, 4, 0, True)]
    memory = {}
    rows = []
    for wr, addr, n, data, injected_error in requests:
        m = map_request(c, addr, n, wr, data)
        error = not m['apb'] or injected_error
        word = (addr - base) // 4 * 4
        if m['apb'] and not error and wr:
            for i in range(n):
                memory[addr - base + i] = (data >> (8 * ((addr + i) % 4))) & 255
        expected = sum(memory.get(word + i, 0) << (8 * i) for i in range(4))
        rows.append(dict(write=int(wr), address=addr, size_log2={1: 0, 2: 1, 4: 2}[n], data=data,
                         apb=int(m['apb']), local_address=m.get('address', 0),
                         strobe=m.get('strobe', 0), error=int(error), read_data=expected))
    return rows


def generate(c, out):
    validate(c)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'workspace').mkdir()
    (out / 'controls').mkdir()
    rows = vectors(c)
    (out / 'contract.json').write_text(json.dumps(c, indent=2) + '\n')
    (out / 'obligations.json').write_text(json.dumps(obligations(c), indent=2) + '\n')
    (out / 'vectors.txt').write_text(''.join('%d %08x %d %08x %d %08x %x %d %08x\n' %
          tuple(r[k] for k in ('write','address','size_log2','data','apb','local_address','strobe','error','read_data')) for r in rows))
    controls = []
    for name, reg, fault in [('reference_direct',False,0),('reference_registered',True,0),
                             ('address_identity',False,1),('lost_strobe',False,2),
                             ('early_complete',False,3),('lost_error',False,4),('read_corruption',False,5),('inactive_lane_unknown',False,6),('reset_preserves_access',False,7),('drop_overlapping_request',False,8),('address_instead_of_response',False,10),('reissue_committed_on_reset',False,11)]:
        # Full strobes are legal for a word-only contract; do not count an equivalent mutation.
        if fault in (2,6) and c['transfer_bytes'] == [4]:
            continue
        path = out / 'controls' / (name + '.sv')
        path.write_text(reference(c, reg, fault))
        controls.append(dict(name=name, positive=fault==0, fault=fault, path=str(path.relative_to(out))))
    template = reference(c).split(' localparam logic')[0]
    template += ' always_comb begin hreadyout=1;hresp=0;hrdata=0;psel=0;penable=0;pwrite=0;paddr=0;pwdata=0;pstrb=0;pprot=0;end\nendmodule\n'
    (out / 'workspace/bridge.sv').write_text(template)
    (out / 'controls/initial_template.sv').write_text(template)
    controls.append(dict(name='initial_template',positive=False,fault=9,path='controls/initial_template.sv'))
    (out / 'spec.md').write_text(spec(c))
    tb = (HERE / 'tb.sv.in').read_text().replace('@COUNT@', str(len(rows)))
    (out / 'tb.sv').write_text(tb)
    files = {str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file()}
    manifest = dict(schema='ahb-apb-candidate-v3', task_id=c['task_id'], admitted=False,
                    producer_files={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in PRODUCER_FILES},
                    controls=controls, requests=len(rows), apb_transfers=sum(r['apb'] for r in rows),
                    errors=sum(r['error'] for r in rows), files=files)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


def spec(c):
    return '''# Finite AHB-Lite to APB4 conversion

Implement `bridge` with the exact template ports. Single rising-edge clock;
active-low synchronous reset. One 32-bit little-endian AHB-Lite slave and one
32-bit APB4 master; a single master and no other slaves on this segment.
`hreadyout` is also the segment HREADY; hsel is held high in this point-to-point
segment. A request is accepted on a rising edge
with hsel, htrans[1], and hreadyout all high. Write data belongs to the following
data phase, not the address phase. A new address may be accepted on the same
edge that the preceding data phase completes. IDLE cycles have htrans=0.
Only aligned SINGLE transfers, no bursts, BUSY, locks or master arbitration.
Reset cancels outstanding work; after its sampled edge APB is idle and HREADY
is high. Previously completed external writes are not rolled back.

Aperture: [0x%08x, 0x%x), byte size %d. Supported transfer bytes: %s.
Other aligned AHB sizes supported by this 32-bit bus (1,2,4) return ERROR
without any APB activity. Unmapped transfers also return ERROR without APB.
An APB address is the containing local word: floor((HADDR-base)/4)*4.
Write data remains lane-positioned. Inactive APB write-data lanes must be
driven defined values; their values have no byte-update semantics. PSTRB
selects exactly the addressed byte
lanes; reads use PSTRB=0. PPROT=0; HPROT does not alter the transfer semantics.
Only the addressed lanes of narrow read data are significant to the AHB master.

Every mapped request issues exactly one APB Setup cycle then Access cycles
until PREADY. Preserve address, direction, write data and strobes throughout.
A successful APB read returns PRDATA; ignore data on write/error completion.
PSLVERR produces AHB ERROR. ERROR lasts exactly two data-phase cycles: first
HRESP=1,HREADY=0, then HRESP=1,HREADY=1. Successful completion uses HRESP=0.
Do not complete AHB before APB completion. Inserted internal wait cycles are
allowed; complete each noncancelled request within 32 rising edges following
its acceptance. APB responders provide PREADY within 8 Access cycles in this
task. Misaligned transfers and HSIZE values above 2 are outside the input domain.

Edit only workspace/bridge.sv. Development tests do not replace independent
terminal evaluation. The generated package is a candidate until its controls,
coverage and independent checks receive explicit source-matched admission.
''' % (c['base'], c['base']+c['size'], c['size'], c['transfer_bytes'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--contract',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();print(json.dumps(generate(json.loads(Path(a.contract).read_text()),a.out)))
if __name__=='__main__':main()
