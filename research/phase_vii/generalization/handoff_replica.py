"""Fresh four-input contracts for a fault latch and a windowed edge counter."""
from functools import lru_cache
from itertools import product
import os
from random import Random

from research.phase_vi.assets import pin, require
from . import pins, whole
from .handoff_sources import _Design, _Gate, _Rule, _source


_DESIGNS = {
    "alarm": _Design(
        """wire trip = d[8], armed = d[9], inject = d[10];
wire ack = d[11], safe = d[12], service = d[13];
reg latched;
reg [6:0] hits;
reg [7:0] cause;
@gates@
always @(posedge clk) begin
 if (rst) begin latched <= 0; hits <= 0; cause <= 0; end
 else if (capture) begin
   latched <= 1;
   hits <= hits + 1;
   cause <= d[7:0];
 end else if (dismiss) begin latched <= 0; cause <= 0; end
end
assign y = {latched,hits,cause};""",
        (
            _Gate("capture", "((trip && armed) || inject) && !latched",
                  _Rule("(trip && armed) || (inject && !latched)",
                        "!((!trip || !armed) && (!inject || latched))",
                        "Assert capture on every armed trip, or on inject while latched is clear."),
                  _Rule("(trip && armed && !latched) || inject",
                        "!((!trip || !armed || latched) && !inject)",
                        "Assert capture on every inject, or on an armed trip while latched is clear.")),
            _Gate("dismiss", "ack && (safe || service) && !trip",
                  _Rule("ack && (safe || (service && !trip))",
                        "!(!ack || (!safe && (!service || trip)))",
                        "Assert dismiss on ack if safe is set or if service is set with trip clear."),
                  _Rule("(ack && safe) || (service && !trip)",
                        "!((!ack || !safe) && (!service || trip))",
                        "Assert dismiss on ack with safe set, or independently on service with trip clear.")),
        ),
        # Retrigger both sources, then exercise each clearing path during a live alarm.
        ((3, 3, 4, 4, 0), (4, 25, 0, 3, 32, 0), (3, 40, 4, 27, 24), (4, 33, 56, 3, 63)),
    ),
    "edge_meter": _Design(
        """wire level = d[8], up_sel = d[9], down_sel = d[10];
wire strobe = d[11], timeout = d[12], gate = d[13], sync = d[14];
reg previous;
wire rose = level && !previous, fell = !level && previous;
reg [7:0] running, measured;
@gates@
always @(posedge clk) begin
 if (rst) begin previous <= 0; running <= 0; measured <= 0; end
 else begin
   previous <= level;
   if (publish) begin measured <= running; running <= {7'b0,increment}; end
   else if (increment) running <= running + 1;
 end
end
assign y = {measured,running};""",
        (
            _Gate("increment", "(rose && up_sel) || (fell && !down_sel)",
                  _Rule("(rose && up_sel) || (fell && down_sel)",
                        "!((!rose || !up_sel) && (!fell || !down_sel))",
                        "Assert increment on rose with up_sel high or on fell with down_sel high."),
                  _Rule("(rose && !up_sel) || (fell && !down_sel)",
                        "!((!rose || up_sel) && (!fell || down_sel))",
                        "Assert increment on rose with up_sel low or on fell with down_sel low.")),
            _Gate("publish", "strobe || (timeout && gate) || sync",
                  _Rule("(strobe || timeout) && (gate || sync)",
                        "!((!strobe && !timeout) || (!gate && !sync))",
                        "Assert publish for strobe or timeout only if at least one of gate and sync is high."),
                  _Rule("((strobe || timeout) && gate) || sync",
                        "!(((!strobe && !timeout) || !gate) && !sync)",
                        "Assert publish for strobe or timeout with gate high, or unconditionally on sync.")),
        ),
        # Steady levels, opposite edge masks, blocked boundaries and a sample on a boundary.
        ((3, 3, 4, 8, 1, 0, 64), (1, 0, 3, 4, 64, 16, 72), (3, 44, 1, 48, 0, 80, 7, 6)),
    ),
}


def systems() -> list[dict]:
    rows = []
    for obj, design in _DESIGNS.items():
        for v in (0, 1):
            rules = [g.rule(v) for g in design.gates]
            rows.append(dict(obj=obj, version=v, good=_source(design, [r.rhs for r in rules]),
                             names=[g.name for g in design.gates], errors=[g.fault for g in design.gates],
                             clauses=[r.clause for r in rules]))
    return rows


