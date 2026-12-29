"""Post-hoc challenge for pin passes. Historical grades and the solver stay untouched.

The 16-row local test checks the stated gate contract, even when the surrounding
state machine masks an error. It cannot certify expressions using extra state.
Run audit() with IV set to replay the controls. No learned outputs are required.
"""
from functools import lru_cache
import os
import re

from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import handoff as h, handoff_grade as grade, pins, whole
from . import oracle, tasks, verify


# Control bits occupy the high byte. Include the smallest snapshot witness first.
EVENTS = ((1, 0), (0, 0x0800)) + tuple(
    event for byte in (0, 255)
    for event in [(1, 0), *((0, (cmd << 8) | byte) for cmd in range(256))])


@lru_cache(1024)
def _trace(source, prefix):
    return tuple(pins.simulate(source, EVENTS)[0])


@lru_cache(64)
def _truth(panel, obj, version):
    return tuple(tasks.source(panel)._MODELS[obj](version, EVENTS))


@lru_cache(2048)
def _table(names, expression, prefix):
    return tuple(next(oracle.measure([(names, expression)])))


def _check(rule, expr, prefix):
    names = tuple(sorted(set(re.findall(oracle.IDENT, ' '.join(rule)))))
    require(len(names) == 4, 'Local truth table requires four independent bits')
    extra = sorted(set(re.findall(oracle.IDENT, expr)) - set(names))
    if extra:
        return dict(status='unknown', extra=extra)
    # Only remap scalar names. Indexing, calls and sized literals can change
    # meaning when mapped to bits of a common bus. Do not count as errors.
    if not re.fullmatch(r'[\w\s!~&|^?:(){}=,<>]+', expr) or re.search(r'\w\s*\(', expr):
        return dict(status='unknown', reason='unsupported_expression')
    try:
        observed = _table(names, expr, prefix)
    except ValueError as error:
        if not str(error).startswith(('Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            raise
        return dict(status='unknown', reason='unmeasured_table')
    expected = oracle.expected(names, rule)
    mistakes = [i for i, (x, y) in enumerate(zip(expected, observed, strict=True)) if x != y]
    return dict(status='contradicted' if mistakes else 'confirmed', inputs=list(names),
                mismatches=mistakes, table=''.join(map(str, observed)))


def confirm(panel, t, text):
    """Supplement a v1 pin pass, using the complete delivered module.

    Confirmed means the bounded extra pins and both free scalar functions
    match. It is not an unbounded proof for an arbitrary module.
    """
    result = dict(status='unknown', candidate=pin(text))
    if not whole.permitted(text):
        return dict(result, reason='unsupported_module')
    source = whole.ports.strip_comments(text)
    if not grade.scope(dict(t, draft=t.get('draft', t['good'])), source, 'full'):
        return dict(result, reason='outside_edit_scope')
    prefix = os.environ.get('IV')
    expected = _truth(panel, t['obj'], t['version'])
    try:
        actual = _trace(source, prefix)
    except ValueError as error:
        if not str(error).startswith(('Trusted core failed to compile:', 'Incomplete or unknown measurement')):
            raise
        # Never infer a behavioral mismatch from a failed tool invocation.
        require(_trace(t['good'], prefix) == expected, 'Failed supplemental reference')
        return dict(result, reason='unmeasured_pins')
    failures = [i for i, (x, y) in enumerate(zip(expected, actual, strict=True)) if x != y]
    result.update(edges=len(actual), mismatches=len(failures), pins=pin(str(actual)))
    if failures:
        i = failures[0]
        result['first'] = dict(edge=i+1, event=list(EVENTS[i]), expected=expected[i], actual=actual[i])
    exprs = oracle.expressions(source)
    gates = {n:_check(rule, exprs[n], prefix) for n,rule in zip(t['names'], t['rules'], strict=True)}
    states = {r['status'] for r in gates.values()}
    if failures or 'contradicted' in states:
        result['status'] = 'contradicted'
    elif states == {'confirmed'}:
        result['status'] = 'confirmed'
    return dict(result, gates=gates)


def _read_gate(t, source, event):
    """Observe both internal signals after a reset and one event on a diagnostic copy."""
    body, n = re.subn(r'\bassign y\s*=[^;]+;', "assign y = {14'b0," + ','.join(t['names']) + '};', source)
    require(n == 1, 'Unexpected observation port')
    return pins.simulate(body, [(1,0), (0,event)])[0][-1]


def audit():
    """Intentionally constructed controls. The masked cases start in empty state."""
    by_object = {x['obj']:x for x in tasks.cases('dev')
                 if x['mask'] == 3 and not x['version'] and not x['reverse']}
    out = []
    for obj, kind, event in [('snapshot','correct',0x0800), ('snapshot','reduction',0x0800),
                             ('snapshot','payload',0x0800), ('snapshot','masked',0x8000),
                             ('lane','masked',0x1000), ('accumulator','masked',0)]:
        t = by_object[obj]
        first, second = h.lines(t['good'], t['names'])
        if kind == 'reduction':
            first = first.replace('trigger && enable', '&{trigger,enable}')
        if kind == 'payload':
            first = 'assign capture = (d[7:0] != 0) && (auto_mode ? (trigger && enable) : (force_in));'
        if kind == 'masked':
            guard = dict(snapshot='pending', lane='(accept || head != tail)',
                         accumulator='(amount != 0)')[obj]
            lhs, rhs = second.split(' = ')
            second = f'{lhs} = {guard} && ({rhs[:-1]});'
        text = h.merge(t['draft'], t['names'], [first, second])
        errors = verify.mismatches('dev', t, text)
        require(errors == set(), 'Historical pin expectation changed')
        check = confirm('dev', t, text)
        expected = _read_gate(t, t['good'], event)
        actual = _read_gate(t, text, event)
        require((expected != actual) == (kind in ('payload','masked')), 'Invalid instrumented witness')
        require(check['status'] == dict(payload='contradicted', masked='unknown').get(kind, 'confirmed'),
                'Unexpected control verdict')
        edit = grade.scope(t, first+'\n'+second, 'edit')
        require(edit == (kind != 'reduction'), 'Editor policy drift')
        out.append(dict(id=t['id'], kind=kind, v1_pin_errors=len(errors), edit_scope=edit,
                        full_scope=grade.scope(t,text,'full'), supplemental=check,
                        diagnostic=dict(event=[0,event], gate_order=t['names'],
                                        expected=expected, actual=actual)))
    return dict(version='supplemental-gates-v1', rows=out)
