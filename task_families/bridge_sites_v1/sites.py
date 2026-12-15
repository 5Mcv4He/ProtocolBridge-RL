"""Bind one repair site per frozen router, request queue and decoupled bridge."""
from pathlib import Path

from scripts.legacy_family_v3 import HOME, ROOT, TARGETS, quality, read, sha, require

DIR = 'task_families/bridge_sites_v1/'
SITES = {
    '002': ('prdata[31:0]', ('prdata[31:0]', 'prdata[63:32]', 'prdata[95:64]',
            'prdata[32*target+:32]', 'prdata[target*32+:32]'),
            'the read-data source at completed APB reads'),
    '003': ('(bpop || (state==ACCESS && pready && pwrite))',
            ('bpop', 'rpop', 'apush', 'wpush', 's_bvalid', "1'b0", "1'b1"),
            'the second event in the AW occupancy case selector'),
    '004': ('rdq[xt]', ('rdq[xh]', 'rdq[xt]', 'rdq[0]', 'rdq[1]', 'rdq[2]'),
            'the source of the continuous s_rdata assignment (first occurrence)'),
}


def original(key, name):
    f = ROOT/name
    require(sha(f)==read(quality(key)/'freeze.json')['files'][name],'Changed historical material')
    return f.read_text()


def base(key):
    path, = [n for n in read(quality(key)/'freeze.json')['files'] if n.endswith('/spec.md') and n.startswith('tasks/')]
    return Path(path).parent.name


def fixture(key, reference=False):
    control = 'reference' if reference else TARGETS[key][1]
    return original(key, f'fixtures/task{key}/{control}.sv')


def choices(key):
    anchor, options, _ = SITES[key]
    left,right = fixture(key).split(anchor,1)
    return [(left+o+right).encode() for o in dict.fromkeys((anchor,*options))]


def accepts(key, raw):
    if len(raw)>8192 or not raw.isascii():
        return False
    anchor, options, _ = SITES[key]
    lhs,rhs = fixture(key).split(anchor,1)
    if not raw.startswith(lhs.encode()) or not raw.endswith(rhs.encode()):
        return False
    # Whitespace may surround the expression but never merge/split tokens.
    return raw.decode()[len(lhs):-len(rhs)].strip(' \n\t') in (anchor,*options)


def description(key):
    anchor, options, site = SITES[key]
    names = ', '.join('`'+v+'`' for v in sorted(set(options+(anchor,))))
    return f"""# Repair {site}

This bridge contains one injected defect. Replace only `{anchor}` at
{site} in `bridge.sv`. Submit the full source. Use one of these
expressions exactly, with optional surrounding spaces, tabs or line breaks.

{names}

Keep all other bytes intact. Public tests check the affected site at the
pins. A terminal pass requires an independent pin run and the complete
bridge campaign. A separate pin replay varies the stimulus for evaluation.
Submit explicitly. The original bridge requirements follow.

"""+original(key,'tasks/'+base(key)+'/spec.md')
