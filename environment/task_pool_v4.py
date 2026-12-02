"""Current consumption view: source qualification and later quality reviews differ.

A source-matched historical admission remains evidence, but an independently
confirmed checker defect can suspend new use without editing that evidence.
"""
from pathlib import Path
import argparse,json
from environment.task_pool_v3 import query as qualified_query
from environment.ahb_backend_v1 import sha,read
ROOT=Path(__file__).resolve().parents[1]
REVIEWS=ROOT/'verification_components/quality-reviews-v1.json'


def reviews():
    r=read(REVIEWS)
    if set(r)!={'schema','holds'} or r['schema']!='verification-quality-reviews-v1':raise ValueError('Invalid quality review registry')
    for h in r['holds']:
        if set(h)!={'id','domain','status','source','source_sha256','evidence','evidence_sha256','reason'} or h['status']!='suspended':raise ValueError('Incomplete quality hold')
        if sha(ROOT/h['evidence'])!=h['evidence_sha256']:raise ValueError('Quality review evidence changed')
    return r


def active_holds(domain):
    # A changed source does not erase a hold: explicit new-domain qualification
    # or a separately reviewed registry revision is required for release.
    return [h for h in reviews()['holds'] if h['domain']==domain]


def query(index):
    p=qualified_query(index);ready=[];withheld=[]
    for row in p['tasks']:
        domain=row.get('domain') or {'environment.native_tools.run_register_v1':'apb_register_v1',
            'environment.native_tools.run_package_v2':'router_v6',
            'environment.native_tools.run_composed_v1':'composed_v2'}.get(row['runner'])
        if domain is None:raise ValueError('Unknown historical consumer domain')
        holds=active_holds(domain)
        if holds:withheld.append(dict(row,status='quality_review_suspended',review_ids=[h['id'] for h in holds]))
        else:ready.append(row)
    return dict(schema='qualified-task-pool-v4',source_matched_count=p['count'],count=len(ready),tasks=ready,
        withheld=withheld,quality_reviews_sha256=sha(REVIEWS))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index');a=p.parse_args();print(json.dumps(query(a.index),indent=2))
