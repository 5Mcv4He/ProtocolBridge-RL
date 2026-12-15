"""Answer multiple planning questions in one qualified enumeration, never cache a score."""
import argparse
import json

from scripts.activity_pool_v5 import catalog, require


def query(rows, *, domain=None, base=None, goal=None, fault=None, verification=None, start=None, compact=False):
    require(type(compact) is bool, 'Expected Boolean compact')
    for row in rows:
        if compact and row['objective_group']=='detect_or_isolate' and row['goal']=='isolate':
            continue
        if all(value is None or row[key]==value for key,value in
               zip(('domain','base','goal','verification','start'), (domain,base,goal,verification,start))) and (
               fault is None or fault in row['required_faults']):
            yield row


def select(requests):
    require(isinstance(requests,list) and 1<=len(requests)<=100, 'Expect one to 100 planning requests')
    rows = list(catalog())
    return [list(query(rows,**item)) for item in requests]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('queries',type=json.loads,help='Array of filters. Result is for planning only.')
    print(json.dumps(select(parser.parse_args().queries),indent=2))
