"""Freeze matched edits, fixed evidence boundaries and unlabeled question projections."""
from functools import lru_cache
from random import Random
import re
from research.phase_vi.assets import pin, require
from research.phase_vii.generalization import handoff as h
from . import dev


def source(panel):
    if panel == 'dev':
        return dev
    if panel == 'reserve':
        from . import reserve
        return reserve
    if panel == 'exotic':
        from . import exotic
        return exotic
    raise ValueError('Unknown panel')


def english(x):
    return re.sub(r'!(\w+)', r'not \1', x).replace('&&', 'and').replace('||', 'or')


def instruction(name, rule, layout='plain'):
    select, yes, no = rule
    if layout == 'plain':
        return f'{name}: when {select} is high, use {english(yes)}. Otherwise use {english(no)}.'
    if layout == 'rows':
        return f'{name}: {select}=1 -> {english(yes)} | {select}=0 -> {english(no)}.'
    raise ValueError('Unknown representation')


def prompt(source, names, clauses, reverse, mode):
    if mode == 'edit':
        start = '\n'.join(h.lines(source, names))
    else:
        start = source
    end = ('Return the whole module. Keep all other code unchanged.' if mode == 'full' else
           'Return exactly two Verilog assign statements in order: ' + ', '.join(names) + '.')
    return start+'\n'+'\n'.join(clauses[::-1] if reverse else clauses)+'\nCheck both assignments. '+end


@lru_cache(None)
def cases(panel):
    out = []
    for row in source(panel).systems():
        names = row['names']
        good = h.lines(row['good'], names)
        for mask in range(4):
            lines = [f'assign {name} = {row["errors"][i]};' if mask >> i & 1 else good[i]
                     for i, name in enumerate(names)]
            draft = h.merge(row['good'], names, lines)
            for reverse in (0,1):
                key = f'{row["obj"]}/{row["version"]}/{mask}/{reverse}'
                out.append(dict(id=key, **row, draft=draft, mask=mask, reverse=reverse))
    require(len(set(t['id'] for t in out)) == len(out), 'Duplicate cases')
    return out


def questions(panel, mode='edit', layout='plain'):
    rows = []
    for t in cases(panel):
        clauses = t['clauses'] if layout == 'original' else [instruction(n, rule, layout) for n, rule in zip(t['names'], t['rules'], strict=True)]
        text = prompt(t['draft'], t['names'], clauses, t['reverse'], mode)
        rows.append(dict(id=t['id'], prompt=text, starter=pin(t['draft'])))
    require(len({r['prompt'] for r in rows}) == len(rows), 'Duplicate prompt')
    return dict(test=rows)


VOCAB = ('source_ok accept_q enable_q wake_q route_q pulse_q flag_q trigger_q pending_q sync_q '
         'armed_q emit_q safe_q request_q ack_q valid_q block_q lock_q keep_q inhibit_q '
         'advance_q check_q slot_q allow_q fire_q select_q idle_q read_q write_q').split()
NAMES = 'dispatch drive bypass_q set_flag mark_q start_q commit_q drop_q count_q stop_q'.split()


def random_rule(fields, i, flipped):
    sel, a, b, c = fields
    neg = lambda x, flag: ('!' if flag else '')+x
    x = neg(a, bool(i & 1) ^ flipped)
    y = neg(b, bool(i & 2))
    z = neg(c, bool(i & 4))
    op = ' && ' if i & 8 else ' || '
    return (sel, x+op+y, z) if i & 16 else (sel, z, x+op+y)


def training():
    rng = Random(67028)
    data = dict(unique=[], shared=[])
    for i in range(16):
        names = rng.sample(NAMES, 2)
        fields = rng.sample(VOCAB, 8)
        patterns = [rng.randrange(32), rng.randrange(32)]
        salt = rng.randrange(4)
        def rules(variant):
            return [random_rule(fields[4*k:4*k+4], patterns[k], bool(variant >> k & 1))
                    for k in range(2)]
        def rtl(variant):
            return '\n'.join(f'assign {n} = {dev.mux(spec)};' for n, spec in zip(names, rules(variant)))
        for j in range(4):
            descriptions = [instruction(n, spec) for n, spec in zip(names, rules(j))]
            for arm in data:
                start = salt if arm == 'shared' else salt ^ [0, 2, 3, 1][j]
                draft = rtl(start)
                data[arm].append(dict(group=i, mask=start ^ j, starter=pin(draft), answer=rtl(j),
                                 prompt=prompt(draft, names, descriptions, bool(i%2), 'edit')))
    return data


def change(text, kind):
    if kind == 'sign':
        return text
    if kind == 'swap':
        a, rest = text.split('? ')
        x, y = rest.removesuffix(';').split(' : ')
        return a+'? '+y+' : '+x+';'
    require(kind == 'logic', 'Unknown change')
    return re.sub(r'&&|\|\|', lambda m: '||' if m[0] == '&&' else '&&', text)


def diversity():
    """Use the very same training rows. Alter only the damaged assignments."""
    raw = training()['unique']
    out = dict(logic=[], varied=[])
    for key in out:
        rng = Random(88012)
        kinds = ['sign', 'both', 'logic', 'swap']*16
        rng.shuffle(kinds)
        for row in raw:
            lines = row['prompt'].splitlines()
            for j, label in enumerate(row['answer'].splitlines()):
                if row['mask'] >> j & 1:
                    kind = kinds.pop() if key == 'varied' else 'logic'
                    lines[j] = change(lines[j] if kind in ('both', 'sign') else label,
                                      'logic' if kind == 'both' else kind)
            out[key].append(dict(row, prompt='\n'.join(lines), starter=pin('\n'.join(lines[:2]))))
    return out
