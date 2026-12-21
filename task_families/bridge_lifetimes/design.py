"""Bounded bridge subcontracts. The two front ends have different acceptance laws."""
from dataclasses import dataclass
from research.phase_ii.audit import require
from task_families.transaction_paths.design import Contract,decl

AHB = 'finite_ahb_apb_v1'
PAIR = 'axil_to_apb4_decoupled_004'
ROUTE = 'axil_to_apb4_router_002'
MODES = {AHB:('word','byte'), PAIR:('preserve','swap'), ROUTE:('banks','stripe')}
LEGAL = ('binary','onehot')
STARTS = ('design','scaffold','late','early','compound')

PHASED = """A single-beat AHB-Lite subset, no bursts. hreq denotes a selected
valid address transfer. Capture haddr and hwrite iff hreq and hready.
hready is high only when idle or in the final response cycle. Accept
the next request even during a final response. In the cycle AFTER each
address acceptance, capture hwdata for a write. This cycle is separate
from both APB phases. Subsequent upstream pins have no effect on the
pending transfer. Issue APB setup the next cycle, with select mask 01.
POLICY
Reads use pwdata=pstrb=0. One cycle after APB completion, on success
raise hready, with hrdata equal to captured prdata for reads only.
On error first assert hresp with hready low for one cycle, then assert
both for one cycle. Otherwise hresp and hrdata are zero."""
SPLIT = """AXI-Lite independent write channels only. Accept awaddr on
awvalid && awready. Accept wdata and strobe on wvalid && wready.
Accept the two parts in either order or simultaneously. Each ready is
high exactly when collecting a request and that part is missing.
Never consult a part again after acceptance. Start APB setup the cycle
after collecting the last part. POLICY
Always drive pwrite high in both APB phases. After APB completion,
present bvalid and the sampled peripheral error on berr starting the
next cycle. Hold them until bready && bvalid. Drive berr low outside
the response. Do not accept again until the cycle AFTER retirement."""
COMMON = """A bounded synchronous bridge slice. At most one assembled request.
All outputs are sampled BEFORE each rising edge of clk. Inputs are
unconstrained cycle offers, including perturbations after handshake.
The initial sampled cycle has rst=1. Synchronous active-high rst overrides
all conditions, drives every output low and drops all state, even half
requests, active APB accesses and stalled responses.
APB setup lasts one cycle. Then hold an access phase until the selected
bit of pready is high. psel is one-hot throughout both phases, penable
high during access only. Keep paddr, pwrite, pstrb, pwdata stable across
setup and all access cycles. Drive all peripheral outputs low otherwise.
Sample the selected bit of perr only at access completion. Both targets
share the address and data bus. Ignore unrelated ready and error pins.
Only the subset and timing above and below are graded, not a full VIP.
"""
POLICY = {
    'word':'Clear the low two address bits. Write all four bytes of hwdata with mask 1111.',
    'byte':'Clear the low two address bits. Write hwdata unchanged and strobe only the byte lane indexed by haddr[1:0].',
    'preserve':'Use psel=01, address, data and strobes unchanged.',
    'swap':'Use psel=01 and awaddr unchanged. Reverse byte order and reverse the four strobe bits together.',
    'banks':'Select target awaddr[7], clear that address bit. Retain all other bits, data and strobes.',
    'stripe':'Select target awaddr[2]. Remove bit 2 and compact higher address bits down one position, filling bit 7 with zero. Preserve data and strobes.'}