def _alarm(version, seq):
    # The pending record can hold reason zero. A fresh fault wins over a clear.
    reason = None
    hits = 0
    for rst, word in seq:
        if rst:
            reason, hits = None, 0
        else:
            flags = word >> 8
            hardware = flags & 3 == 3
            software = bool(flags & 4)
            if reason is not None:
                if version:
                    hardware = False
                else:
                    software = False
            if hardware or software:
                reason, hits = word & 255, (hits + 1) % 128
            elif flags & 24 == 24:
                reason = None
            elif flags & 33 == 32 and (version or flags & 8):
                reason = None
        yield ((reason is not None) << 15) | (hits << 8) | (reason or 0)


def _edge_meter(version, seq):
    last = total = closed = 0
    for rst, word in seq:
        if rst:
            last = total = closed = 0
        else:
            flags = word >> 8
            level = flags & 1
            if flags & 64:
                boundary = version == 1 or bool(flags & 24)
            else:
                boundary = bool(flags & 32 and flags & 24)
            if boundary:
                closed, total = total, 0
            if level != last:
                selector = 2 if level else 4
                if bool(flags & selector) != bool(version):
                    total = (total + 1) % 256
            last = level
        yield (closed << 8) | total


_SEEDS = (43279, 75109)
_MODELS = {"alarm": _alarm, "edge_meter": _edge_meter}


@lru_cache(None)
def _stimulus(obj, seed):
    rng = Random(seed)
    events = []
    for burst in _DESIGNS[obj].bursts:
        events.append((1, rng.randrange(65536)))
        events.extend((0, cmd * 256 + rng.randrange(256)) for cmd in burst)
    # Also cross a counter wrap with no intervening reset or publication.
    events.append((1, 65535))
    if obj == "alarm":
        events.extend((0, 7 * 256 + (i & 255)) for i in range(131))
    else:
        for selectors in (6, 0):
            events.extend((0, (selectors | (i & 1)) << 8) for i in range(260))
            events.append((0, 40 << 8))
    for _ in range(3):
        events.append((1, rng.randrange(65536)))
        events.extend((0, rng.randrange(65536)) for _ in range(128))
    return tuple(events)


@lru_cache(None)
def _truth(obj, version, seed):
    return tuple(_MODELS[obj](version, _stimulus(obj, seed)))


@lru_cache(96)
def _measure(obj, src, seed, _prefix, simulate):
    seq = _stimulus(obj, seed)
    try:
        return tuple(simulate(whole.ports.strip_comments(src), seq)[0])
    except ValueError as exc:
        if not str(exc).startswith(("Trusted core failed to compile:", "Incomplete or unknown measurement")):
            raise
        design = _DESIGNS[obj]
        reference = _source(design, [g.first.rhs for g in design.gates])
        values, _ = simulate(reference, seq)
        require(tuple(values) == _truth(obj, 0, seed), "Simulator failed known-good replay")
        return None


def _trace(obj, src, seed):
    return _measure(obj, src, seed, os.environ.get("IV"), pins.simulate)


def check(obj: str, version: int, src: str) -> dict:
    require(obj in _DESIGNS and version in (0, 1), "Unknown replica task")
    if not whole.permitted(src):
        return dict(category="invalid", errors=None)
    errors = []
    for seed in _SEEDS:
        values = _trace(obj, src, seed)
        if values is None:
            return dict(category="compile", errors=None)
        errors.append(sum(x != y for x, y in zip(values, _truth(obj, version, seed), strict=True)))
    return dict(category="mismatch" if any(errors) else "pass", errors=errors)


def controls() -> list[dict]:
    """Measure three choices at each gate and a separate De Morgan alternative."""
    evidence = []
    for row in systems():
        obj, version = row["obj"], row["version"]
        design = _DESIGNS[obj]
        choices = dict(good=[g.rule(version).rhs for g in design.gates], fault=row["errors"],
                       other=[g.rule(1 - version).rhs for g in design.gates])
        cases = {f"{a}_{b}": (choices[a][0], choices[b][1]) for a, b in product(choices, repeat=2)}
        cases["alternative"] = [g.rule(version).alternative for g in design.gates]
        seen = [set() for _ in _SEEDS]
        for case, expressions in cases.items():
            src = _source(design, expressions)
            result = check(obj, version, src)
            valid = case in ("good_good", "alternative")
            label = f"{obj}/{version}/{case}"
            require(result["category"] == ("pass" if valid else "mismatch")
                    and all(bool(n) != valid for n in result["errors"]), "Weak control " + label)
            traces = [_trace(obj, src, k) for k in _SEEDS]
            if case != "alternative":
                for values, prior in zip(traces, seen, strict=True):
                    require(values not in prior, "Indistinguishable controls " + label)
                    prior.add(values)
            evidence.append(dict(obj=obj, version=version, case=case, sha=pin(src),
                                 traces=[pin(str(t)) for t in traces], **result))
    return evidence
