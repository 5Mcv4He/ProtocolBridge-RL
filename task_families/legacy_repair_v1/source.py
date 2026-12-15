"""Two restricted repair sites in the original single-outstanding bridge."""
import re

from scripts.legacy_score_v1 import FREEZE, ROOT, TASK, read, require, sha

SITES = {
    'bad_strobe': ("pstrb<=4'hf;", r"pstrb\s*<=\s*(?:strb_buf|s_wstrb|pstrb|4'h[0-9a-fA-F]|4'b[01]{4}|[0-9])\s*;",
                   "the PSTRB assignment in the buffered write path",
                   "strb_buf, s_wstrb, pstrb, a four-bit binary or hex literal, or a single decimal digit"),
    'bad_reset_response': ('if(s_bvalid) s_bvalid<=1; else s_bvalid<=0;',
                           r"s_bvalid\s*<=\s*(?:s_bvalid|1'b[01]|[01])\s*;",
                           "the conditional updating s_bvalid in the reset branch",
                           "s_bvalid, 0, 1 or their one-bit binary literals"),
}


def fixture(key):
    name = 'fixtures/'+key+'.sv'
    require(sha(ROOT/name) == read(FREEZE)['files'][name], 'Fixture no longer matches historical freeze')
    return (ROOT/name).read_text()


def allowed(key, raw):
    if len(raw) > 8192 or not raw.isascii():
        return False
    code = raw.decode('ascii')
    initial = fixture(key)
    if code == initial:
        return True
    marker, expression, _, _ = SITES[key]
    before, after = initial.split(marker)
    return re.fullmatch(re.escape(before)+expression+re.escape(after), code, re.ASCII) is not None


def description(key):
    name = 'tasks/'+TASK+'/spec.md'
    require(sha(ROOT/name) == read(FREEZE)['files'][name], 'Changed original contract')
    _, _, site, values = SITES[key]
    return f"""# Repair one assignment in the supplied bridge

The starter has one injected defect. Replace only {site} with one
nonblocking assignment to the same output. Allowed right-hand sides are
{values}. Keep every other byte, including whitespace and final newline,
unchanged. Return the complete bridge.sv. The original input is also
accepted for diagnosis. Use test for public cases and submit for the
independent full functional suite. Additional evaluation is separate.

The complete original requirements follow.

"""+(ROOT/name).read_text()
