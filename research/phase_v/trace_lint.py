"""Standalone public check for fixed waveforms. Never simulate or propose a value."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re


def unique(pairs):
    obj = dict(pairs)
    if len(obj)!=len(pairs):
        raise ValueError('Duplicate field')
    return obj


def check(spec,raw):
    marker = 'Do NOT include rows in your file.\n'
    if spec.count(marker)!=1 or 'Keys exactly pin, a, b, clear.' not in spec:
        raise ValueError('Expected a fixed-waveform specification')
    rows = json.loads(spec.split(marker)[1].splitlines()[0])
    def fields(prefix):
        line = spec.split(prefix,1)[1].splitlines()[0]
        return {n:int(w) for n,w in re.findall(r'(\w+)\[(\d+)\]',line)}
    inp = fields('this order (brackets indicate widths in bits): ')
    out = fields('Output names and widths: ')
    if not inp or not out or not rows or any(len(r)!=len(inp) for r in rows):
        raise ValueError('Unreadable interface')
    if len(raw)>24000 or not raw.isascii():
        return 'Use ASCII, at most 24000 bytes.'
    try:
        data = json.loads(raw,object_pairs_hook=unique)
    except (ValueError,RecursionError):
        return 'Use JSON without duplicate keys.'
    if type(data) is dict and 'rows' in data:
        return 'Remove rows. The supplied history is already applied and cannot be changed.'
    if type(data) is not dict or set(data)!={'pin','a','b','clear'}:
        return 'Use only pin, a, b, clear. All four fields are required.'
    pin = data['pin']
    if type(pin) is not str or pin not in out:
        return 'Use one listed output name.'
    if any(type(data[k]) is not int or not 0<=data[k]<1<<out[pin] for k in ('a','b')):
        return 'Use unsigned integers within the selected output width.'
    event = data['clear']
    if type(event) is not list or len(event)!=3:
        return 'Expected clear = [row index, input name, bit index].'
    i,name,k = event
    if type(i) is not int or not 0<i<len(rows):
        return 'Index a non-reset row, counting the reset as row zero.'
    if type(name) is not str or name=='rst' or name not in inp:
        return 'Use a non-reset input name.'
    if type(k) is not int or not 0<=k<inp[name]:
        return 'Use a bit index within the input width.'
    if not (rows[i][list(inp).index(name)]>>k)&1:
        return 'The selected input bit is already zero.'
    return 'VALID_FORMAT_ONLY'


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('spec',type=Path)
    parser.add_argument('candidate',type=Path)
    args = parser.parse_args()
    result = check(args.spec.read_text(),args.candidate.read_bytes())
    print(result)
    raise SystemExit(int(result!='VALID_FORMAT_ONLY'))
