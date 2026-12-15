"""A deliberately small SVA fragment. Only recognized tokens reach VCS."""
from dataclasses import dataclass
import re

from task_families.repair_conditions_v2 import require

ATOM = r"(?:!?\s*(?:valid|parity|reset|\^data|1'b[01]))"
TERM = rf"{ATOM}(?:\s*(?:==|!=|&&|\|\|)\s*{ATOM})?"
SIDE = rf"(?:{TERM}|\(\s*{TERM}\s*\))"
RULE = re.compile(rf"\s*({SIDE})\s*(\|->|\|=>)\s*({SIDE})\s*;?\s*", re.ASCII)


@dataclass(frozen=True)
class Rule:
    trigger: str
    operator: str
    check: str


def parse(raw):
    require(len(raw) <= 256, 'Oversize')
    m = RULE.fullmatch(raw.decode('ascii'))
    require(m is not None and not re.search(rb"!\s*\^", raw), 'Expected a bounded property body')
    return Rule(*m.groups())


def schedule(frames, kind):
    """Construct legal, invalid and cancelled samples around measured transfers.

    Delays between serial transfers are compressed. Only the decoded receiver
    boundary and next clock after each valid pulse belong to this contract.
    """
    require(kind in ('even', 'pulse', 'odd') and len(frames) >= 3, 'Invalid case')
    rows = [(1, 0, 0, 0)]
    due, failures = [], []
    for i, (_, data, parity) in enumerate(frames):
        require(0 <= data < 256 and parity in (0, 1), 'Bad captured frame')
        # Exercise both even and odd data popcounts, and corrupt idle parity.
        for variant in ('legal', 'fault', 'cancel'):
            rows.append((0, 0, data, parity ^ 1))
            due.append(len(rows))
            bad = variant == 'fault'
            rows.append((0, 1, data, parity ^ int(bad and kind != 'pulse')))
            if variant == 'cancel':
                rows.append((1, 1, data, parity ^ 1))
            elif bad and kind == 'pulse':
                due.append(len(rows))
                rows.append((0, 1, data, parity))
            else:
                rows.append((0, 0, data, parity ^ (i % 2)))
            if bad:
                failures.append(len(rows) - (1 if kind == 'pulse' else 2))
            rows.append((0, 0, data, parity ^ 1))
    rows.append((1, 0, 0, 0))
    return rows, due, failures


def render(rule, rows):
    values = '\n'.join("    drive(1'b%d,1'b%d,8'h%02x,1'b%d);" % row for row in rows)
    return f"""module tb;
  bit clk, reset=1, valid, parity;
  bit [7:0] data;
  int tick=-1;
  always #5 clk=!clk;
  task drive(input bit r,v,input bit [7:0] d,input bit p);
    @(negedge clk);
    tick++; reset=r; valid=v; data=d; parity=p;
  endtask
  always @(posedge clk) if(tick>=0)
    $display("PB_ROW %0d %b %b %02x %b",tick,reset,valid,data,parity);
  antecedent: cover property (@(posedge clk) disable iff(reset) ({rule.trigger}))
    $display("PB_HIT %0d",tick);
  obligation: assert property (@(posedge clk) disable iff(reset)
    ({rule.trigger}) {rule.operator} ({rule.check}))
    else $display("PB_FAIL %0d",tick);
  initial begin
{values}
    @(negedge clk); $display("PB_DONE %0d",tick+1); $finish;
  end
endmodule
""".encode()


def audit(log, frames, kind):
    rows, due, failures = schedule(frames, kind)
    lines = [s for s in log.splitlines() if s.startswith('PB_')]
    require(not re.search(r'^(?:Error-|Error:|Fatal|Warning-\[SVA)', log, re.M)
            and lines[-1:] == ['PB_DONE '+str(len(rows))], 'Invalid simulation')
    hits, errors = [], []
    for i, row in enumerate(rows):
        require(lines and lines.pop(0) == 'PB_ROW %d %d %d %02x %d' % (i, *row), 'Pin mismatch')
        for tag, ledger in [('PB_HIT', hits), ('PB_FAIL', errors)]:
            event = f'{tag} {i}'
            if event in lines[:2]:
                lines.remove(event)
                ledger.append(i)
    require(lines == ['PB_DONE '+str(len(rows))], 'Unexpected assertion activity')
    missed = len(set(failures)-set(errors))
    false = len(set(errors)-set(failures))
    complete = hits == due
    ok = complete and not missed and not false
    return dict(checked=len(rows), required_hits=len(due), actual_hits=len(hits),
                required_failures=len(failures), missed=missed, false_alarms=false,
                verification_complete=True, reward=int(ok),
                category='pass' if ok else 'missing_activity' if not complete else 'transition_mismatch')
