"""Multicast token replication and packet locking on local synchronous interfaces."""
from dataclasses import dataclass
from task_families.transaction_paths.design import Contract, decl, require

FORK = 'token_fanout'
JOIN = 'packet_merge'
RULES = {
    FORK: {
        'elastic': 'Send independently. Allow replacement on the last delivery.',
        'fenced': 'Send independently. Never replace in the last delivery cycle.',
        'atomic': 'Send to all selected sinks together only when all are ready. Allow replacement on the last delivery.',
    },
    JOIN: {
        'first': 'Resolve unlocked ties in favor of port 0.',
        'second': 'Resolve unlocked ties in favor of port 1.',
        'rotate': 'On an unlocked tie prefer the port opposite the last transferred tail, initially port 0.',
    },
}
STARTS = ('design','scaffold','shared','rewrite','state','compound')
LEGAL = ('primary','alternate')

FANOUT = """A one-slot distributor sends a two-bit event code to a nonempty mask of sinks.
An offer is put with dest nonzero. Pulse accept iff there is an offer and the
slot is empty or replacement is allowed this cycle. Capture dest and code on
accept. No combinational bypass. Each sink needs exactly one copy. Pulse its
sent bit on actual delivery only. With independent delivery, send to every
still owed sink with its ready bit set. Remove sent sinks at the edge.
Last delivery means all remaining debts are served now. A replacement
creates fresh debts, even for sinks just served. payload equals the old
code when sent is nonzero, else zero. Bit i denotes sink i."""

MERGE = """Merge two streams onto one output. valid, last and value are two-bit masks,
bit i for port i. Each value bit is a one-bit data sample. In an unlocked
cycle choose a valid port if any, using the tie rule below. When locked,
only the owner may transfer, including during gaps in its valid stream.
A transfer requires selected port valid and allow high. Only a transfer
can change state. On a non-tail transfer lock to its port. On a tail
(last set for that port) unlock and remember the completing port, even
for a one-beat packet. take is one-hot on a transfer, else zero.
data_out and end_out are the transferring value and last bits, else zero.
An unaccepted offer may be withdrawn. No grant is held just for a stall."""


@dataclass(frozen=True)
class Stream(Contract):
    def __post_init__(self):
        require(self.mode in RULES[self.family], 'Unknown rule')

    @property
    def inputs(self):
        if self.family == FORK:
            return [(1,'rst'),(1,'put'),(2,'dest'),(2,'code'),(2,'ready')]
        return [(1,'rst'),(2,'valid'),(2,'last'),(2,'value'),(1,'allow')]

    @property
    def outputs(self):
        if self.family == FORK:
            return [(1,'accept'),(2,'sent'),(2,'payload')]
        return [(2,'take'),(1,'data_out'),(1,'end_out')]

    def spec(self):
        job = ('Build a scoreboard. Compare each got_* with the corresponding required output. '
               'Drive bad iff any differs, including on reset. Update your model from true inputs '
               'only. Observations may be corrupt in any cycle.' if self.observer else
               'Implement the device. Drive every output each cycle.')
        return f"""# {self.family}

{job}
Inputs and outputs are sampled just before each positive clock edge.
All combinations are allowed. The first sample has rst asserted.
Synchronous active-high rst dominates all operations, clears state
and requires zero device outputs in its own cycle.

{FANOUT if self.family == FORK else MERGE}

{RULES[self.family][self.mode]}

Deliver target.sv, one synthesizable ASCII SystemVerilog module (24000 bytes
maximum). Use this ordered interface. No initialization, loops, tasks,
functions, generates, macros, system calls, delays, hierarchy, typedefs,
external files or additional modules.
{self.header}endmodule
"""

    def source(self,k):
        require(k in STARTS+LEGAL, 'Unknown start')
        if k == 'design':
            return self.header+'endmodule\n'
        rtl = self.header
        if self.observer:
            rtl += ''.join(decl('',w,n).strip()+';\n' for w,n in self.outputs)
        gen = fanout if self.family == FORK else merge
        # Two encodings of the same deliberately unsuitable arbitration policy.
        rule = self.mode if k in LEGAL+('state',) else 'other'
        rtl += gen(rule,k in ('alternate','rewrite'),k in ('state','compound'),k=='scaffold')
        if self.observer:
            rtl += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for _,n in self.outputs)+';\n'
        return rtl+'endmodule\n'


def fanout(rule,alt,fault,partial):
    # 'other' strobes every pending sink as soon as ANY owed sink is ready.
    issue = dict(atomic='((ready & owed) == owed ? owed : 0)',
                 other='(|(ready & owed) ? owed : 0)').get(rule,'(ready & owed)')
    replace = "1'b0" if rule=='fenced' else 'sent == owed'
    if partial:
        issue,replace = "2'b00 /* TODO delivery */","1'b0 /* TODO turnover */"
    body = f"""logic [1:0] owed, held;
assign sent = rst ? 0 : {issue};
assign accept = !rst && put && (|dest) && (owed == 0 || ({replace}));
assign payload = (|sent) ? held : 0;
"""
    if alt:
        return body+"""logic [3:0] slot;
assign {owed,held} = slot;
always @(posedge clk) begin
    if (rst) slot <= 0;
    else slot <= accept ? {dest,code} : {(owed & ~sent),held};
end
"""
    capture = 'put' if fault else 'accept'
    return body+f"""always @(posedge clk) begin
    if (rst) owed <= 0;
    else if (accept) owed <= dest;
    else owed <= owed & ~sent;
    if ({capture}) held <= code;
end
"""


def merge(rule,alt,fault,partial):
    preferred = dict(first="2'b01",second="2'b10",rotate='~recent',other='recent')[rule]
    if partial:
        preferred = "2'b00 /* TODO tie */"
    keep = "2'b00" if fault else 'take'
    body = f"""logic [1:0] owner, recent, choice;
assign choice = owner != 0 ? (owner & valid) : valid == 3 ? {preferred} : valid;
assign take = (!rst && allow) ? choice : 0;
assign data_out = |(take & value);
assign end_out = |(take & last);
"""
    if alt:
        return body+"""logic busy, index_reg, previous;
assign owner = busy ? (index_reg ? 2'b10 : 2'b01) : 0;
assign recent = previous ? 2'b10 : 2'b01;
always @(posedge clk) begin
    if (rst) begin
        busy <= 0;
        previous <= 1;
    end else if (|take) begin
        busy <= !end_out;
        index_reg <= take[1];
        if (end_out) previous <= take[1];
    end
end
"""
    return body+f"""always @(posedge clk) begin
    if (rst) begin
        owner <= 0;
        recent <= 2'b10;
    end else if (end_out) begin
        owner <= 0;
        recent <= take;
    end else if (|take) owner <= {keep};
end
"""


def objects():
    for family,modes in RULES.items():
        for observer in (False,True):
            for mode in modes:
                yield Stream(family,mode,observer)
