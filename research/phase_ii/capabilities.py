"""Map frozen conditions to engineering obligations. Sample from prior rounds only."""
import argparse
from collections import Counter
import json

from .screen import paused
from .report import buckets, load, require, REGISTRY, ck

# Expert reading of the finite contracts. A label describes a required skill,
# not evidence that the model reached or mastered that step.
AREAS = {
    'APB4': ('register_state byte_select handshake', 'apb apb_register_v3'),
    'AHB-Lite/APB4': ('phase_identity local_address handshake error_response',
                       'ahb ahb_to_apb_v1 ahb_router_v1 ahb_to_apb_banked_v1'),
    'AXI4-Lite/APB4': ('request_response backpressure handshake',
                        'x2p routed_retirement_windows_v2 x2p_three_target_router_v5 structured-stimulus-task-v1'),
    'UART': ('serialization frame_timing', 'uart uart-active-v1 finite-uart-task-v1'),
    'I2C': ('byte_assembly', 'i2c-completion-v1 i2c-sink-v1'),
    'RFFE': ('serial_timing register_state', 'rffe-register-v1'),
    'SPMI': ('serial_observation', 'spmi'),
    'SWD': ('turnaround', 'swd swd-read-slice-v1'),
    'queue events': ('capacity identity ordering concurrent_events', 'fifo fifo-checker-v1'),
    'register events': ('state_prediction address_identity', 'register-checker-v1'),
    'clock and ports': ('timing_constraints', 'timing'),
    'bit count': ('synthesis_structure', 'bitfold-synth-v1 bitfold-structure-v1'),
    'accumulator': ('width_conversion sequential_logic', 'bounded-independent-reference-task-v1'),
    'status register': ('update_priority sequential_logic', 'status-register-v1'),
}
ACTIVITY = {'detect':'fault_detection','isolate':'fault_isolation','shortest_exchange':'minimization',
            'rtl_repair':'debug','rtl_implementation':'implementation','checker':'checker_design',
            'rx_transition_coverage':'coverage','stimulus_generation':'stimulus_design',
            'scaffold_completion':'completion','io_delay_contract':'timing_constraints',
            'repair_io_deltas':'constraint_debug','synthesis_repair':'synthesis_debug',
            'structure_optimization':'structure_optimization'}


def profile(row):
    goal = row['goal']
    activity = ACTIVITY.get(goal)
    if goal.startswith('bad_'):
        activity = 'debug'
    if row['file'] in ('scoreboard.sv','property.sv'):
        activity = 'scoreboard' if row['file']=='scoreboard.sv' else 'assertion'
    require(activity, 'Unmapped delivery '+goal)
    (interface, terms), = [(k,skills) for k,(skills,domains) in AREAS.items()
                           if row['domain'] in domains.split()]
    obligations = set(terms.split()) | set(row['capabilities'] or ())
    if goal=='bad_early_credit' or row['domain']=='routed_retirement_windows_v2':
        obligations.update(['capacity','response_retirement'])
    if row['domain'] in ('ahb_router_v1','ahb_to_apb_banked_v1','routed_retirement_windows_v2',
                          'x2p_three_target_router_v5') or goal=='bad_wrong_read_mux':
        obligations.add('target_identity')
    if row['domain']=='i2c-sink-v1':
        obligations.add('ack_timing')
    if row['start'].startswith('repair'):
        obligations.add('debug')
    if goal in ('odd','even'):
        obligations.add('parity')
    if goal=='pulse':
        obligations.add('single_cycle_valid')
    if goal=='extended_readback':
        obligations.add('state_prediction')
    if row['domain']=='timing':
        obligations.add('setup_hold')
    return dict(interface=interface,activity=activity,primary=activity if activity!='implementation'
                else terms.split()[0], requirements=sorted(obligations))


def outcomes(rows):
    first = [r for r in rows if r['first']=='FAIL']
    successes = sum(r['reward']==1 for r in rows)
    binary = sum(r['reward'] is not None for r in rows)
    times = [r['seconds'] for r in rows if r['seconds'] is not None]
    state = ('limited' if binary<2 else 'mixed' if 0<successes<binary else
             'all_binary_pass' if successes else 'all_binary_fail')
    return dict(n=len(rows), binary=binary, successes=successes, null=len(rows)-binary,
                pattern=state, first_pass=sum(r['first']=='PASS' for r in rows),
                first_fail=len(first), recovered=sum(r['reward']==1 for r in first),
                repairs=sum(r['repair_opportunity_chain'] for r in rows),
                untested=sum(r['submitted_untested'] for r in rows),
                submitted=sum(r['submitted'] for r in rows),
                timed=len(times),seconds=sum(times), tokens=sum(r['tokens'] for r in rows),
                categories=dict(Counter(r['category'] for r in rows)))


