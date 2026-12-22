"""Descriptive paired outcomes. Missing deliveries never count as correct."""
from collections import Counter, defaultdict
from math import comb
from statistics import mean

from research.phase_iv6.coverage import require


def grouped(rows, key):
    result = defaultdict(list)
    for r in rows:
        result[r[key]].append(r)
    return dict(sorted(result.items()))


def success(stage, rule='assigned'):
    return stage is not None and stage[rule]['reward']==1


def links(rows):
    """One row per simultaneous contrast, not per combination of the three draws."""
    for group, group_rows in grouped(rows, 'group').items():
        for wave, pair in grouped(group_rows, 'wave').items():
            a, b = sorted(pair, key=lambda r:r['cross']['side'])
            require(a['spec']!=b['spec'] and a['initial']==b['initial']
                    and a['activity']==b['activity'] and a['family']==b['family']
                    and a['cross']['other']==b['problem'] and b['cross']['other']==a['problem']
                    and a['cross']['side']==0 and b['cross']['side']==1,
                    'Incompatible pair')
            row = dict(group=group, wave=wave, family=a['family'], activity=a['activity'],
                       trials=[a['trial'], b['trial']], clean=all(r['cross']['first'] is not None
                       and not r['cross']['tested_before'] for r in pair))
            for stage in ('first','final'):
                x, y = a['cross'][stage], b['cross'][stage]
                complete = x is not None and y is not None
                hits = int(success(x))+int(success(y))
                same = complete and x['source']==y['source']
                require(not same or hits<2, 'Identical file passed opposed contracts')
                row[stage] = dict(complete=complete, hits=hits, identical=same,
                                  both_respond=complete and x['response']==y['response']=='own')
            yield row


def stability(rows):
    counts = Counter()
    artifacts = Counter()
    for block in grouped(rows, 'problem').values():
        require(len(block)==3 and {r['wave'] for r in block}=={1,2,3}
                and len({r['config'] for r in block})==1, 'Unmatched repeats')
        successes = [r for r in block if r['reward']==1]
        counts[len(successes)] += 1
        artifacts[len({r['source'] for r in successes})] += 1
    n = sum(counts.values())
    return dict(problems=n, successes=counts, distinct_solutions=artifacts,
                pass_at={k:sum(v*(1-comb(3-c,k)/comb(3,k)) for c,v in counts.items())/n
                         for k in (1,2,3)})


def paired(pairs):
    groups = grouped(pairs,'group')
    clean = [p for p in pairs if p['clean']]
    def stats(rows, key):
        return dict(n=len(rows), complete=sum(p[key]['complete'] for p in rows),
                    same=sum(p[key]['identical'] for p in rows),
                    hits=Counter(p[key]['hits'] for p in rows),
                    both_contrast=sum(p[key]['both_respond'] for p in rows))
    return dict(first=stats(pairs,'first'), before_feedback=stats(clean,'first'),
                final=stats(pairs,'final'), groups=len(groups),
                joint_change=Counter(('both' if p['first']['hits']==2 else 'other')+
                    '_to_'+('both' if p['final']['hits']==2 else 'other') for p in pairs),
                waves_both=Counter(sum(p['final']['hits']==2 for p in block)
                                   for block in groups.values()))


def summarize(rows):
    pairs = list(links(rows))
    n = len(rows)
    good = [r for r in rows if r['reward']==1]
    counts = Counter(str(r['reward']) for r in rows)
    binary = counts['1']+counts['0']
    submitted = sum(r['submitted'] for r in rows)
    require(n==2*len(pairs) and binary<=submitted and counts['None']==n-binary,
            'Denominator mismatch')
    result = dict(starts=n, submitted=submitted, binary=binary, success=len(good),
                  failures=counts['0'], null=n-binary, unsubmitted=n-submitted,
                  files=len({r['source'] for r in good}), repairs=sum(r['repair'] for r in rows),
                  untested=sum(r['untested'] for r in rows), gaps=sum(r['public_gap'] for r in rows),
                  stop=Counter(r['stop'] for r in rows), category=Counter(r['category'] for r in rows),
                  first_test=Counter(r['first'] for r in rows), paired=paired(pairs),
                  all_rate=len(good)/n, binary_rate=len(good)/binary if binary else None,
                  submission_rate=submitted/n, binary_coverage=binary/n)
    for k in ('requests','tokens','output','cache','tests','edits','denied','restorations',
              'identical_edits','repeated_checks','pass_then_fail'):
        result[k] = sum(r[k] for r in rows)
    for stage in ('first','final'):
        samples = [r['cross'][stage] for r in rows if r['cross'][stage] is not None]
        result[stage] = dict(count=len(samples), assigned=sum(map(success,samples)),
                             alternate=sum(success(x,'alternate') for x in samples),
                             contrast=Counter(x['response'] for x in samples))
    result['first_to_final'] = Counter(('pass' if success(r['cross']['first']) else 'other')+
        '_to_'+('pass' if r['reward']==1 else 'fail' if r['reward']==0 else 'null')
        for r in rows if r['cross']['first'] is not None)
    require(result['final']['assigned']==len(good) and result['final']['count']==submitted,
            'Score drift')
    return result


def aggregate(rows):
    require(len({r['trial'] for r in rows})==len(rows), 'Repeated launch')
    result = summarize(rows)
    result['stability'] = stability(rows)
    for k in ('family','activity','wave'):
        result[k] = {name:summarize(subset) for name, subset in grouped(rows,k).items()}
    result['family_equal'] = mean(r['all_rate'] for r in result['family'].values())
    rates = [(len([r for r in rows if r['family']!=f and r['reward']==1]) /
              sum(r['family']!=f for r in rows)) for f in result['family'] if len(result['family'])>1]
    result['drop_one_family'] = [min(rates),max(rates)] if rates else None
    return result
