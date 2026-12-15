"""Cost and delivery views for the second calibration. No held-out verdict features."""
import argparse
import json
from collections import defaultdict, Counter
from pathlib import Path

from research.rollout_round2 import BASE, ROOT, read, records, require, sha, summarize, write_table


def compare(trials, costs):
    """Report production totals, not pooled difficulty estimates."""
    groups = defaultdict(list)
    for trial in trials:
        block = trial['block']
        label = block[0] if block[0] in 'SPRT' else block
        groups[label + (':' + trial['arm'] if trial['arm'] else '')].append(trial)
    rows = []
    for key, items in groups.items():
        episodes = [costs['episodes'][r['trial']] for r in items]
        stats = summarize(items)
        eda = Counter()
        for e in episodes:
            for phase in ('solve_and_terminal', 'heldout'):
                eda.update(e[phase])
        row = dict(group=key, **stats,
                   first_pass=sum(x['first_test']=='PASS' for x in items),
                   tests=sum(x['tests'] for x in items),
                   rejected=sum(x['rejected'] for x in items),
                   replies=sum(e['replies'] for e in episodes),
                   model_step_s=round(sum(e['model_step_s'] for e in episodes),3))
        for field in costs['eda']:
            row[field] = round(eda[field],4) if field in eda else None
        rows.append(row)
    return rows


def materials(trials):
    grouped = defaultdict(list)
    for t in trials:
        if t['task'] != t['base']:
            grouped[t['task']].append(t)
    for task, group in grouped.items():
        folder = Path('tasks') / task
        meta = read(folder/'task.json')
        initial = sha(folder/'workspace'/meta['deliverable'])
        require(meta['task_id']==task and meta['initial_sha256']==initial and
                all(x['initial']==initial and x['base']==meta['base_task_id'] for x in group),
                'Material binding mismatch')
        yield dict(task=task, base=meta['base_task_id'], condition=meta['condition'],
                   origin=meta['origin'], witness=meta['witness'], initial=initial,
                   meta=str(folder/'task.json'), qualification=meta['base_qualification_sha256'],
                   trials='|'.join(r['trial'] for r in group), **summarize(group))


def derive(out):
    totals = read(out/'totals.json')
    trials = list(records(totals['waves']))
    require(summarize(trials)==totals['reviewed'], 'Window counts mismatch')
    costs = read(out/'costs.json')
    groups = compare(trials,costs)
    require(sum(x['tokens'] for x in groups)==costs['totals']['tokens'], 'Cost mismatch')
    starts = list(materials(trials))
    write_table(out/'distribution.csv',groups)
    write_table(out/'materials.csv',starts)

    # Links to confirmed mechanism reviews, not an inference from a binary reward alone.
    review = read(ROOT/'mechanisms.json')
    require({t['trial'] for t in trials if t['review_fix']}==set(review['resolved']),
            'Missing engineering review')
    require({t['trial'] for t in trials if t['reward']==0}==set(review['unresolved']),
            'Missing failure review')
    m = read(BASE/'results/map.json')
    first = m['reviewed']
    past = read(BASE/'results/behavior.json')
    fixes = read(BASE/'results/review.json')['reviewed_failure_to_success']
    now = totals['reviewed']
    inv = read(ROOT/totals['waves'][-1]/'inventory.json')
    good = {t['submitted_sha256'] for t in past if t['reward']==1}
    good.update(t['final'] for t in trials if t['reward']==1)
    combined = dict(actual=m['actual']+len(trials), audited=len(past)+now['audited'],
                    tokens=m['tokens_including_research_only']+now['tokens'],
                    trusted=first['trustworthy']+now['trusted'], one=first['ones']+now['one'],
                    zero=first['zeros']+now['zero'], distinct_successes=len(good),
                    null=m['actual']-first['trustworthy']+now['null'],
                    no_submit=first['no_submission']+now['no_submit'],
                    reviewed_repairs=len(fixes)+len(review['resolved']),
                    public_pass_to_fail=first['uses']['public_pass_to_fail']+now['regression'],
                    matched_public_repairs=sum(x['public_recheck'] for x in fixes.values())+
                        sum(t['delivered_pass'] and t['review_fix'] for t in trials),
                    strict_repairs=sum(t['verified_repair_chain'] for t in trials)+
                        sum(x['public_recheck'] and k!='census-b1-03' for k,x in fixes.items()))
    require(combined['one']+combined['zero']==combined['trusted'] and
            combined['trusted']+combined['null']==combined['actual'], 'Unaccounted outcomes')
    result = dict(scope='Production counts. Mixed tasks and conditions. No pooled difficulty estimate.',
                  project_records=inv['records'],project_audited=inv['available_tool_trajectories'],
                  two_calibrations=combined,
                  round2_materials=dict(views=len(starts),base_and_start=len({(t['base'],t['initial']) for t in starts}),
                                        distinct_files=len({t['initial'] for t in starts})),
                  round2_by_category=dict(Counter(t['category'] for t in trials)),
                  round2_first_edit_submitted_pass=sum(t['first_edit_delivered'] and t['reward']==1 for t in trials))
    (out/'cumulative.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results',type=Path)
    print(derive(parser.parse_args().results))