def catalogue(rows):
    for condition, group in sorted(buckets(rows,'condition').items()):
        r = group[0]
        item = {k:r[k] for k in ('task','condition','family','base','domain','goal','start','file',
                                 'initial','spec','faults','complexity','limits','gate','verifier',
                                 'runtime','public_protocol','keep_together','review_condition')}
        item.update(profile(r))
        item['observed_feedback'] = sorted({z['feedback'] for z in group if z['feedback']})
        item['models'] = {k:outcomes(g) for k,g in buckets(group,'provider').items()}
        item['research_uses'] = ['provenance_review'] if r['review_condition'] else uses(group)
        if paused(r):
            item['research_uses'] = ['verifier_review']
        yield item


def uses(rows):
    tags = ['research']
    if all(r['reward']==1 and r['first']=='PASS' for r in rows):
        tags.append('regression_control')
    if any(r['repair_opportunity_chain'] for r in rows):
        tags.append('debug_study')
    if any(r['reward']==0 for r in rows):
        tags.append('failure_analysis')
    if any(r['reward']==1 and r['reviewed'] for r in rows):
        tags.append('delivery_review')
    if all(r['reviewed'] and r['reward'] is not None for r in rows):
        tags.append('evaluation_review')
    return tags


def select(rows, policy, count, *, archived=False):
    """One condition per base. No reserved outcomes or cross-model future results."""
    require(len({r['provider'] for r in rows})==1, 'Use one provider')
    candidates = [t for t in catalogue(rows) if not t['review_condition'] and (archived or not paused(t))]
    require(0<count<=len({t['base'] for t in candidates}),'Not enough independent bases')
    chosen, bases, features = [], set(), set()
    def tags(t):
        return {('interface',t['interface']),('activity',t['activity']),('family',t['family'])}
    def order(t):
        a, = t['models'].values()
        new = len(tags(t)-features)
        # Measured wall time is missing for some stopped trials.
        complete = a['timed']==a['n']
        cost = (not complete, a['tokens']/a['n'], a['seconds']/a['n'])
        failure = (a['binary']-a['successes'])/a['n']
        return {'coverage':(-new,), 'cost':cost, 'failure':(-failure,),
                'hybrid':(-new, -int(a['first_fail']>0 and a['successes']>0), -failure,*cost)
               }[policy] + (t['condition'],)
    while len(chosen)<count:
        t = min((t for t in candidates if t['base'] not in bases),key=order)
        bases.add(t['base'])
        features.update(tags(t))
        chosen.append(t)
    return chosen


def retrospective(rows, count):
    results = {}
    for provider, group in buckets(rows,'provider').items():
        earlier = [z for z in group if z['repeat']<3]
        later = {z['condition']:z for z in group if z['repeat']==3}
        for policy in ('coverage','cost','failure','hybrid'):
            chosen = select(earlier,policy,count,archived=True)
            trials = [later[t['condition']] for t in chosen]
            results.setdefault(provider,{})[policy] = dict(
                interfaces=len({t['interface'] for t in chosen}),
                activities=len({t['activity'] for t in chosen}),
                groups=len({t['keep_together'] for t in chosen}),
                trials=[r['trial'] for r in trials], **outcomes(trials))
    return results


def diversity(rows):
    entries = ck.campaign.lines(REGISTRY/'entries.jsonl')
    items = list(catalogue(rows))
    return dict(conditions=len(items), base_objects=len({t['base'] for t in items}),
                distinct_specs=len({t['spec'] for t in items}),
                distinct_starts=len({t['initial'] for t in items}),
                distinct_pairs=len({(t['spec'],t['initial']) for t in items}),
                distinct_requirements=len({(t['interface'],t['activity'],tuple(t['requirements']),
                                            tuple(sorted(t['faults'] or ()))) for t in items}),
                aliases={t['task_id']:next(q['task_id'] for q in entries
                         if not q.get('alias') and q['base']==t['base'] and q.get('objective_group')==t['objective_group'])
                         for t in entries if t.get('alias')},
                activities=Counter(t['activity'] for t in items),
                uses=Counter(k for t in items for k in t['research_uses']),
                patterns={p:Counter(t['models'][p]['pattern'] for t in items if not t['review_condition'])
                          for p in ('deepseek','qwen')})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('view',choices=['map','distribution','compare','choose'])
    p.add_argument('--policy',choices=['coverage','cost','failure','hybrid'],default='hybrid')
    p.add_argument('--model',choices=['deepseek','qwen'],default='deepseek')
    p.add_argument('--count',type=int,default=24)
    args=p.parse_args()
    rows,_=load()
    if args.view=='map':
        data=list(catalogue(rows))
    elif args.view=='distribution':
        data=diversity(rows)
    elif args.view=='compare':
        data=retrospective(rows,args.count)
    else:
        data=select([r for r in rows if r['provider']==args.model],args.policy,args.count)
    print(json.dumps(data,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
