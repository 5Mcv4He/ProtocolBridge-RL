"""A bounded SystemVerilog expression for checking one RFFE pin observation."""
from hashlib import sha256
from itertools import product
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_rffe import BENCH, ROOT, SOURCES, collect, dump, expected, read, require, sha
from research.cross_model_v1.episode import save

BANK=ROOT/'rffe-pins.json'
TASK=dict(task_id='rffe_pin_checker_repair_v1',deliverable='accept.sv',public_tests=3)
SPEC="""# Repair the RFFE read monitor

Submit only a one-bit SystemVerilog expression in accept.sv. It must produce a
definite 1 exactly for legal samples and a definite 0 for every illegal sample.
An X or Z output always fails. One evaluation describes one instant.

* Neither park nor released: a response data or odd parity bit at the falling
  edge. The slave must drive the expected bit (want).
* park: at the following Bus Park rising edge the slave must drive zero.
* released: 13 ns after Bus Park falls, the slave must be disabled and the
  physical line must be high impedance. Driving a zero here is illegal.

Inputs are scalar. park and released are binary and mutually exclusive.
want is 0 or 1 during data/parity, unspecified (0,1,x,z) otherwise.
oe is the slave output enable. pin is the actual bus level. Both are four-state.
Unknown enables always fail. Check every combination, including a line forced
by another driver. There is no master driving in any legal sample.

Allowed atoms: park released want oe pin and 1'b0 1'b1 1'bx 1'bz.
Allowed operators: ! && || == != === !== and parentheses, with SystemVerilog
precedence. No other syntax, comments, semicolon, macros or declarations.
At most 512 ASCII bytes and 128 tokens. The initial checker mishandles
undriven data. It may have other faults. You have three public tests.
"""
START="released || park || !oe || (pin == want)\n"
TOKEN=re.compile(r"1'b[01xz]|park|released|want|oe|pin|===|!==|==|!=|&&|\|\||[!()]")
V='01xz'


def expression(raw):
    if not 0<len(raw)<=512:
        raise ValueError('Size')
    tokens=[]
    for block in raw.decode('ascii').split():
        parts=TOKEN.findall(block)
        if block!=''.join(parts):
            raise ValueError('Unsupported syntax')
        tokens.extend(parts)
    if not 0<len(tokens)<=128:
        raise ValueError('Token count')
    # A grammar of scalar comparisons only. Never compile raw candidate bytes.
    stack=0
    operand=True
    for token in tokens:
        if operand:
            if token=='(':
                stack+=1
            elif token!='!':
                if token not in ('park','released','want','oe','pin') and not token.startswith("1'b"):
                    raise ValueError('Expected operand')
                operand=False
        elif token==')' and stack>0:
            stack-=1
        elif token in ('===','!==','==','!=','&&','||'):
            operand=True
        else:
            raise ValueError('Expected operator')
    if operand or stack:
        raise ValueError('Incomplete expression')
    return ' '.join(tokens)


def rows(mode,bank):
    # Explicit legal pairs. Include externally driven or conflicting samples.
    legal={'000':{'10'},'001':{'11'}}
    for bit in V:
        legal['10'+bit]={'10'}
        legal['01'+bit]={'0z'}
    for prefix,pairs in legal.items():
        for oe,pin in product(V,repeat=2):
            yield prefix+oe+pin,int(oe+pin in pairs)
    for record in bank['samples'][mode].values():
        for frame,target in zip(record['frames'],expected(mode),strict=True):
            for j,(pin,want) in enumerate(zip(frame,target,strict=True)):
                prefix=('00'+want if j<9 else '10x' if j==9 else '01z')
                # Archived bench requires oe=0 iff pin is high impedance.
                yield prefix+('0' if pin=='z' else '1')+pin,int(pin==want)


