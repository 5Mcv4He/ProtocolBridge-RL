"""Interpret product terms and cross-check a numeric re-encoding in fresh simulation."""
import json
from pathlib import Path
import re

from research.phase_ii.audit import require, fingerprint
from research.phase_ii import challenge
from research.phase_iii import settling

BANK = Path('experiments/phase-iii/lines.json')
MODES = ('public', 'terminal', 'heldout')


def timing():
    rows = json.loads(BANK.read_bytes())
    list(settling.review(rows))
    ns = {r['ohm']:r['crossing_ns'] for r in rows if r['refined']}
    require(min(abs(a-t) for a in (2,3) for t in ns.values() if t!=ns[1440])>.010,
            'Ambiguous sampling boundary')
    return tuple(round(ns[r]*10000) for r in (1000,2000))


def parse(cell, raw):
    if len(raw)>512 or not raw.isascii():
        return None
    try:
        rows = json.loads(raw.decode('ascii'))
    except ValueError:
        return None
    if (isinstance(rows,list) and 1<=len(rows)<=16
            and all(type(s) is str and len(s)==len(cell.pins)
                    and re.fullmatch('[01-]+',s) for s in rows)):
        return rows


def render(cell, terms):
    """Only bounded unsigned masks are interpolated into simulator input."""
    n = len(cell.pins)
    tests = []
    for term in terms:
        valid = int(''.join('0' if ch=='-' else '1' for ch in term), 2)
        value = int(term.replace('-', '0'), 2)
        tests.append(f"((pins & {n}'d{valid}) == {n}'d{value})")
    return (f'module decide(input [{n-1}:0] pins, output b);\nassign b = '
            + ' || '.join(tests) + ';\nendmodule\n')


# Independent bit equations use the measured crossing and the named pin order.
EQUATIONS = {
    'irq_set':'(pending & ~clear) | (seen & enable)',
    'irq_clear':'(pending | seen) & ~clear',
    'drop':'seen & full & ~take & ~retry',
    'spill':'(full & seen) | (overflow & ~clear)',
    'rise':'~prev & seen & arm & ~flush',
    'filter':'~acknowledged & ((prev & older) | ((prev | older) & seen))',
}


def material(cell, role):
    require(role in MODES, 'Invalid evaluation role')
    fast, slow = timing()
    n = len(cell.pins)
    count = 1 << n
    # Same full domain in each role. Different traversal is not a generalization test.
    order = {'public':'i', 'terminal':f'{count-1}-i', 'heldout':'i ^ (i>>1)'}[role]
    text = f"""module monitor;
reg [{n-1}:0] pins;
wire {','.join(cell.pins)};
assign {{{','.join(cell.pins)}}}=pins;
wire seen = launch && ((late ? 30000 : 20000) > (slow ? {slow} : {fast}));
wire want = !reset && ({EQUATIONS[cell.kind]});
wire got;
decide dut(pins,got);
integer i;
initial begin
 for (i=0;i<{count};i=i+1) begin
  pins={order}; #1;
  if (got!==want) begin
   $display("DIFF %0d decision %h %h",i,want,got);
   $finish;
  end
 end
 $display("COMPLETE {count}");
 $finish;
end
endmodule
"""
    return text,'',count


def judge(cell, raw, role, prefix=None):
    bench = material(cell,role)
    terms = parse(cell,raw)
    if terms is None:
        return dict(reward=None, category='invalid_submission', verification_complete=False)
    rows = list(cell.rows())
    if role=='terminal':
        rows.reverse()
    elif role=='heldout':
        rows = [rows[i^(i>>1)] for i in range(len(rows))]
    expected = dict(status='pass', observations=len(rows))
    for i,bits in enumerate(rows):
        got = int(any(all(p=='-' or int(p)==x for x,p in zip(bits,t)) for t in terms))
        want = cell.truth(bits)
        if got!=want:
            expected = dict(status='counterexample',index=i,check='decision',
                            expected=str(want), actual=str(got))
            break
    rtl = render(cell,terms)
    r = challenge.simulate(prefix,bench,rtl)
    require({k:v for k,v in r.items() if k not in ('compile_s','simulation_s')}==expected,
            'Inconclusive simulation or independent engines disagree')
    ok = r['status']=='pass'
    return dict(reward=int(ok), category='pass' if ok else 'transition_mismatch',
                verification_complete=ok, checked=len(rows) if ok else r['index']+1,
                bench=fingerprint(bench[0]), source_rtl=fingerprint(rtl), observation=r)
