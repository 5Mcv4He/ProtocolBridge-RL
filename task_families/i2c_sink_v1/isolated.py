"""Orthogonal challenges. Leave archived v1/v2 controls and generators byte-identical."""
from .generate_v2 import rtl


def controls(mode):
    if mode not in ('byte','word'):
        raise ValueError('Unknown delivery width')
    clean = rtl(mode, False)
    result = {}
    for name, site in [('reset_only', '0;'), ('payload_only', '{')]:
        key = 'item_data<=' + site
        if clean.count(key) != 1:
            raise ValueError('Expected one reset assignment and one delivery site')
        result[name] = clean.replace(key, "item_data<=16'h0080 ^ " + site)
    return result
