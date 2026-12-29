"""Matched repair probes with exactly the original operands at each gate."""
from itertools import product
import re

from research.phase_vi.assets import pin, require
from . import handoff as h, handoff_sources as source, handoff_training as training


# Keep input order as well as membership. Both arbiter contracts can share
# one faulty draft because they use the same operands at each gate.
_FAULTS = {
    ("spill", 0): ("wr && !full || rd", "rd && !full"),
    ("spill", 1): ("wr || !full", "rd && (full && wr)"),
    ("fetch", 0): ("launch && (!flush && !pending || reply)", "pending && reply && flush"),
    ("fetch", 1): ("launch && (pending || flush)", "pending || reply"),
    ("credit", 0): ("offer && !(empty && pause)", "grant && !full && pause"),
    ("credit", 1): ("offer && !empty && (!pause && urgent)", "grant || !full"),
    ("arbiter", 0): ("ready && req_a && (!req_b && !last_a)", "ready && req_b && !req_a || last_a"),
    ("arbiter", 1): ("ready && req_a && (!req_b && !last_a)", "ready && req_b && !req_a || last_a"),
}
_WORD = re.compile(r"\b[A-Za-z_]\w*\b")


def _rhs(line):
    return line.split(" = ", 1)[1][:-1]


def _good(row):
    return [_rhs(line) for line in h.lines(row["good"], row["names"])]


def systems() -> list[dict]:
    rows = source.systems()
    for row in rows:
        row["errors"] = list(_FAULTS[row["obj"], row["version"]])
        for correct, fault in zip(_good(row), row["errors"], strict=True):
            require(correct != fault and _WORD.findall(correct) == _WORD.findall(fault),
                    "Changed gate operands")
    return rows


def controls() -> list[dict]:
    """Compare each injected fault against both contracts and their hybrids."""
    rows = systems()
    references = {(r["obj"], r["version"]): _good(r) for r in rows}
    results = []
    for row in rows:
        obj, version = row["obj"], row["version"]
        choices = dict(good=references[obj, version], fault=row["errors"],
                       other=references[obj, 1 - version])
        seen = [set() for _ in source._SEEDS]
        for pair in product(choices, repeat=2):
            mask = None if "other" in pair else sum(1 << j for j, k in enumerate(pair) if k == "fault")
            lines = [f"assign {name} = {choices[pair[j]][j]};" for j, name in enumerate(row["names"])]
            inputs = [sorted(set(_WORD.findall(_rhs(line)))) for line in lines]
            src = h.edit(row["good"], row["names"], "\n".join(lines))
            label = f"{obj}/{version}/{'_'.join(pair)}"
            require(src is not None, "Invalid edit " + label)
            result = source.check(obj, version, src)
            category = "pass" if mask == 0 else "mismatch"
            require(result["category"] == category
                    and all(bool(n) == (mask != 0) for n in result["errors"]), "Weak control " + label)
            traces = []
            for seed, prior in zip(source._SEEDS, seen, strict=True):
                trace = source._trace(obj, src, seed)
                require(trace not in prior, "Indistinguishable gates " + label)
                prior.add(trace)
                traces.append(pin(str(trace)))
            results.append(dict(obj=obj, version=version, case="_".join(pair), mask=mask,
                                operands=inputs, sha=pin(src), traces=traces, **result))
    return results


def _signals(rows, trim, start_mask):
    bits = correct = damaged = detected = exact = 0
    for row in rows:
        # Only scalar declarations from the visible, unchanged module shell.
        decls = re.findall(r"^(?:wire|reg) ([A-Za-z_][^;]*);", row["good"], re.M)
        names = {s.split("=")[0].strip() for decl in decls for s in decl.split(",")} - set(row["names"])
        rules = [s.partition(", even during ")[0] if trim else s for s in row["clauses"]]
        required = [set(_WORD.findall(s)) & names for s in rules]
        clean = _good(row)
        for mask in range(start_mask, 4):
            predicted = 0
            for j in range(2):
                bit = 1 << j
                expr = row["errors"][j] if mask & bit else clean[j]
                if set(_WORD.findall(expr)) != required[j]:
                    predicted |= bit
            # The two presentation orders have identical signal sets per gate.
            bits += 4
            correct += 2 * (2 - (mask ^ predicted).bit_count())
            damaged += 2 * mask.bit_count()
            detected += 2 * (mask & predicted).bit_count()
            exact += 2 * (mask == predicted)
    return dict(bits=bits, correct=correct, damaged=damaged, detected=detected,
                tasks=bits // 2, exact_masks=exact)


def _template(rhs):
    # Lexical matching only. Preserve operator order, polarity and parentheses.
    names = {}
    return _WORD.sub(lambda m: str(names.setdefault(m[0], len(names))), rhs).replace(" ", "")


def shortcut() -> dict:
    """Measure damage localization and answer-template overlap, without inference."""
    original = source.systems()
    targets = [_template(rhs) for row in original for rhs in _good(row)]
    groups = dict(first=h.training(), second=training.generate()[0],
                  balanced=training.generate(balanced=True)[0])
    templates = {group: {_template(_rhs(line)) for rows in arms.values() for r in rows
                         for line in r["answer"].splitlines()} for group, arms in groups.items()}
    templates["union"] = set().union(*templates.values())
    def audit(start_mask):
        return {k: dict(raw=_signals(rows, False, start_mask), trimmed=_signals(rows, True, start_mask))
                for k, rows in (("blind", original), ("camouflage", systems()))}

    return dict(
        assumptions=[
            "Use the module's scalar signal vocabulary, also assumed known in snippet mode.",
            "Predict damage when the clause and RHS signal sets differ. Trim removes ', even during ...'.",
            "Count both clause orders. A correct mask only locates damage, without proposing a repair.",
            "Panels include the 16 shared clean prompts. Damaged-only counts exclude those prompts.",
            "Both panels share labels. Rename RHS operands by first occurrence and ignore spaces.",
        ],
        panels=audit(0),
        damaged_only=audit(1),
        templates={k: dict(total=len(targets), matched=sum(t in observed for t in targets),
                           distinct_train=len(observed), distinct_target=len(set(targets)),
                           distinct_matched=len(set(targets) & observed))
                   for k, observed in templates.items()},
    )
