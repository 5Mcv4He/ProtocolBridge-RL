"""Decoder events are trusted. Pin responses may be arbitrarily wrong."""
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent
LEGAL = ('reference','alternative')
STARTS = ('design','repair','compound')


@dataclass(frozen=True)
class Contract:
    name: str
    parent: str
    family: str
    activity: str
    ports: tuple
    rule: str
    errors: tuple

    def header(self):
        fields = ['input wire clk','input wire rst']
        for name,bits in self.ports:
            width = f'[{bits-1}:0] ' if bits>1 else ''
            fields.append('input wire '+width+name)
        return 'module checker_dut('+', '.join(fields)+', output reg bad);\n'

    def source(self,key):
        if key=='design':
            return self.header()+'endmodule\n'
        if key in ('silent','constant'):
            body = f"always @(posedge clk) bad <= 1'b{int(key=='constant')};\n"
        else:
            body = (ROOT/(self.name+'.sv')).read_text()
            if key=='alternative':
                body = (ROOT/(self.name+'_alt.sv')).read_text()
            elif key!='reference':
                keys = [name for name,_,_ in self.errors]
                selected = keys[:1] if key=='repair' else keys[:2] if key=='compound' else [key]
                for k in selected:
                    _,old,new = self.errors[keys.index(k)]
                    if body.count(old)!=1:
                        raise ValueError(k)
                    body = body.replace(old,new)
        return self.header()+body+'endmodule\n'

    def spec(self):
        return f"""Implement {self.name} in target.sv. Keep the header below unchanged.

{self.header()}
Sample all inputs at each rising clk edge. Report bad for that sample after the
edge, stable until the next edge. This is a per-sample alarm. Do not latch failures.
Synchronous active-high rst clears all obligations and bad, including on the first
edge. Decoded requests are legal. Observed pins can be wrong for multiple samples.
Keep tracking the requested behavior even after a mismatch.

{self.rule}

Use one ASCII RTL module, up to 24000 characters. Use registers, wires,
expressions and clocked blocks. No hierarchy, preprocessing, simulation controls,
loops, functions, tasks, SVA, system calls or attributes. Public tests exercise
correct and corrupted responses. Terminal and reserved checks use separate streams.
A single mismatch fails. Scope is sampled events, without raw bus decoding,
metastability or analog timing.
"""


def targets():
    yield Contract('ack_window','i2c_sink_word_v1','i2c-sink-v1','assertion',
        (('fall8',1),('fall9',1),('pull_low',1)),
        """One step is 100 ns. fall8 and fall9 mark the falling edges after the
eighth and ninth clocks of each addressed byte. They alternate, starting with
fall8, separated by at least 12 steps. pull_low is the observed open-drain
enable, initially expected 0. Each marker requests a transition to 1 (fall8)
or 0 (fall9). Taking the marker as age 0, ages 0..2 must still show the
previous requested level. Ages 3..9 allow either level until the new level is
first observed in that window. From then on require that new level, and in
any case require it from age 10 until the next marker. Early transitions are
violations and do not count as acceptance. Reset can cancel any window.""",
        (('early','age < 2','age < 1'),('late','age >= 9','age >= 10'),
         ('bounce','accepted || ',''),
         ('release','goal <= fall8','goal <= 1')))
    yield Contract('swd_score','swd_read_v1','swd-read-slice-v1','scoreboard',
        (('park',1),('value',32),('oe',1),('data',1)),
        """park marks a decoded SWD DP read request at its final Park edge.
Capture value on that edge (offset 0). Ignore later changes. The target must
not drive (oe=0) except at offsets 2..37 inclusive. When it must drive,
require oe=1 and data as follows. Offsets 2..4 transmit 1,0,0. Offsets 5..36
transmit captured bits 0..31 in that order. Offset 37 transmits reduction XOR
of the captured word. Ignore data outside required drive slots. No new park
until after offset 38 or reset. Reset can cancel any request.""",
        (('live_bus','payload[pos-5]','value[pos-5]'),
         ('parity','^payload','~^payload'),('turnaround','pos >= 2','pos >= 1'),
         ('stale','pos <= 37','pos <= 38')))
    yield Contract('rffe_return','rffe_register_rw_v1','rffe-register-v1','checker_design',
        (('wr',1),('rd',1),('addr',4),('value',8),('oe',1),('data',1)),
        """Maintain sixteen independent byte registers, initially zero. wr
commits value to addr. rd marks a Register Read at the master Bus Park
(offset 0). Return the last committed byte at that address. Commands are
exclusive. There are no commands at offsets 1..11. No mid-read reset.
Only command samples carry valid address inputs. The target must drive
(oe=1) exactly at offsets 1..10. Offsets 1..8 carry byte bits 7..0, offset
9 carries odd parity (XOR including parity is 1), offset 10 carries zero
for target Bus Park. Ignore data when drive is not required. Release at 11.
This checks ownership at discrete samples, not the 13 ns release interval.""",
        (('address_alias','addr*8','addr[2:0]*8'),('parity','~^saved','^saved'),
         ('reverse','saved[8-pos]','saved[pos-1]'),('park','pos <= 10','pos <= 9')))
