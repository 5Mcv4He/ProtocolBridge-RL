# Repair the provided implementation

Bring the provided RTL into compliance with the complete contract below. Only bridge.sv may be modified. Public tools and final verification remain independently controlled.

# Finite AHB-Lite to APB4 conversion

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

Aperture: [0xffff0000, 0x100000000), byte size 65536. Supported transfer bytes: [1, 2, 4].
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
