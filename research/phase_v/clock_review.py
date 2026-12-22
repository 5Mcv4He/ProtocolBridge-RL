"""Require fresh scoring of any public pass rejected by a stricter clocked gate."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

from research.phase_ii.audit import behavior, fingerprint, require
from research.phase_iii import exchange
from .property_review import _LOCK


def witness(bank, slot, text, prefix):
    """Replay both roles on the submitted bytes, including the pinned verifier."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _, _, grader, replay = bank.bind(slot, root/'initial', prefix)
        src = root/'target.sv'
        src.write_bytes(text.encode())
        evidence = {}
        for role, expected in [('public', 1), ('terminal', 0)]:
            path = root/role
            outcome = grader.grade(src, path, role)
            require(outcome == replay(grader, path, role, fingerprint(text))
                    and outcome['source_sha256'] == fingerprint(text)
                    and outcome['reward'] == expected, 'Unconfirmed public gap')
            evidence[role] = outcome['category']
        checks = outcome['review']['checks']
        base = outcome['observation']
        primary = (checks[0] == 'transition_mismatch' and base['status'] == 'counterexample'
                   and base['expected'] != base['actual'])
        require((primary or 'counterexample' in checks) and evidence['terminal'] == 'transition_mismatch',
                'Missing functional counterexample')
        return dict(evidence, checks=checks, source=fingerprint(text), trial=slot['trial'])


def review(bank, candidates, prefix):
    return _review(bank, candidates, prefix, witness)


@contextmanager
def _review(bank, candidates, prefix, confirm):
    """Limit the historical consistency exception to reproduced discrepancies in this replay."""
    thread = get_ident()
    verified = {}
    with _LOCK:
        require(exchange.behavior is behavior, 'Nested review')

        def checked(events, initial, submitted, reward):
            try:
                return behavior(events, initial, submitted, reward)
            except ValueError as exc:
                if get_ident() != thread or str(exc) != 'Investigate same-byte disagreement':
                    raise
            final = events[-1]['version']
            require(submitted and reward == 0 and
                    {e['status'] for e in events if e.get('status') in ('PASS', 'FAIL')
                     and e['version'] == final} == {'PASS'}, 'Unexpected conflict')
            matching = [(s, text) for s, text in candidates if s['initial'] == initial
                        and fingerprint(text) == final]
            require(matching, 'No matching source')
            for slot, text in matching:
                if slot['trial'] not in verified:
                    verified[slot['trial']] = confirm(bank, slot, text, prefix)
            # Compute only the historical process fields without its equality assumption.
            # The recorded terminal zero and all observations stay unchanged.
            return behavior(events, initial, submitted, None)

        try:
            exchange.behavior = checked
            yield verified
        finally:
            exchange.behavior = behavior
