"""Paired gate repairs on four sequential devices, scored at the output pins."""
from functools import lru_cache
import os
from random import Random
from typing import NamedTuple

from research.phase_vi.assets import pin, require
from . import whole, pins


class _Rule(NamedTuple):
    rhs: str
    alternative: str
    clause: str


class _Gate(NamedTuple):
    name: str
    fault: str
    first: _Rule
    second: _Rule

    def rule(self, version):
        return (self.first, self.second)[version]


class _Design(NamedTuple):
    body: str
    gates: tuple[_Gate, _Gate]
    # Each burst starts with reset. Commands occupy d[11:8].
    bursts: tuple[tuple[int, ...], ...]


_DESIGNS = {
    "spill": _Design(
        """wire wr = d[8], rd = d[9];
reg full, valid;
reg [6:0] slot, response;
@gates@
always @(posedge clk) begin
 if (rst) begin full <= 0; valid <= 0; slot <= 0; response <= 0; end
 else begin
   valid <= drain;
   if (load != drain) full <= load;
   if (load) slot <= d[6:0];
   if (drain) response <= full ? slot : d[6:0];
 end
end
assign y = {full,valid,full ? slot : 7'b0,response};""",
        (
            _Gate("load", "wr && !rd",
                  _Rule("wr && (!full || rd)", "!(!wr || (full && !rd))",
                        "Assert load for wr when full is clear or rd frees the slot this cycle."),
                  _Rule("wr && !full", "!(full || !wr)",
                        "Assert load for wr only when full was clear before the edge.")),
            _Gate("drain", "rd && !wr",
                  _Rule("rd && full", "!(!rd || !full)",
                        "Assert drain for rd only when full was set before the edge."),
                  _Rule("rd && (full || wr)", "!(!rd || (!full && !wr))",
                        "Assert drain for rd when full is set or a simultaneous wr supplies data.")),
        ),
        # Empty bypass, full replacement, overwrite and underflow.
        ((3, 2, 2), (1, 3, 2), (1, 1, 0, 2, 2)),
    ),
    "fetch": _Design(
        """wire launch = d[8], reply = d[9], flush = d[10];
reg pending;
reg [5:0] tag, completed;
reg [2:0] commits;
@gates@
always @(posedge clk) begin
 if (rst) begin pending <= 0; tag <= 0; completed <= 0; commits <= 0; end
 else begin
   if (retire) begin completed <= tag; commits <= commits + 1; end
   if (issue) begin pending <= 1; tag <= d[5:0]; end
   else if (flush || retire) pending <= 0;
 end
end
assign y = {pending,pending ? tag : 6'b0,completed,commits};""",
        (
            _Gate("issue", "launch && !reply",
                  _Rule("launch && !flush && (!pending || reply)",
                        "!(!launch || flush || (pending && !reply))",
                        "Assert issue for launch unless flush is active or pending lacks a reply."),
                  _Rule("launch && (!pending || flush)", "!(!launch || (pending && !flush))",
                        "Assert issue for launch when pending was clear or flush frees the slot.")),
            _Gate("retire", "reply && !flush",
                  _Rule("pending && reply && !flush", "!(!pending || !reply || flush)",
                        "Assert retire on a reply to a pending request unless flush cancels it."),
                  _Rule("pending && reply", "!(!pending || !reply)",
                        "Assert retire on every reply to a pending request, even during flush.")),
        ),
        # Late reply, turnover, and flush racing with both sides of a transaction.
        ((2, 1, 0, 3, 2), (1, 6, 2), (1, 5, 7, 2), (1, 1, 4, 5, 2)),
    ),
    "credit": _Design(
        """wire offer = d[8], grant = d[9], pause = d[10], urgent = d[11];
reg [2:0] tokens;
wire empty = tokens == 0, full = tokens == 7;
reg [7:0] last;
reg [3:0] misses;
reg blocked;
@gates@
always @(posedge clk) begin
 if (rst) begin tokens <= 0; last <= 0; misses <= 0; blocked <= 0; end
 else begin
   case ({refill,spend})
    2'b01: tokens <= tokens - 1;
    2'b10: tokens <= tokens + 1;
    default: tokens <= tokens;
   endcase
   blocked <= offer && !spend;
   if (spend) last <= d[7:0];
   else if (offer) misses <= misses + 1;
 end
end
assign y = {last,misses,blocked,tokens};""",
        (
            _Gate("spend", "offer && !empty && !urgent",
                  _Rule("offer && !empty && !pause", "!(!offer || empty || pause)",
                        "Assert spend for offer only when both empty and pause are clear."),
                  _Rule("offer && !empty && (!pause || urgent)",
                        "!(!offer || empty || (pause && !urgent))",
                        "Assert spend for offer with empty clear, letting only urgent traffic override pause.")),
            _Gate("refill", "grant && !full && !urgent",
                  _Rule("grant && !full && !pause", "!(!grant || full || pause)",
                        "Assert refill for grant only when both full and pause are clear."),
                  _Rule("grant && !full", "!(!grant || full)",
                        "Assert refill for every grant with full clear, even during pause.")),
        ),
        # Pause on grant, urgent sends, simultaneous return at empty and full.
        ((6, 2, 13, 1, 3, 9), (10, 11, 5, 15), (2,) * 8 + (3, 15) + (1,) * 9),
    ),
    "arbiter": _Design(
        """wire req_a = d[8], req_b = d[9], ready = d[10];
reg last_a, busy;
reg [6:0] served_a, served_b;
@gates@
always @(posedge clk) begin
 if (rst) begin last_a <= 0; busy <= 0; served_a <= 0; served_b <= 0; end
 else begin
   busy <= pick_a || pick_b;
   if (pick_a || pick_b) last_a <= pick_a;
   if (pick_a) served_a <= served_a + 1;
   if (pick_b) served_b <= served_b + 1;
 end
end
assign y = {last_a,busy,served_a,served_b};""",
        (
            _Gate("pick_a", "req_a && ready",
                  _Rule("ready && req_a && (!req_b || !last_a)",
                        "!(!ready || !req_a || (req_b && last_a))",
                        "Assert pick_a for ready and req_a, losing a tie with req_b when last_a is set."),
                  _Rule("ready && req_a && (!req_b || last_a)",
                        "!(!ready || !req_a || (req_b && !last_a))",
                        "Assert pick_a for ready and req_a, winning a tie with req_b only when last_a is set.")),
            _Gate("pick_b", "req_b && ready",
                  _Rule("ready && req_b && (!req_a || last_a)",
                        "!(!ready || !req_b || (req_a && !last_a))",
                        "Assert pick_b for ready and req_b, winning a tie with req_a only when last_a is set."),
                  _Rule("ready && req_b && (!req_a || !last_a)",
                        "!(!ready || !req_b || (req_a && last_a))",
                        "Assert pick_b for ready and req_b, losing a tie with req_a when last_a is set.")),
        ),
        # Sustained contention and backpressure after each possible winner.
        ((7, 7, 7, 7), (5, 3, 0, 7, 6, 3, 7), (6, 7, 5, 7)),
    ),
}


