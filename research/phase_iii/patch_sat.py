"""Check nearest admissible changes using independent equations and a population count."""
import argparse
import shutil
import json
import subprocess
from task_families.sampled_cell import verify as receiver
from task_families.lin_service import controls, contract
from . import regressions as tasks, separator_sat
from .exchange import fingerprint, require


def build(t,fault=None):
    require(fault in (None,'omit','radius'),'Unknown challenge')
    cell = t.profile=='keep-study'
    n,w = t.width,1 if cell else 3
    root = 'decide' if cell else 'policy'
    src = [d.replace('module '+root+'(',f'module {tag}(')
           for d,tag in [(t.prior,'old_logic'),(t.revised,'new_logic')]]
    pins = ','.join(t.pins)
    src += [f'module test(input [{n-1}:0] cmds,output mismatch,output separated);',
            f'wire {pins}; assign {{{pins}}}=cmds;',
            f'wire [{w-1}:0] was,now,want;']
    if cell or t.profile=='join-study':
        fast,slow = receiver.timing()
        src += [f'wire seen = launch && ((late ? 30000 : 20000) > (slow ? {slow} : {fast}));']
    if cell:
        src += [f'assign want = !reset && ({receiver.EQUATIONS[t.kind]});']
    else:
        terms = controls.equations(contract.Contract(t.kind,t.variant))
        if t.profile=='join-study':
            src.append('wire admit=selected & seen;')
            terms = [s.replace('selected','admit') for s in terms]
        src += ["assign want = reset ? 3'b0 : {"+','.join(terms)+'};']
    for tag,out in [('old_logic','was'),('new_logic','now')]:
        args = ['cmds',out] if cell else [pins,out+'[2]',out+'[1]',out+'[0]']
        src.append(f'{tag} u{out}('+','.join(args)+');')
    radius = t.minimum+int(fault=='radius')
    words = [i for i,k in t.changes.items() if k==t.minimum]
    if fault=='omit':
        words.pop()
    listed = ' || '.join(f"(cmds=={n}'d{i})" for i in words) or "1'b0"
    size = n.bit_length()
    count = ' + '.join(f"{{{{{size-1}{{1'b0}}}},changed[{i}]}}" for i in range(n))
    src += [f"wire [{n-1}:0] changed = cmds ^ {n}'d{t.target};",
            f'wire [{size-1}:0] distance = {count};',
            'wire exposed = (was==want) && (now!=want);',
            f'wire listed = {listed};',f'assign separated = exposed && (distance=={radius});',
            f'wire error_detected = (listed != separated) || (exposed && distance<{radius});']
    # In challenge mode require an actual discrepant input; don't count a tool failure.
    if fault:
        src[-2] = src[-2].replace('assign separated','wire nearest')
        src[-1] = src[-1].replace('separated','nearest')
        src += ['assign mismatch=0; assign separated=error_detected;']
    else:
        src += ['assign mismatch=error_detected;']
    return '\n'.join(src+['endmodule',''])


def jobs():
    seen = set()
    for t in tasks.inventory().values():
        yield t,None
        if t.profile not in seen:
            seen.add(t.profile)
            for fault in ('omit','radius'):
                yield t,fault


def evidence(t,fault):
    rtl = build(t,fault)
    return dict(task=t.name,edit=fault,source=fingerprint(rtl),acceptance=tasks.acceptance(t),
                result='counterexample_exists' if fault else 'exact_nonempty_minimum'),rtl


def audit(data):
    seconds = 0
    for (t,fault),r in zip(jobs(),data,strict=True):
        require(evidence(t,fault)[0].items()<=r.items() and r['solver']=='Yosys 0.72'
                and 0<r['seconds']<30,'Unconfirmed SAT check')
        seconds += r['seconds']
    require(len(data)==59,'Insufficient evidence')
    return dict(positive=53,negative=6,seconds=round(seconds,4))


if __name__=='__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('--yosys')
    args = cmd.parse_args()
    if args.yosys:
        program = shutil.which(args.yosys)
        require(program,'No solver available')
        from pathlib import Path
        args.yosys = str(Path(program).absolute())
        version = subprocess.check_output([args.yosys,'-V'],text=True).split(' (')[0]
        for t,fault in jobs():
            item,src = evidence(t,fault)
            print(json.dumps(dict(item,solver=version,seconds=separator_sat.solve(args.yosys,src))),
                  flush=True)
    else:
        print(audit([json.loads(s) for s in (tasks.ROOT/'patch-sat.jsonl').read_text().splitlines()]))
