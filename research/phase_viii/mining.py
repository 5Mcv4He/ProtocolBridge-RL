"""Mine public edits and tested outcomes without treating a changed text as a cause.

Run with no arguments to recompute and verify the fixed cut. Use selectors() to
generate local diagnostic controls, and pairs() to retrieve verified Handoff
contrasts. Both are development evidence. Neither is an independent test set.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
import re

from research.phase_vi.assets import documents, pin, require, revisions
from research.phase_vi.pipeline import read, write
from research.phase_vi.review import rows
from research.phase_vii.archive import ROOT, load
from research.phase_vii.generalization import handoff as h, handoff_grade as grading
from research.phase_vii.generalization import handoff_closing
from research.phase_vii.generalization.handoff_plan import STUDIES

OUT = ROOT.parent / 'phase-viii' / 'mining.json'
HANDOFF = ROOT / 'handoff'
IDENT = r'[a-zA-Z_]\w*'
SKIP = re.compile(r'//[^\n]*|/\*.*?(?:\*/|\Z)|"(?:[^"\\]|\\.)*"', re.S)
# Only a single named continuous assignment with one ternary operation.
# Exclude indexed slices and nested ternaries. No HDL width inference here.
MUX = re.compile(rf'\bassign\s+({IDENT})\s*=\s*([^?:;]+)\?([^?:;]+):([^?:;]+);')
ORDER = re.compile(r'\belse\s+if\s*\(')
EDGE = re.compile(r'\b(?:pos|neg)edge\b')
NAMES = re.compile(IDENT)


@dataclass(frozen=True)
class Branch:
    select: str
    high: str
    low: str


def extract(text):
    """Lexical screen. Remove comments and strings, ignore ambiguous targets."""
    code = SKIP.sub(' ', text)
    targets = Counter(re.findall(rf'\bassign\s+({IDENT})\s*=', code))
    found = {}
    for name, test, yes, no in MUX.findall(code):
        if targets[name] != 1:
            continue
        expr = tuple(' '.join(e.split()) for e in (test, yes, no))
        if all(expr) and all(e.count('(') == e.count(')') for e in expr):
            found[name] = Branch(*expr)
    return found, bool(EDGE.search(code)), bool(ORDER.search(code))


def change(before, after):
    """Classify literal RHS deltas, leaving algebraic equivalence open."""
    if before == after:
        return 'same'
    if before.select != after.select:
        return ('selector' if (before.high, before.low) == (after.high, after.low)
                else 'selector_and_data')
    if (before.high, before.low) == (after.low, after.high):
        return 'exchanged'
    if before.high == after.high:
        return 'low'
    if before.low == after.low:
        return 'high'
    return 'both_data'


def _archives():
    for stage in ('cross-model-v1', 'phase-ii', 'phase-iii', 'phase-iv', 'phase-iv5', 'phase-iv6', 'phase-v'):
        for _, _, doc in documents(ROOT.parent / stage):
            yield stage, doc
    for doc in rows('trials'):
        yield 'phase-vi', doc
    for doc in load('agents'):
        yield 'phase-vii', doc


def snapshots():
    """Yield authenticated text versions of all archived Verilog deliverables."""
    for stage, doc in _archives():
        if not doc['task']['deliverable'].endswith(('.sv', '.v')):
            continue
        key = stage + '/' + doc.get('slot', doc)['trial']
        history = []
        for kind, step, text, expected in revisions(doc):
            sha = pin(text)
            require(sha == expected or (kind == 'initial' and not expected), 'Version changed ' + key)
            if kind == 'submission':
                require(history and sha == history[-1][1], 'Unlinked submission')
            history.append((step, sha, text, kind))
        yield key, doc, history


def simple(name, site):
    fields = (name, site.select, site.high, site.low)
    return len(set(fields)) == 4 and all(NAMES.fullmatch(x) for x in fields)


def controls(name, site):
    """Derive a scalar question from a literal routing relation, with no claim
    about whether that statement was a valid solution of the parent task.
    """
    require(simple(name, site), 'Expected four distinct identifiers')
    sel, hi, lo = site.select, site.high, site.low
    patterns = dict(correct=(hi, lo), exchanged=(lo, hi), high_only=(hi, hi), low_only=(lo, lo))
    labels = {}
    for kind, (yes, no) in patterns.items():
        misses = []
        for bits in product((0, 1), repeat=3):
            route, a, b = bits
            env = dict(zip((sel, hi, lo), bits))
            # Reference by mux equation, candidate by control flow.
            expected = (route & a) | ((1-route) & b)
            if env[yes if route else no] != expected:
                misses.append(''.join(map(str, bits)))
        labels[kind] = dict(line=f'assign {name} = {sel} ? {yes} : {no};', mismatch=misses)
    return labels


def selectors():
    """One source address per byte-distinct file and simple mux site. Scalar
    projection only. Many names and parents realize the very same function.
    """
    seen = set()
    for key, doc, history in snapshots():
        for step, sha, text, kind in history:
            if sha in seen:
                continue
            seen.add(sha)
            for name, site in extract(text)[0].items():
                if simple(name, site):
                    yield dict(key=key, task=doc['task']['task_id'], step=step, sha=sha, kind=kind,
                               role='diagnostic_only', split_group='single_scalar_mux',
                               target=name, labels=controls(name, site))


def _diff(x, y, sites):
    a, b = sites[x], sites[y]
    results = {k: change(a[k], b[k]) for k in sorted(a.keys() & b.keys()) if a[k] != b[k]}
    if results:
        return next(iter(results.values())) if len(results) == 1 else 'multiple_shared'
    if a.keys() != b.keys():
        return 'site_set_only'
    return 'stable_mux' if a else 'no_mux'


def isolated(left, right, target):
    """The rest of both files must be byte-for-byte identical."""
    def context(text):
        matches = [m for m in MUX.finditer(text) if m[1] == target]
        if len(matches) == 1:
            m = matches[0]
            return text[:m.start()], text[m.end():]
    x = context(left)
    return x is not None and x == context(right)


def tested(doc):
    """Public observations of each exact edit, with no look-ahead to a later copy."""
    step = 0
    results = defaultdict(list)
    for index, event in enumerate(doc['trace'], 1):
        if not event['executed']:
            continue
        tool = event['action']['tool']
        if tool == 'edit':
            step = event.get('action_index', index)
        if tool == 'test':
            results[step].append(event['observation'].get('status') or 'UNKNOWN')
    return results


def census():
    atlas = {r['key']: (r['family'], r['final'], r['submitted'], r['reward']) for r in load('atlas')
             if r['file'].endswith(('.sv', '.v'))}
    panels = defaultdict(Counter)
    seen, sites, lineage = {}, {}, {}
    observed = defaultdict(Counter)
    source_index = sha256()
    edits, restricted, kinds, pairs = Counter(), Counter(), Counter(), set()
    examples, names = {}, set()
    simple_sites = 0
    for key, doc, history in snapshots():
        stage = key.split('/')[0]
        require(key not in lineage, 'Duplicate trial')
        lineage[key] = {}
        panel = panels[stage]
        panel.update(episodes=1, submitted=int('submission' in doc))
        if stage != 'phase-vii':
            family, final, submitted, reward = atlas.pop(key)
            require(submitted == int('submission' in doc) and reward == doc.get('audit', {}).get('reward')
                    and final == (history[-1][1] if history else pin('')), 'Atlas mismatch '+key)
        else:
            family = doc['slot']['kind']
        prev = original = None
        tests = tested(doc)
        last = 0
        for step, sha, text, kind in history:
            panel[kind] += 1
            source_index.update(json.dumps([key, step, sha, kind], separators=(',', ':')).encode()+b'\n')
            if sha not in sites:
                found, clock, priority = extract(text)
                sites[sha] = found
                kinds.update(files=1, empty=not text.strip(), edge_token=clock,
                             else_if=priority, ternary_assign=bool(found),
                             clock_and_mux=clock and bool(found))
                for name, site in found.items():
                    if simple(name, site):
                        names.add((name, site))
                        simple_sites += 1
            if kind == 'submission':
                continue
            require(step not in lineage[key], 'Duplicate step')
            lineage[key][step] = sha
            if prev and prev != sha:
                event = _diff(prev, sha, sites)
                edits[event] += 1
                pairs.add((prev, sha))
                seen.setdefault(event, set()).add(family)
                if event in ('low', 'high', 'selector', 'selector_and_data', 'exchanged', 'both_data'):
                    a, b = sites[prev], sites[sha]
                    dest, = [k for k in a.keys() & b.keys() if a[k] != b[k]]
                    only = isolated(original, text, dest)
                    restricted[event] += int(only)
                    left = tests.get(last, ['UNTESTED'])[-1]
                    right = tests.get(step, ['UNTESTED'])[0]
                    if only:
                        observed[event][left+' to '+right] += 1
                    if event not in examples or only and not examples[event]['isolated']:
                        examples[event] = dict(key=key, step=step, old=prev, new=sha,
                                               family=family, site=dest, isolated=only,
                                               public_before=left, public_after=right)
            prev, original, last = sha, text, step
    require(not atlas, 'Missing historical RTL')
    witnesses, groups = Counter(), set()
    for row in rows('sequence-index'):
        a, b = row['parents']
        for r in (a, b):
            require(lineage[r['id']][r['step']] == r['sha'], 'Changed measured parent')
        witnesses[_diff(a['sha'], b['sha'], sites)] += 1
        groups.add(row['connected'])
    by_change = defaultdict(Counter)
    proxy_examples = {}
    for row in load('peer_edits'):
        key, step, x, y = row['key'], row['step'], row['a'], row['b']
        versions = lineage[key]
        require(versions[step] == y and versions[max(i for i in versions if i < step)] == x,
                'Unmatched adjacent edit')
        edit = _diff(x, y, sites)
        first = row['first_removed']
        moved = first and row['broken'] > 0
        by_change[edit].update(n=1, first_removed=first, first_and_broken=moved,
                               originally_agreed_then_broke=not row['before'] and bool(row['after']),
                               finished_agreeing=bool(row['before']) and not row['after'])
        if moved:
            proxy_examples.setdefault(edit, dict(key=key, step=step, old=x, new=y, family=row['family']))
    return dict(stage=panels, ordered_versions_digest=source_index.hexdigest(),
                isolated_public=observed, unique=kinds, simple_sites=simple_sites, simple_texts=len(names),
                changed_edits=edits, isolated=restricted, examples=examples, ordered_sha_pairs=len(pairs),
                family_labels={k: len(v) for k,v in seen.items()},
                finite_witnesses=witnesses, finite_connected=len(groups),
                peer_proxy=by_change, peer_examples=proxy_examples)


def handoff():
    """All finished Handoff responses once, including malformed output.

    Only use the previously released paired pin verdicts and version digests.
    No regrading against a new target and no inference from an unseen system.
    """
    events = {(r['run'], r['id']): r for r in load('deltas', HANDOFF)}
    for study in (*STUDIES, 'closing'):
        if study == 'closing':
            panel, mode = None, 'full'
            prompts = handoff_closing.inputs()['test']
            tasks = [t for _, t in handoff_closing.examples() for _ in handoff_closing.HINTS]
        else:
            panel, mode, _ = STUDIES[study]
            prompts = h.inputs(panel, mode)['test']
            tasks = list(h.tasks(panel))
        for job in load(study, HANDOFF):
            result = job['result']
            for prompt, task, answer, verdict in zip(prompts, tasks, result['rows'],
                                                      job['grade']['rows'], strict=True):
                key = (job['run'], prompt['id'])
                text = answer['text']
                require(key[1] == answer['id'] == verdict['id'] and pin(text) == verdict['answer']
                        and pin(task['draft']) == verdict['starter'], 'Unmatched receipt')
                rtl = grading.revision(task, grading.unwrap(text), mode)
                require((pin(rtl) if rtl else None) == verdict.get('module'), 'Changed candidate')
                event = events.pop(key, None)
                if panel in ('blind', 'camouflage', 'replica'):
                    require(event and event['source'] == verdict.get('module'), 'Missing pin delta')
                if event and 'after' in event:
                    require((not event['after']) == verdict['passed'], 'Inconsistent pin delta')
                observed = verdict['category'] in ('pass', 'mismatch',
                                                    'transition_mismatch/transition_mismatch')
                # Keep variants and repeated prompts under their engineering parent.
                question = pin(json.dumps([mode, prompt['prompt']], ensure_ascii=False))
                yield dict(study=study, run=key[0], id=key[1], mode=mode, parent=task['obj'],
                           spec=f"{task['obj']}/{task['version']}", mask=task['mask'],
                           question=question, prompt=prompt['prompt'], answer=text,
                           initial=verdict['starter'], module=verdict.get('module'),
                           passed=verdict['passed'], category=verdict['category'],
                           comparable=observed and verdict['scope'] and not verdict['fenced'],
                           errors=event)
    require(not events, 'Excess pin deltas')


def pairs(records=None):
    """One deterministic contrast per exact problem with two functional outcomes.

    Pairing across different adapters does not imply a learning effect. Keep
    the parent intact. No terminal information is placed in the model prompt.
    """
    groups = defaultdict(dict)
    labels = {}
    for r in handoff() if records is None else records:
        if r['comparable']:
            label = labels.setdefault((r['question'], r['module']), r['passed'])
            require(label == r['passed'], 'Conflicting grades for the same answer')
            bucket = groups[r['question']]
            prior = bucket.get(r['passed'])
            if not prior or (r['module'], r['run']) < (prior['module'], prior['run']):
                bucket[r['passed']] = r
    for question, bucket in sorted(groups.items()):
        if len(bucket) != 2:
            continue
        good, bad = bucket[True], bucket[False]
        require(all(good[k] == bad[k] for k in ('prompt', 'mode', 'parent', 'spec', 'initial', 'mask'))
                and good['module'] != bad['module'], 'Inconsistent pair identity')
        yield dict(question=question, split_group=good['parent'], role='diagnostic_only',
                   mode=good['mode'], damaged=bool(good['mask']), prompt=good['prompt'],
                   chosen=good['answer'], rejected=bad['answer'], initial=good['initial'],
                   receipts=[[r['run'], r['id'], r['module']] for r in (good, bad)])


def contrasts():
    answers = list(handoff())
    by_study = defaultdict(Counter)
    seen = set()
    for r in answers:
        key = r['run'], r['id']
        require(key not in seen, 'Duplicate answer')
        seen.add(key)
        ev = r['errors']
        b = by_study[r['study']]
        b.update(n=1, comparable=r['comparable'], functional=r['passed'],
                 counted_pass=r['passed'] and r['comparable'])
        if ev and 'after' in ev:
            b.update(measured=1, first_removed=ev['first_removed'],
                     new_error_with_first_removed=ev['first_removed'] and bool(ev['regressed']))
    examples = {}
    links = list(pairs(answers))
    digest = pin(json.dumps([item['receipts'] for item in links], sort_keys=True))
    counts = defaultdict(Counter)
    for r in links:
        cell = 'repair' if r['damaged'] else 'preservation'
        counts[r['split_group']][cell] += 1
        examples.setdefault(cell+'/'+r['mode'], dict(question=r['question'], receipts=r['receipts']))
    distributions = defaultdict(Counter)
    for item in links:
        distributions[item['mode']]['repair' if item['damaged'] else 'preservation'] += 1
    return dict(studies=by_study, by_mode=distributions, parents=len({r['parent'] for r in answers}),
                specs=len({r['spec'] for r in answers}), initial=len({r['initial'] for r in answers}),
                questions=len({r['question'] for r in answers}),
                modules=len({r['module'] for r in answers if r['module']}),
                contrasts=len(links), receipts_digest=digest, by_object=counts, examples=examples)


def report():
    return dict(version=1, public_rtl=census(), handoff=contrasts(),
                limits=[
                    'Public Verilog episodes in the historical atlas and VII agent release only.',
                    'Byte hashes include initial, intermediate, empty and malformed artifacts.',
                    'One single-level ternary per unique assign destination. Other RTL can change too.',
                    'isolated requires identical bytes outside one such assignment. Public status is last before and first after.',
                    'The simple_texts denominator counts distinct identifier tuples. All project to one schema.',
                    'Finite witnesses distinguish two revisions, without assigning design correctness.',
                    'Peer agreement is a limited behavioral proxy. Family labels can be related.',
                    'Scalar projections use abstract Boolean ports. Parent widths and reachability may differ.',
                    'Handoff pairs require an in-scope measurable pass and mismatch on identical prompts.',
                    'All derived contrasts are historical diagnostics. Exclude these objects from independent tests.',
                ])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    data = report()
    if args.publish:
        write(OUT, data)
    require(data == read(OUT), 'Changed mining result')
    print(json.dumps(dict(files=data['public_rtl']['unique'], contrasts=data['handoff']['contrasts'])))
