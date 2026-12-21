"""Small partitions synthesized separately. Include deliberately faulty catalog entries."""
from itertools import combinations
from pathlib import Path
from research.phase_ii.audit import require

# Output indices in ascending order. All outputs must be masked by qual.
DESIGNS = {
    'carry': ['({1\'b0,a['+str(i)+':0]}+{1\'b0,b['+str(i)+':0]}) >> '+str(i+1) for i in range(4)],
    'syndrome': ['^({a,b} & 8\'h'+mask+')' for mask in ('55','66','78','ff')],
    'arbitrate': ['a[0] && b[0]']+[
        f'a[{i}] && b[{i}] && !(|(a[{i-1}:0] & b[{i-1}:0]))' for i in range(1,4)],
    'level': [f"({{1'b0,a}} + {{1'b0,b}}) >= {level}" for level in (4,8,12,16)],
}
FAULTS = ('hold','bypass','both','wrong')


def cases():
    for design in DESIGNS:
        for size in (1,2):
            for pins in combinations(range(4),size):
                yield design,pins,'clean'
        for i,fault in enumerate(FAULTS):
            yield design,(i,),fault


def key(design,pins,mode):
    return design+'_'+''.join(map(str,pins))+'_'+mode


def rtl(design,pins,mode):
    require((design,pins,mode) in cases(),'Unsupported partition')
    text = f"""module target(input [3:0] a,b,input qual,output reg [{len(pins)-1}:0] result);
"""
    for n,i in enumerate(pins):
        expr = DESIGNS[design][i]
        text += f'wire d{n} = {expr};\n'
    value = '{'+','.join(f'd{i}' for i in reversed(range(len(pins))))+'}'
    mask = '1' if mode in ('bypass','both') else 'qual'
    body = f'({mask}) ? {value} : 0'
    if mode=='hold':
        body = 'qual'
    if mode=='wrong':
        body = f'qual ? ~{value} : 0'
    if mode in ('hold','both'):
        enable = 'qual' if mode=='hold' else 'a[3]'
        text += f'always @* if({enable}) result = {value};\n'
    else:
        text += f'always @* result = {body};\n'
    return text+'endmodule\n'


def script():
    t = Path('verifier/bitfold_synth/dc.tcl').read_text().replace('bitfold','target')
    return t.replace('set w [write','''set inputs [all_fanin -flat -to [all_outputs]]
puts "PB_QUAL=[sizeof_collection [filter_collection $inputs {full_name == qual}]]"
set w [write''')