@dataclass(frozen=True)
class Bridge(Contract):
    def __post_init__(self):
        require(self.mode in MODES[self.family],'Unsupported bridge profile')

    @property
    def inputs(self):
        master = ([(1,'hreq'),(8,'haddr'),(1,'hwrite'),(32,'hwdata'),(32,'prdata')]
                  if self.family==AHB else [(1,'awvalid'),(8,'awaddr'),(1,'wvalid'),
                                          (32,'wdata'),(4,'strobe'),(1,'bready')])
        return [(1,'rst')]+master+[(2,'pready'),(2,'perr')]

    @property
    def outputs(self):
        answer = ([(1,'hready'),(1,'hresp'),(32,'hrdata')] if self.family==AHB else
                  [(1,'awready'),(1,'wready'),(1,'bvalid'),(1,'berr')])
        return answer+[(2,'psel'),(1,'penable'),(8,'paddr'),(1,'pwrite'),(4,'pstrb'),(32,'pwdata')]

    def spec(self):
        contract = (PHASED if self.family==AHB else SPLIT).replace('POLICY',POLICY[self.mode])
        job = ('Write the independent reference scoreboard. Compare all got_* at every '
               'sample, including reset. Assert bad exactly for cycles with any discrepancy. '
               'Advance reference state only from true inputs, even when observed signals '
               'are wrong.' if self.observer else 'Implement the bridge, driving every device output.')
        return f"""# {self.mode} bridge

{job}

{COMMON}
{contract}

Submit target.sv. Use a single synthesizable SystemVerilog module with
the exact ordered ANSI interface. ASCII up to 24000 bytes. No additional
modules, hierarchy, loops, generates, typedefs, functions, tasks, initial
blocks, delays, system calls, macros, or external files.
{self.header}endmodule
"""

    def source(self,variant):
        require(variant in LEGAL+STARTS,'Unexpected variant')
        body = self.header
        if variant=='design':
            return body+'endmodule\n'
        if self.observer:
            body += ''.join(decl('',n,x).strip()+';\n' for n,x in self.outputs)
        late = variant in ('late','compound')
        early = variant in ('early','compound')
        ahb = self.family==AHB
        # Binary and one-hot share a transition relation. The independent
        # software predictor checks events rather than encoded state.
        states = ['IDLE','DATA','SETUP','ACCESS','ERR','RESP']
        one = variant=='onehot'
        params = ', '.join(f'{name}={1<<i if one else i}' for i,name in enumerate(states))
        body += f"""localparam {params};
logic [{5 if one else 2}:0] state;
logic [7:0] address;
logic [31:0] word_q;
logic write_q, error_q;
logic [3:0] mask;
logic [1:0] destination;
logic active, done, failure;
assign active = !rst && (state == SETUP || state == ACCESS);
assign psel = active ? destination : 0;
assign penable = !rst && state == ACCESS;
assign done = penable && {'(|pready)' if early else '(|(psel & pready))'};
assign failure = |(psel & perr);
assign pwrite = active && write_q;
"""
        if ahb:
            body += """logic [31:0] returned;
assign destination = 1;
assign paddr = active ? {address[7:2],2'b0} : 0;
assign pwdata = pwrite ? word_q : 0;
assign pstrb = pwrite ? mask : 0;
assign hready = !rst && (state == IDLE || state == RESP);
assign hresp = !rst && (state == ERR || (state == RESP && error_q));
assign hrdata = !rst && state == RESP && !error_q && !write_q ? returned : 0;
"""
            if variant!='scaffold':
                lanes = "4'b0001 << haddr[1:0]" if self.mode=='byte' else "4'b1111"
                body += f"""always @(posedge clk) begin
    if (rst) state <= IDLE;
    else case (state)
        IDLE,RESP: if (hreq) begin
            address <= haddr;
            write_q <= hwrite;
            mask <= {lanes};
            state <= DATA;
        end else state <= IDLE;
        DATA: begin
            word_q <= hwdata;
            {"address <= haddr;" if late else ""}
            state <= SETUP;
        end
        SETUP: state <= ACCESS;
        ACCESS: if (done) begin
            returned <= prdata;
            error_q <= failure;
            state <= failure ? ERR : RESP;
        end
        ERR: state <= RESP;
        default: state <= IDLE;
    endcase
end
"""
        else:
            target,addr = {'banks':('address[7]',"{1'b0,address[6:0]}"),
                           'stripe':('address[2]',"{1'b0,address[7:3],address[1:0]}")}.get(self.mode,("1'b0",'address'))
            byte = '{word_q[7:0],word_q[15:8],word_q[23:16],word_q[31:24]}' if self.mode=='swap' else 'word_q'
            lanes = '{mask[0],mask[1],mask[2],mask[3]}' if self.mode=='swap' else 'mask'
            body += f"""logic have_a, have_w;
assign write_q = 1;
assign destination = {target} ? 2 : 1;
assign paddr = active ? {addr} : 0;
assign pwdata = pwrite ? {byte} : 0;
assign pstrb = pwrite ? {lanes} : 0;
assign awready = !rst && state == IDLE && !have_a;
assign wready = !rst && state == IDLE && !have_w;
assign bvalid = !rst && state == RESP;
assign berr = bvalid && error_q;
"""
            if variant!='scaffold':
                body += f"""always @(posedge clk) begin
    if (rst) begin state <= IDLE; have_a <= 0; have_w <= 0; end
    else case (state)
        IDLE: begin
            if (awvalid && awready) begin address <= awaddr; have_a <= 1; end
            if (wvalid && wready) begin word_q <= wdata; mask <= strobe; have_w <= 1; end
            if ((have_a || awvalid) && (have_w || wvalid)) begin
                {"address <= awaddr;" if late else ""}
                state <= SETUP;
            end
        end
        SETUP: state <= ACCESS;
        ACCESS: if (done) begin error_q <= failure; state <= RESP; end
        RESP: if (bready) begin state <= IDLE; have_a <= 0; have_w <= 0; end
        default: state <= IDLE;
    endcase
end
"""
        if variant=='scaffold':
            body += '// Implement state transitions and storage.\n'
        if self.observer:
            body += 'assign bad = '+' || '.join(f'({k} != got_{k})' for _,k in self.outputs)+';\n'
        return body+'endmodule\n'


def objects():
    for family,modes in MODES.items():
        for mode in modes:
            for observer in (False,True):
                yield Bridge(family,mode,observer)