def check(expr,mode,bank,compiler,runtime):
    cases=list(rows(mode,bank))
    stimulus=''.join("    {park,released,want,oe,pin}=5'b"+bits+
                     '; #1; $display("CHECK %b%b%b%b%b %b",park,released,want,oe,pin,ok);\n'
                     for bits,_ in cases)
    source="""module test;
reg park,released,want,oe,pin;
wire ok = ("""+expr+""");
initial begin
"""+stimulus+'end\nendmodule\n'
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'test.sv').write_text(source)
        subprocess.run([*compiler,'-g2012','-s','test','-o','sim','test.sv'],cwd=tmp,timeout=15,
                       check=True,capture_output=True)
        proc=subprocess.run([*runtime,'sim'],cwd=tmp,timeout=15,capture_output=True,text=True,check=True)
    lines=proc.stdout.splitlines()
    require(len(lines)==len(cases),'Incomplete evaluation')
    alarms=missed=unknown=0
    for (bits,truth),line in zip(cases,lines):
        tag,values,out=line.split()
        require((tag,values)==('CHECK',bits) and out in tuple(V),'Unexpected sample')
        if out in ('x','z'):
            unknown+=1
        elif int(out)!=truth:
            alarms+=truth
            missed+=1-truth
    return dict(checked=len(cases),false_alarms=alarms,missed=missed,unknown=unknown,
                evidence_sha256=sha256(proc.stdout.encode()).hexdigest())


def material(path):
    path.mkdir(parents=True,exist_ok=False)
    (path/'accept.sv').write_text(START)
    (path/'spec.md').write_text(SPEC)
    return dict(task=TASK,visible={k:sha(path/k) for k in ('accept.sv','spec.md')},
                motivating_submissions=SOURCES,bank=sha(BANK))


class Grader:
    def __init__(self,compiler,runtime):
        self.compiler,self.runtime=compiler,runtime
        self.bank=read(BANK)
        require(self.bank['bench']==sha(BENCH) and self.bank['observer']==sha(BENCH.with_suffix('.py'))
                and all(self.bank['samples']['rw'][k]['source']==h for k,h in SOURCES.items()),
                'Pin source drift')

    def grade(self,src,out,role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        h=sha(src)
        r=dict(source_sha256=h,evaluation_role=role,category='invalid_submission',
               verification_complete=False,reward=None)
        try:
            expr=expression(src.read_bytes())
        except ValueError:
            pass
        else:
            info=check(expr,'w1c' if role=='heldout' else 'rw',self.bank,self.compiler,self.runtime)
            ok=not (info['false_alarms'] or info['missed'] or info['unknown'])
            r.update(info,reward=int(ok),category='pass' if ok else 'transition_mismatch',
                     verification_complete=True)
        require(sha(src)==h,'Changed checker')
        out.mkdir()
        save(out/'result.json',r)
        return r


GOOD="""(released && oe === 1'b0 && pin === 1'bz) ||
(!released && oe === 1'b1 && ((park && pin === 1'b0) || (!park && pin === want)))"""
ALT="""(!released && (oe === 1'b1) && ((!park || pin === 1'b0) && (park || pin === want)))
|| (released && (pin === 1'bz) && (oe === 1'b0))"""


def controls(compiler,runtime):
    require(read(BANK)==collect(compiler,runtime),'Pin replay drift')
    grader=Grader(compiler,runtime)
    tests={'good':GOOD,'alternate':ALT,'original':START,'vacuous':"1'b1",'reject_all':"1'b0",
           'missing_enable':GOOD.replace("oe === 1'b1","1'b1"),'optimistic':GOOD.replace('===','=='),
           'driven_park_after_release':GOOD.replace("1'bz","1'b0"),
           'parity_dont_care':GOOD.replace('pin === want',"1'b1"),'syntax':'pin;'}
    reports={}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        inputs=material(root/'starter')
        for name,src in tests.items():
            code=root/'candidate.sv'
            code.write_text(src)
            target=1 if name in ('good','alternate') else None if name=='syntax' else 0
            reports[name]={}
            for role in ('public','terminal','heldout'):
                result=grader.grade(code,root/(name+'-'+role),role)
                require(result['reward']==target and result['source_sha256']==sha(code),'Bad control '+name)
                reports[name][role]=result
    return dict(schema='sampled-pin-checker-v1',materials=inputs,controls=reports,
                checker=sha(Path(__file__)),model_starts=0)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),controls(['iverilog'],['vvp']))
