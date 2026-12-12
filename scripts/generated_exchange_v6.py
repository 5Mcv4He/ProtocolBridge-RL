"""Explicit domain/profile export; historical exchanges remain unchanged."""
import argparse,json
from pathlib import Path


def export(plan,episode_or_runs,out):
    profile=json.loads(Path(plan).read_text()).get('schema')
    if profile=='native-history-repair-study-v1':
        from scripts.history_repair_exchange_v1 import export as implementation
    elif profile=='native-engineering-material-study-v4':
        from scripts.material_exchange_v4 import export as implementation
    elif profile=='native-engineering-material-study-v3':
        from scripts.material_exchange_v3 import export as implementation
    elif profile=='native-engineering-material-study-v2':
        from scripts.material_exchange_v2 import export as implementation
    elif profile=='native-engineering-material-study-v1':
        from scripts.material_exchange_v1 import export as implementation
    else:
        from scripts.generated_exchange import export as implementation
    return implementation(plan,episode_or_runs,out)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('plan','episode_or_runs','out'):p.add_argument(name)
    a=p.parse_args();print(json.dumps(export(a.plan,a.episode_or_runs,a.out)))
