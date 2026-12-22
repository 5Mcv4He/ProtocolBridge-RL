"""Carry the 91 original scopes alongside a separate requirement-to-evidence view."""

from research.phase_iv6.matrix import ALIASES
from research.phase_iv6.coverage import require
from . import consume, sample_entry

ORIGINAL = 'ed42f80ed43f3d62ef1eb996216789df2d414cdcd830b7f463533564e0d49c31'
PRIOR = 'b1627e23669b95513bf41aa979fe957a3be0fef68fcf902380b07d23c663160b'
# A related contract can support an obligation without being a new run on the frozen family.
RELATED = {
    'needs-16-implementation': ('checkpoint_island','immediate_clamp_two_cycle_recovery'),
    'needs-17-implementation': ('epoch_reconstruction','wrap_and_discontinuity'),
    'needs-17-scoreboard': ('epoch_reconstruction','predict_wrap_before_observing'),
    'needs-19-implementation': ('paired_decimator','signed_half_tie_and_saturation'),
}


def stats(records):
    return dict(rows=len(records),correct=sum(r['current_reward']==1 for r in records),
                binary=sum(r['current_reward'] is not None for r in records),
                families=sorted({r['family'] for r in records}),
                sources=sorted({r['joint'] for r in records}),
                configurations=sorted({r['config'] for r in records}),
                trials=[r['trial'] for r in records])


def bridge(root,prior,added):
    start = consume.authenticated(sample_entry.DATA.parent/'original.jsonl',ORIGINAL)
    current = consume.authenticated(root/'requirements.jsonl',PRIOR)
    seen = set()
    for a,b in zip(start,current,strict=True):
        key = a['id']
        require(key not in seen and all(a[k]==b[k] for k in
                ('id','obligation','activity','families')), 'Changed denominator')
        seen.add(key)
        def same_role(r):
            return ALIASES.get(r['activity'],r['activity'])==ALIASES.get(a['activity'],a['activity'])
        family,mechanism = RELATED.get(key,(None,None))
        research = [r for r in prior+added if r['family'] in a['families'] and same_role(r)]
        related = [r for r in added if r['family']==family and same_role(r)]
        require(bool(related)==bool(family),'Missing related engineering result')
        yield dict(id=key,obligation=a['obligation'],families=a['families'],activity=a['activity'],
                   original=a['gaps'],remaining=b['gaps'],prior_active=b['current_entry_evidence'],
                   subsequent_research=stats(research),related_design=stats(related),
                   related_mechanism=mechanism,formal_additions=0)
    require(len(seen)==91 and set(RELATED)<=seen,'Missing obligations')
