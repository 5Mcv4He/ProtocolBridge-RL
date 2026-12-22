"""Read the frozen five-start comparison and score new interactions under the same revision."""
from argparse import ArgumentParser
import json
from pathlib import Path

from research.phase_iv6.coverage import digest,require,read,freeze
from . import benchmark,continuity,revision,suite,withdrawal

INDEX = '95a42b17b933a7106e29381576a4528dff7292667eb1c529e25f5aa96502b2cc'
CHECKS = '707c6df8725f2e7686858e76ba259b44ae6fb5c1154718751cee6e61f1903e0b'


def interact(item,out,send,prefix=None,*,boundaries=False,channels=False):
    # Preserve the original session including the grade emitted by the frozen driver.
    verdict = suite.interact(item,out,send,prefix)
    if verdict['submitted']:
        src = out/'session/submission'/item['file']
        verdict.update(source=digest(src))
        verdict = revision.apply(item['slot'],src,verdict,prefix)
    if boundaries or channels:
        from . import boundary_release
        if verdict['submitted']:
            verdict = boundary_release.additional(item['slot']['task'],src,verdict,prefix)
        verdict['assessment'] = boundary_release.gate.VERSION
    if channels:
        from . import channel_release
        if verdict['submitted']:
            verdict = channel_release.additional(item['slot']['task'],src,verdict,prefix)
        verdict['assessment'] = channel_release.gate.VERSION
    freeze(out/'current.jsonl',[verdict])
    return verdict


def paired(rows,checks,targets=revision.OBJECTS):
    index = {r['trial']:r for r in checks}
    require(len(index)==len(checks) and set(index)=={r['trial'] for r in rows if revision.expected(r,targets)},
            'Incomplete or repeated review')
    for r in rows:
        if r['trial'] in index:
            yield revision.rerate(r,index[r['trial']])
        else:
            yield r


def load(prefix=None,*,channels=False):
    revision.gate()
    folder = suite.ROOT/'formal'
    raw,costs = benchmark.collect(folder,folder/'formal.jsonl',INDEX,set(),{})
    continuity.enroll(raw)
    panel = suite.ROOT/'formal-priority.jsonl'
    require(digest(panel)==CHECKS,'Different priority review')
    checks = list(read(panel))
    if prefix is not None:
        require(list(revision.raster.audit(raw,suite.ROOT,prefix))==checks,'Independent review drift')
    withdrawal.gate()
    panel = folder.parent/'formal-withdraw.jsonl'
    require(digest(panel)==withdrawal.FORMAL,'Different frame review')
    frames = list(read(panel))
    if prefix is not None:
        require(list(withdrawal.audit(raw,suite.ROOT,prefix))==frames,'Frame review drift')
    current = list(paired(raw,checks+frames,revision.OBJECTS | withdrawal.OBJECTS.keys()))
    if channels:
        from . import channel_release
        current = channel_release.standard(current)
    return raw,current,costs


def summarize(raw,current,costs):
    require([r['trial'] for r in current]==[r['trial'] for r in raw],'Unmatched cohorts')
    changes = [b['trial'] for a,b in zip(raw,current) if a['reward']!=b['reward']]
    totals = {k:sum(b[k] for b in costs.values()) for k in
              ('requests','tokens','cache','output','request_s','grade_s','peak_estimate_micro_cny')}
    return dict(index=INDEX,review=CHECKS,frame_review=withdrawal.FORMAL,method=withdrawal.VERSION,changed=changes,
                resources=totals,original=benchmark.report(raw),current=benchmark.report(current))


def headline(summary):
    result = {}
    for name,row in summary['current'].items():
        stats = row['totals']
        counts = {k:stats[k] for k in ('records','reviewed','submitted','success','failed','null',
                  'repair','untested','unsubmitted','submitted_null','raw_rate','binary_rate','tokens')}
        result[name] = dict(counts,repeat=row['repetitions'],group=row['uncertainty']['group'])
    return result


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,help='Re-execute priority checks with Icarus')
    cli.add_argument('--out',type=Path,help='Write a report and aligned per-launch scores')
    cli.add_argument('--channels',action='store_true',help='Apply the partial-byte review')
    args = cli.parse_args()
    original,now,batches = load(args.prefix,channels=args.channels)
    summary = summarize(original,now,batches)
    if args.channels:
        from research.phase_v import channel_release
        summary.update(method=channel_release.gate.VERSION,channels=channel_release.PINS)
    if args.out:
        args.out.mkdir(parents=True)
        freeze(args.out/'scores.jsonl',[summary])
        freeze(args.out/'trials.jsonl',[dict(b,original_reward=a['reward']) for a,b in zip(original,now)])
    print(json.dumps(headline(summary),ensure_ascii=False,indent=2))
