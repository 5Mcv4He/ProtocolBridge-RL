"""Secondary analysis only. Strip exactly one closed code block, never complete a missing module."""
import re
from .whole import grade


def remove_fence(text):
    found=re.fullmatch(r'\s*```(?:systemverilog|verilog|sv)?[ \t]*\r?\n([^`]+)\r?\n```\s*',text,re.I)
    return found[1].strip() if found else text


def sensitivity(result):
    changed=[]
    for r in result['rows']:
        changed.append(dict(r,text=remove_fence(r['text'])))
    outcome=grade(changed)
    return [dict(wrapped=y['text']!=z['text'],**v)
        for y,z,v in zip(result['rows'],changed,outcome['rows'],strict=True)]
