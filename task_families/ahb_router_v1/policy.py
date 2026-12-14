"""Finite synthesizable source profile. This preflight is not an OS sandbox."""
import re
from verification_components.rtl_interface_v1.ports import compare, strip_comments
from .materials import ports


def header(text,nt):
    # Reuse the single-packed-range parser only after checking both PRDATA axes.
    match = re.match(r'\s*module\s+bridge\s*\(([^()]*)\)\s*;',text,re.S)
    if not match:
        return ''
    dim = r'\[\s*%d\s*:\s*0\s*\]\s*\[\s*31\s*:\s*0\s*\]\s*prdata\b'%(nt-1)
    h,n = re.subn(dim,'[31:0] prdata',match[0])
    return h if n==1 else ''


def source_policy(text,c):
    if len(text.encode())>24000 or not text.strip():
        return 'empty_or_oversized'
    s=strip_comments(text)
    if any(ch in s for ch in ('"',chr(96),chr(92),'#','$')) or '::' in s:
        return 'external_or_simulation_construct'
    if re.search(r'\b(initial|final|bind|force|release|import|export|program|class|interface|package|assume|assert|cover|config|primitive|checker|defparam|specify)\b',s):
        return 'unsupported_construct'
    names=re.findall(r'\bmodule\s+(\w+)',s)
    if not names or names[0]!='bridge' or len(set(names))!=len(names) or len(names)>8 or len(re.findall(r'\bendmodule\b',s))!=len(names):
        return 'module_contract'
    if any(x in ('tb','request_sequence','target_memory','responder','conversion_test') or x.startswith(('uvm_','svt_')) for x in names):
        return 'reserved_name'
    # Named port connections are allowed, hierarchical references are not.
    if '.' in re.sub(r'([,(])\s*\.\s*[a-zA-Z_]\w*\s*\(',r'\1(',s):
        return 'hierarchy_or_unsupported_syntax'
    nt=len(c['windows'])
    return compare(header(s,nt),header(ports(c),nt))
