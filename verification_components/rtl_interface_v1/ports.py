"""Parse a bounded ANSI header without rewriting submitted SystemVerilog.

Supported: one unparameterized module, ordered ANSI ports, input/output/inout,
optional wire/reg/logic and unsigned, scalar or a single literal packed range.
A repeated direction begins a fresh declaration; otherwise direction/type/range
are inherited within the declaration's comma-separated identifier list.

This is not a full SV frontend. Unsupported syntax is explicit, never guessed.
The caller still enforces its source restrictions and invokes the real compiler.
"""
import re

class UnsupportedHeader(ValueError):pass


def strip_comments(text):
    return re.sub(r'/\*.*?\*/|//[^\n]*',' ',text,flags=re.S)


def ports(text):
    s=strip_comments(text)
    match=re.match(r'\s*module\s+([A-Za-z_][A-Za-z_0-9]*)\s*\(([^()]*)\)\s*;',s,re.S)
    if not match:raise UnsupportedHeader('Bounded ANSI module header required')
    result=[];seen=set();direction=None;bounds=None;signed=False
    for field in match[2].split(','):
        raw=field.strip()
        tokens=re.findall(r'[A-Za-z_][A-Za-z_0-9]*|[0-9]+|[\[\]:]',raw)
        if ''.join(tokens)!=re.sub(r'\s+','',raw) or not tokens:raise UnsupportedHeader('Unsupported header token')
        if tokens[0] in ('input','output','inout'):
            direction=tokens.pop(0);bounds=None;signed=False
            if tokens and tokens[0] in ('wire','reg','logic'):tokens.pop(0)
            if tokens and tokens[0] in ('signed','unsigned'):signed=tokens.pop(0)=='signed'
            if tokens and tokens[0]=='[':
                if len(tokens)<6 or tokens[2]!=':' or tokens[4]!=']' or not tokens[1].isdigit() or not tokens[3].isdigit():raise UnsupportedHeader('Literal packed range required')
                bounds=(int(tokens[1]),int(tokens[3]));tokens=tokens[5:]
                if max(bounds)>65535:raise UnsupportedHeader('Range outside bounded interface domain')
        elif direction is None:raise UnsupportedHeader('ANSI direction required')
        if len(tokens)!=1 or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',tokens[0]):raise UnsupportedHeader('One identifier per comma field required')
        name=tokens[0]
        if name in seen:raise UnsupportedHeader('Duplicate port')
        seen.add(name);result.append(dict(name=name,direction=direction,bounds=bounds,signed=signed))
    return match[1],result


def compare(candidate,expected):
    try:actual=ports(candidate);reference=ports(expected)
    except UnsupportedHeader:return 'unsupported_interface_syntax'
    return None if actual==reference else 'fixed_interface'
