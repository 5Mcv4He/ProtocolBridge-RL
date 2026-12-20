"""Independent descriptor tests for both the DMA target and its passive scoreboard."""
from pathlib import Path
from .edges import EdgeGrade, design, ports, challenge, observation, fingerprint
from .coverage import require

# Dimensions are lengths, not the minus-one representation of the interface.
PROBES = dict(single=(0,0,1,1), tails=(17,0,1,15), rows=(21,8,3,7),
              stall=(12,19,2,4), wrap=(4094,11,2,12), overlap=(5,1,4,16),
              live=(11,9,3,6), cancel=(17,3,1,2), reset=(41,8,2,4))


def schedule(label):
    a,pitch,n,size = label if isinstance(label,tuple) else PROBES[label]
    desc = f'{a:012b}{pitch:08b}{n-1:02b}{size-1:04b}'
    # Handshake, then first visible request. Count accepted positions, not cycles.
    zero = '0'*18
    blank = '0'*26
    yield '0000'+blank,zero
    def out(i):
        row,col = divmod(i,(size+3)//4)
        lanes = '1'*min(4,size-4*col)
        address = (a+row*pitch+4*col)&4095
        return f'1{address:012b}{lanes:0>4}0'
    yield '1100'+desc,out(0)
    if label in ('cancel','reset'):
        yield ('1010' if label=='cancel' else '0000')+desc,zero
        yield '1001'+blank,zero
        yield '1101'+desc,out(0)
    beats = n*((size+3)//4)
    for i in range(beats):
        if label in ('stall','live'):
            yield ('1100'+'1'*26 if label=='live' else '1000'+blank),out(i)
        inputs = '1101'+'1'*26 if label=='live' else '1001'+blank
        yield inputs,out(i+1) if i+1<beats else '0'*17+'1'
    yield '1000'+blank,zero


def material(p,label):
    require(p.family=='stride_dma','Unsupported contract')
    rows = []
    for bit in (range(-1,18) if p.observer else [-1]):
        for drive,word in schedule(label):
            observed = int(word,2) ^ (0 if bit<0 else 1<<bit)
            rows.append(f'{drive}{word}{observed:018b}{int(bit>=0)}')
    # Independent checked transcript. Corrupt one observed pin throughout
    # each rerun, including on reset. Never feed observed pins into the oracle.
    tb = Path(design.ROOT/'monitor.sv').read_text()
    inputs='clk,driven[29],driven[28],driven[27],driven[26],driven[25:14],driven[13:6],driven[5:4],driven[3:0]'
    bus='observed' if p.observer else 'produced'
    io = f'{inputs},{bus}[17],{bus}[16:5],{bus}[4:1],{bus}[0]'
    dut = f'checker_dut dut({io},bad);' if p.observer else f'target dut({io});'
    expect,actual=('alarm','bad') if p.observer else ('expected','produced')
    after = f'if ({actual}!=={expect}) begin $display("DIFF %0d edge %b %b",i,{expect},{actual}); $finish; end'
    for key,value in dict(DEVICE=dut,ROW_BITS=67,INPUT_BITS=30,OUTPUT_BITS=18,COUNT=len(rows),
                          BEFORE='',AFTER=after).items():
        tb = tb.replace(key,str(value))
    return tb,'\n'.join(rows)+'\n',len(rows)


def probe(p,src,prefix=None):
    require(not EdgeGrade(p).policy(src),'Unapproved input')
    result = {}
    for label in PROBES:
        raw = challenge.simulate(prefix,material(p,label),ports.strip_comments(src))
        require(raw['status'] in ('pass','counterexample'),'Invalid probe execution')
        result[label] = observation(raw)
    return result


def controls(prefix=None):
    for p in (design.Contract('stride_dma',flag) for flag in (False,True)):
        for name in design.LEGAL+design.STARTS[2:]:
            results = probe(p,p.source(name),prefix)
            failed = {k for k,r in results.items() if r['status']=='counterexample'}
            expected = set()
            if name in ('first','compound'):
                expected.add('cancel')
            if name in ('second','compound'):
                expected.update(('rows','wrap','overlap','live'))
            require(failed==expected,f'{name} varied outside intended obligation: {failed}')
            yield dict(task=p.name,control=name,probes=results)


def widen(src):
    old = 'logic [3:0] bytes_left, bytes_per_row;'
    require(src.count(old)==1,'Unexpected counter declarations')
    return src.replace(old,'logic [4:0] bytes_left, bytes_per_row;')


def isolate(doc,prefix):
    """Keep base and row count fixed, crossing row stride with every legal length."""
    from .edges import score
    require(doc['slot']['trial']=='edges-1-24' and doc['terminal']['reward']==0,'Unrelated failure')
    p = design.Contract('stride_dma')
    src = doc['submission']
    require(doc['slot']['spec']==fingerprint(p.spec()) and fingerprint(src)==doc['audit']['source'],
            'Candidate identity changed')
    for name,program in [('submitted',src),('widened',widen(src))]:
        require(not EdgeGrade(p).policy(program),'Not in the allowed source subset')
        for pitch in (1,20):
            for size in range(1,17):
                mat = material(p,(5,pitch,4,size))
                obs = observation(challenge.simulate(prefix,mat,ports.strip_comments(program)))
                if name=='submitted' and size==16:
                    require(obs==dict(status='counterexample',index=1,check='edge',
                                      expected='100000000010111110',actual='100000000010100010'),
                            'Wrong counterexample')
                else:
                    require(obs==dict(status='pass',observations=mat[2]),'Unexpected failure')
                yield dict(program=name,pitch=pitch,size=size,observation=obs)
        for role in ('public','terminal'):
            mat = score.material(p,role)
            obs = observation(challenge.simulate(prefix,mat,ports.strip_comments(program)))
            require(obs['status']==('pass' if name=='widened' else 'counterexample'),
                    'Mismatch in original scoring environment')
            yield dict(program=name,role=role,observation=obs)


def sensitivity(p,src):
    """Two independent probes for checker output arriving one half edge too late."""
    from .edges import score
    import re
    require(p.observer and not EdgeGrade(p).policy(src),'Not an admitted checker')
    src = ports.strip_comments(src)
    marker = 'always_ff @(negedge clk)'
    require(src.count(marker)==1,'Unexpected clock')
    pre,tail = src.split(marker)
    require(len(re.findall(r'\bbad\s*<=',tail))==1 and tail.count('<=')==1,'Not a single alarm')
    alt = pre+'always_comb'+tail.replace('<=','=')
    require(not EdgeGrade(p).policy(alt),'Invalid timing comparison')
    tb,vec,n = score.material(p,'terminal')
    # A falling edge after initialization, before the first synchronous reset,
    # removes dependence on process ordering at time zero. Same sampled inputs.
    require(tb.count('clk=0;\n    observed=0;')==1,'Clock construction changed')
    extra = tb.replace('clk=0;\n    observed=0;', 'clk=1;\n    observed=0; #1 clk=0;')
    yield 'preamble',(extra,vec,n),src
    yield 'combinational',(tb,vec,n),alt
