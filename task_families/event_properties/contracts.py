"""Four observed facts per cycle. Elicit the trigger and the required relation."""
from dataclasses import dataclass
from itertools import product

from research.phase_ii.audit import require


@dataclass(frozen=True)
class Obligation:
    family: str
    event: str
    pins: str
    rule: str
    positive: str
    alternative: str
    trigger: object
    consequence: object
    later: bool = True

    @property
    def name(self):
        return self.family+'_'+self.event+'_property_v1'

    def vectors(self):
        return list(product((0,1),repeat=4))

    def spec(self):
        return f"""Write one SystemVerilog concurrent assertion body for {self.event}.

The four observed one-bit signals are {self.pins}. All combinations are
possible. rst cancels outstanding checks and prevents new triggers. The
harness supplies assert property (@(posedge clk) disable iff (rst) BODY).
Define precisely WHEN to check as well as WHAT to check. The independent
coverage point on the antecedent must fire on every and only triggering
sample. The consequent is scored only when due. Samples with no pending
obligation must not report an error. No implicit assumptions about other
cycles are allowed.

{self.rule}

Deliver only BODY in property.sv, ASCII up to 256 bytes. Use one |-> or
|=>. Each side may be a single atom or two atoms joined by one of &&,
||, == or !=. An atom is a listed identifier or 1'b0 or 1'b1, optionally
prefixed by !. Parentheses around a complete side and a trailing semicolon
are optional. Do not include comments, clocks, reset, or declarations.
"""

    def source(self,kind):
        if kind=='design':
            return ''
        if kind=='alternate':
            return self.alternative
        if kind=='reference':
            return self.positive
        require(kind in ('phase','trigger','check','compound'),'Unknown start')
        op = '|=>' if self.later else '|->'
        left,right = self.positive.split(op)
        if kind in ('phase','compound'):
            op = '|->' if self.later else '|=>'
        if kind=='trigger':
            left = "1'b1 "
        if kind in ('check','compound'):
            right = " 1'b1"
        return left+op+right


def objects():
    # Hand-defined event semantics are independent of the property parser.
    yield Obligation('byte_walk','wait_address','access ready active same_addr',
        'On every unaccepted access (access high, ready low), the next sample must still '
        'be active with the same byte address. same_addr compares to the preceding sample.',
        'access && !ready |=> active && same_addr','(!ready && access) |=> (same_addr && active)',
        lambda a,r,x,s:a and not r,lambda a,r,x,s:x and s)
    yield Obligation('bus_controller','stalled_payload','pending grant same_reg same_strb',
        'Every pending cycle without a grant requires both the selected register and byte '
        'strobes to be unchanged at the next sample. The two same flags compare with the prior cycle.',
        'pending && !grant |=> same_reg && same_strb','(!grant && pending) |=> (same_strb && same_reg)',
        lambda p,g,r,b:p and not g,lambda p,g,r,b:r and b)
    yield Obligation('display_boundary','line_end','valid eol width_ok visible',
        'Only at an accepted line ending (valid and eol together), require in that same '
        'sample that the active pixel count reached its exact configured width and the '
        'frame is visible. Gaps are not accepted. width_ok indicates that exact count.',
        'valid && eol |-> width_ok && visible','(eol && valid) |-> (visible && width_ok)',
        lambda v,e,w,f:v and e,lambda v,e,w,f:w and f,False)
    yield Obligation('isolated_power_domain','restore','wake retained stable unclamp',
        'When wake is high and saved context exists (retained), the next sample may '
        'deassert isolation (unclamp high) only if the restored state is already stable. '
        'Remaining isolated is legal.',
        'wake && retained |=> !unclamp || stable','(retained && wake) |=> (stable || !unclamp)',
        lambda w,r,s,u:w and r,lambda w,r,s,u:not u or s)
    yield Obligation('isolated_power_domain','shutdown','active power_fall clamped saved',
        'The exact cycle where an active supply is about to fall (active and power_fall) '
        'must already have isolation clamps and a saved retention image.',
        'active && power_fall |-> clamped && saved','(power_fall && active) |-> (saved && clamped)',
        lambda a,f,c,s:a and f,lambda a,f,c,s:c and s,False)
    yield Obligation('axil_to_apb4_queue_003','release_credit','full retire free_slot accepted',
        'When full and no response retires, do not accept a request this cycle. '
        'free_slot is diagnostic only and may be wrong.',
        'full && !retire |-> !accepted',"(!retire && full) |-> (accepted == 1'b0)",
        lambda f,r,s,a:f and not r,lambda f,r,s,a:not a,False)
    yield Obligation('axil_to_apb4_router_002','destination','outstanding cancel same_target selected',
        'Every outstanding access not cancelled this cycle must still have the original '
        'target selected next cycle. same_target is evaluated against the saved transaction, '
        'independent of idle address pins. Reset overrides this rule.',
        'outstanding && !cancel |=> selected && same_target',
        '(!cancel && outstanding) |=> (same_target && selected)',
        lambda o,c,t,s:o and not c,lambda o,c,t,s:s and t)
    yield Obligation('burst_audit','response_owner','valid consume expected_id observed_id',
        'Only on a response acceptance (valid and consume), require the same-cycle observed '
        'one-bit ID to match the predicted owner. Unaccepted responses may use either ID.',
        'valid && consume |-> observed_id == expected_id',
        '(consume && valid) |-> (expected_id == observed_id)',
        lambda v,c,e,o:v and c,lambda v,c,e,o:o==e,False)
    yield Obligation('apb-register-contract-v1','write_collision','complete strobed clear hw_set',
        'When a completed transfer enables the status byte (complete and strobed), '
        'hardware set must defeat a software clear on that same cycle. clear is the '
        'effective deletion, not the requested deletion. No obligation outside this byte.',
        'complete && strobed |-> !hw_set || !clear',
        '(strobed && complete) |-> (!clear || !hw_set)',
        lambda a,b,c,h:a and b,lambda a,b,c,h:not (c and h),False)
    yield Obligation('spmi','delayed_ack','addressed write ack payload_ok',
        'After each addressed write (addressed and write together), the immediately '
        'following response slot must acknowledge and echo the correct payload. '
        'payload_ok compares to a separately captured byte.',
        'addressed && write |=> ack && payload_ok',
        '(write && addressed) |=> (payload_ok && ack)',
        lambda a,w,h,p:a and w,lambda a,w,h,p:h and p)