def _source(design, expressions):
    lines = [f"wire {gate.name};\nassign {gate.name} = {rhs};"
             for gate, rhs in zip(design.gates, expressions, strict=True)]
    body = design.body.replace("@gates@", "\n".join(lines))
    return f"{whole.HEADER}\n{body}\nendmodule"


def systems() -> list[dict]:
    rows = []
    for obj, design in _DESIGNS.items():
        for version in (0, 1):
            rules = [gate.rule(version) for gate in design.gates]
            rows.append(dict(obj=obj, version=version,
                             good=_source(design, [rule.rhs for rule in rules]),
                             names=[gate.name for gate in design.gates],
                             errors=[gate.fault for gate in design.gates],
                             clauses=[rule.clause for rule in rules]))
    return rows


# Each reference machine handles whole transactions using pre-edge state.
# None represents absence, so that zero-valued payloads remain observable.
def _spill(version, seq):
    slot = None
    response = 0
    for rst, d in seq:
        valid = False
        if rst:
            slot, response = None, 0
        else:
            write, read, payload = d & 256, d & 512, d & 127
            if read and slot is not None:
                response, valid = slot, True
                slot = payload if write and version == 0 else None
            elif write and slot is None:
                if read and version == 1:
                    response, valid = payload, True
                else:
                    slot = payload
        yield ((slot is not None) << 15) | (valid << 14) | ((slot or 0) << 7) | response


def _fetch(version, seq):
    active = None
    completed = commits = 0
    for rst, d in seq:
        if rst:
            active, completed, commits = None, 0, 0
        else:
            launch, reply, flush = d & 256, d & 512, d & 1024
            was_idle = active is None
            if flush and version == 0:
                active = None
            else:
                if reply and active is not None:
                    completed, active = active, None
                    commits = (commits + 1) % 8
                if flush:
                    active = None
                # Version 1 reserves a new slot before observing normal replies.
                available = active is None if version == 0 else was_idle or flush
                if launch and available:
                    active = d & 63
        yield ((active is not None) << 15) | ((active or 0) << 9) | (completed << 3) | commits


