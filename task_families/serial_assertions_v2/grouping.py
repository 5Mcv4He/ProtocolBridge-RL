"""Allow redundant atom parentheses, preserving every operator and submitted byte."""
from importlib.util import module_from_spec, spec_from_file_location
import re
from pathlib import Path

from task_families.diagnostics_v3.pool import ROOT, require, sha
from task_families.serial_assertions_v1 import bank
from task_families.serial_assertions_v1.property import Rule, ATOM

RELATION = re.compile(r'==|!=|&&|\|\|')


def strip_outer(text):
    text = text.strip()
    while text.startswith('('):
        level = 0
        end = None
        for i, c in enumerate(text):
            level += int(c == '(') - int(c == ')')
            if not level:
                end = i
                break
        require(end is not None, 'Unmatched opening parenthesis')
        if end != len(text)-1:
            break
        text = text[1:-1].strip()
    return text


def parse(raw):
    require(len(raw) <= 256, 'Oversize')
    body = raw.decode('ascii').strip().removesuffix(';')
    terms = re.split(r'(\|->|\|=>)', body)
    require(len(terms) == 3, 'One implication required')
    for text in terms[::2]:
        # Require independently balanced operands. An opening may not be
        # paired with a closing on the other, e.g. (valid == x) || y.
        term = strip_outer(text)
        parts = RELATION.split(term)
        require(len(parts) in (1, 2), 'Only one binary operator per side')
        for part in parts:
            atom = strip_outer(part)
            require(re.fullmatch(ATOM, atom, re.ASCII) and not re.search(r'!\s*\^', atom),
                    'Expected a single allowed atom')
    return Rule(*terms)


def sources():
    path = str(Path(__file__).resolve().relative_to(ROOT))
    return {**bank.sources(), path: sha(ROOT/path)}


def isolated_backend():
    # The v1 backend is frozen by earlier plans. Specialize an independent
    # module namespace, without modifying v1 or relaxing any oracle checks.
    spec = spec_from_file_location(bank.__package__+'._grouped_bank', bank.__file__)
    backend = module_from_spec(spec)
    spec.loader.exec_module(backend)
    backend.parse = parse
    backend.sources = sources
    return backend


BACKEND = isolated_backend()
replay = BACKEND.replay
