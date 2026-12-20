"""Synchronous digital contracts. Each model has independent RTL and observation rules."""
from dataclasses import dataclass
from pathlib import Path

from research.phase_ii.audit import require

ROOT = Path(__file__).parent
FAMILIES = ('isolated_power_domain','timestamp_capture','stride_dma','saturating_fir')
STARTS = ('design','scaffold','first','second','compound')
LEGAL = ('reference','alternative')
MUTATIONS = {
    'isolated_power_domain': (('DRAIN: if (!sleep_req)', 'DRAIN: if (1\'b0)'),
                              ('RESTORE: if (!power_good)', 'RESTORE: if (1\'b0)')),
    'timestamp_capture': (('if (take && !capture)', 'if (take)'),
                          ('if (full && !take)', 'if (full)')),
    'stride_dma': (('if (cancel)', 'if (cancel && ready)'),
                   ('line_base + pitch_q', 'address + pitch_q')),
    'saturating_fir': (('rem==2 && base[0]', 'rem==2'),
                       ('scaled < -128', 'scaled < -256')),
}


@dataclass(frozen=True)
class Contract:
    family: str
    observer: bool = False

    @property
    def name(self):
        return self.family+('_check' if self.observer else '_rtl')+'_v1'

    def source(self, start):
        require(start in STARTS+LEGAL,'Unsupported initial condition')
        text = (ROOT/(self.family+'.sv')).read_text()
        if start=='alternative':
            text = (ROOT/(self.family+'_alt.sv')).read_text()
        if start in ('design','scaffold'):
            text = text.split('// state' if start=='design' else '// behavior')[0]+'endmodule\n'
        for index,label in enumerate(('first','second')):
            if start in (label,'compound'):
                old,new = MUTATIONS[self.family][index]
                require(old in text,'Stale fault site')
                text = text.replace(old,new)
        if self.observer:
            header,body = text.split(';',1)
            header = header.replace('module target(', 'module checker_dut(')
            for _,field in self.outputs:
                header = header.replace('output logic ', 'input logic ',1)
                header = header.replace(' '+field+',', ' got_'+field+',').replace(' '+field+')',' got_'+field+')')
            header = header[:-1]+', output logic bad);\n'
            body = ''.join('logic ['+str(w-1)+':0] '+k+';\n' for w,k in self.outputs)+body
            if start not in ('design','scaffold'):
                body = body.replace('endmodule','assign bad = '+
                                    ' || '.join(f'({k} != got_{k})' for _,k in self.outputs)+';\nendmodule')
            text = header+body
        return text

    @property
    def outputs(self):
        return OUTPUTS[self.family]

    def spec(self):
        header = self.source('design').split(';')[0]+';'
        role = ('Build a passive cycle scoreboard. Inputs got_* are the observed outputs of a separate '
                'implementation, updated just after each rising edge. Before the next falling edge set bad '
                'to 1 iff any observed value differs from the specified post-edge outputs, including on reset. '
                'Compare each cycle independently. Never update expected state from a got_* input. '
                'Errors need not persist. No driving or correcting the device under observation.'
                if self.observer else 'Implement the complete synchronous RTL. Hold outputs between active edges.')
        return f"""Deliver only target.sv, using this ordered ANSI interface.

{header}

{role}
Use the rising edge of clk. rst_n is active-low synchronous with priority over all inputs.
Outputs below refer to the new values after that edge. All decisions use pre-edge state and
the inputs at that edge. The first edge is a reset. All binary input combinations are defined.

{RULES[self.family]}

Use at most 24000 ASCII characters and one self-contained module. No macros, primitives,
external instances, hierarchy, initial, delays, attributes, system calls, loops, functions,
tasks, generate, typedef, packages, file access or testbench. Internal signed arithmetic
is allowed. Use literal unsigned port ranges. The score checks sampled digital behavior,
not synthesis, analog behavior or an unbounded proof.
"""


OUTPUTS = {
    'isolated_power_domain': [(1,'enable'),(1,'clamp'),(1,'save'),(1,'restore')],
    'timestamp_capture': [(1,'full'),(12,'stamp'),(1,'missed')],
    'stride_dma': [(1,'valid'),(12,'address'),(4,'mask'),(1,'done')],
    'saturating_fir': [(1,'out_valid'),(8,'sample_out'),(1,'clipped')],
}

RULES = {
    'isolated_power_domain': """Control a switchable island. Reset enters OFF. In OFF stay until sleep_req=0,
then enter RAMP. RAMP waits for power_good and enters RESTORE for one cycle. RESTORE
enters RUN. RUN enters DRAIN on sleep_req. In DRAIN cancellation (!sleep_req) wins,
returning to RUN, otherwise idle enters SAVE. SAVE enters ISOLATE, then OFF, regardless
of requests. Loss of power_good in RESTORE, RUN, DRAIN or SAVE overrides those transitions
and returns to RAMP. Ignore unmentioned inputs and otherwise hold. enable is high except
in OFF. clamp is high except in RUN or DRAIN. save and restore are high only in SAVE and
RESTORE respectively. This is an ideal synchronous power manager without electrical delays.""",
    'timestamp_capture': """Timestamp events into a one-entry, overwrite-on-overrun mailbox.
Reset clears a free-running 12-bit counter, full, stamp and sticky missed. Each nonreset
tick increments modulo 4096. A capture always stores the PRE-increment counter in stamp
and sets full. If already full with no simultaneous take, also set missed. take removes
the prior entry without changing stamp. Simultaneous take and capture replaces the entry
without loss. clear_missed clears the flag unless a new overrun sets it on the same edge.
Retain all other state. Captures remain valid across counter wrap.""",
    'stride_dma': """Issue a strided list of byte-enabled requests. Reset or cancel (even while
stalled) clears valid, address, mask and done. When idle (!valid), start loads a job:
rows_m1+1 rows, bytes_m1+1 bytes per row. Addresses are modulo 4096. First row starts
at base, next row at prior ROW START plus unsigned pitch. Ignore live descriptors and start
while valid. Issue first request immediately after launch. While valid, hold on !ready.
On ready advance directly to next request. Each request consumes min(4, remaining row bytes)
contiguous bytes at address with a low-justified mask, e.g. 3 bytes is 0111. Advance by 4
within a row. Rows can overlap. Accepting the last request clears valid, address and mask,
and pulses done for exactly one cycle. Cancel suppresses completion. Idle without launch
clears all outputs. This is a byte-stream descriptor, not an aligned bus.""",
    'saturating_fir': """Filter signed 8-bit two's complement PCM samples. Reset clears all outputs
and two history samples. Only valid ticks shift history. For current x and previous accepted
samples p and q (newest first), compute (5*x - 3*p + 2*q)/4 in exact arithmetic. Round to
nearest integer with exact halves going to the even neighbor, then clamp to [-128,127].
Emit the low eight bits as two's complement on sample_out with out_valid high on that tick.
clipped is high only if the ROUNDED value was outside that range. On an invalid tick hold
sample_out, lower clipped and out_valid, and ignore sample_in.""",
}


def targets():
    for family in FAMILIES:
        for observer in (False,True):
            yield Contract(family,observer)