def _credit(version, seq):
    balance = last = misses = 0
    for rst, d in seq:
        blocked = False
        if rst:
            balance = last = misses = 0
        else:
            offer, grant, pause, urgent = d & 256, d & 512, d & 1024, d & 2048
            can_send, can_return = balance > 0, balance < 7
            if pause:
                can_send = can_send and version == 1 and bool(urgent)
                can_return = can_return and version == 1
            if offer:
                if can_send:
                    last = d & 255
                    balance -= 1
                else:
                    blocked = True
                    misses = (misses + 1) % 16
            if grant and can_return:
                balance += 1
        yield (last << 8) | (misses << 4) | (blocked << 3) | balance


def _arbiter(version, seq):
    previous = 2
    served = [0, 0, 0]
    for rst, d in seq:
        winner = 0
        if rst:
            previous = 2
            served = [0, 0, 0]
        elif d & 1024:
            requests = (d >> 8) & 3
            if requests == 3:
                winner = previous if version else 3 - previous
            else:
                winner = requests
            if winner:
                previous = winner
                served[winner] = (served[winner] + 1) % 128
        yield ((previous == 1) << 15) | (bool(winner) << 14) | (served[1] << 7) | served[2]


_MODELS = {"spill": _spill, "fetch": _fetch, "credit": _credit, "arbiter": _arbiter}
_SEEDS = (58117, 90347)


@lru_cache(None)
def _stimulus(obj, seed):
    rng = Random(seed)
    seq = []
    for burst in _DESIGNS[obj].bursts:
        seq.append((1, rng.randrange(65536)))
        seq.extend((0, (cmd << 8) | rng.randrange(256)) for cmd in burst)
    for _ in range(3):
        seq.append((1, rng.randrange(65536)))
        seq.extend((0, rng.randrange(65536)) for _ in range(128))
    return tuple(seq)


@lru_cache(None)
def _truth(obj, version, seed):
    return tuple(_MODELS[obj](version, _stimulus(obj, seed)))


def _trace(obj, src, seed):
    # A replay with a different or missing simulator must execute afresh.
    return _measure(obj, src, seed, os.environ.get("IV"), pins.simulate)


@lru_cache(128)
def _measure(obj, src, seed, _prefix, simulate):
    seq = _stimulus(obj, seed)
    try:
        return tuple(simulate(whole.ports.strip_comments(src), seq)[0])
    except ValueError as exc:
        if not str(exc).startswith(("Trusted core failed to compile:", "Incomplete or unknown measurement")):
            raise
        # pins.simulate has one failure path for X/Z and failed execution.
        # Require a working toolchain before classifying an unmeasurable candidate.
        design = _DESIGNS[obj]
        reference = _source(design, [gate.first.rhs for gate in design.gates])
        values, _ = simulate(reference, seq)
        require(tuple(values) == _truth(obj, 0, seed), "Simulator failed known-good replay")
        return None


def check(obj: str, version: int, src: str) -> dict:
    require(obj in _DESIGNS and version in (0, 1), "Unknown handoff task")
    if not whole.permitted(src):
        return dict(category="invalid", errors=None)
    errors = []
    for seed in _SEEDS:
        values = _trace(obj, src, seed)
        if values is None:
            return dict(category="compile", errors=None)
        pairs = zip(values, _truth(obj, version, seed), strict=True)
        errors.append(sum(a != b for a, b in pairs))
    return dict(category="mismatch" if any(errors) else "pass", errors=errors)


def controls() -> list[dict]:
    """Check all nine gate combinations plus a structurally different positive."""
    results = []
    for row in systems():
        obj, version = row["obj"], row["version"]
        design = _DESIGNS[obj]
        choices = {
            "good": [g.rule(version).rhs for g in design.gates],
            "fault": row["errors"],
            "other": [g.rule(1 - version).rhs for g in design.gates],
        }
        cases = {f"{a}_{b}": (choices[a][0], choices[b][1]) for a in choices for b in choices}
        cases["alternative"] = [g.rule(version).alternative for g in design.gates]
        seen = [set(), set()]
        for case, expressions in cases.items():
            src = _source(design, expressions)
            result = check(obj, version, src)
            expected = case in ("good_good", "alternative")
            label = f"{obj}/{version}/{case}"
            require(result["category"] == ("pass" if expected else "mismatch")
                    and all(bool(n) != expected for n in result["errors"]), "Weak control " + label)
            traces = [_trace(obj, src, k) for k in _SEEDS]
            if case != "alternative":
                for values, prior in zip(traces, seen, strict=True):
                    require(values not in prior, "Indistinguishable controls " + label)
                    prior.add(values)
            results.append(dict(obj=obj, version=version, case=case, sha=pin(src),
                                traces=[pin(str(t)) for t in traces], **result))
    return results
