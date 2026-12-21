"""Attribute historical group merges. Reduced graphs are diagnostics, never split keys."""
from collections import Counter,defaultdict
from research.phase_iv6.coverage import require
from . import links


def view(old,added,versions,include):
    # Always preserve all historical clusters, parent identity, exact material and edits.
    # Replacing a label with a unique value suppresses only its incremental V links.
    rows = [dict(r) for r in old]
    for r in added:
        labels = {k:('diagnostic-only',r['trial']) for k in ('component','family') if k not in include}
        rows.append(dict(r,joint=None,**labels))
    result = links.connect(rows,versions)
    history = defaultdict(Counter)
    for r,t in zip(old,rows[:len(old)],strict=True):
        if r.get('joint'):
            history[t['joint']][r['joint']] += 1
    largest = max(result['combined'],key=result['combined'].get)
    return dict(groups=len(result['combined']),largest=result['combined'][largest],
                prior_groups_in_largest=history[largest],unlinked=result['unlinked'])


def audit(old,added,versions,full):
    views = {k:view(old,added,versions,flags) for k,flags in
             [('bytes_and_parents',()),('plus_family',('family',)),('plus_component',('component',)),
              ('all',('family','component'))]}
    g = views['all']
    require(g['groups']==len(full['combined']) and g['largest']==max(full['combined'].values()),
            'Control graph mismatch')
    for r in views.values():
        require(g['groups']<=r['groups'] and g['largest']>=r['largest'] and
                g['unlinked']==r['unlinked'],'Non-monotone graph')
    return views
