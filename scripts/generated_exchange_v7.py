"""Route the multi-target AHB profile, preserving prior export behavior."""
import argparse
import json
from pathlib import Path

from scripts.generated_exchange_v6 import export as historical


def export(plan, episode_or_runs, out):
    if json.loads(Path(plan).read_text()).get('schema') in ('native-engineering-material-study-v5','native-engineering-material-study-v6'):
        from scripts.material_exchange_v6 import export as routed
        return routed(plan, episode_or_runs, out)
    return historical(plan, episode_or_runs, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('plan','episode_or_runs','out'):
        parser.add_argument(name)
    print(json.dumps(export(**vars(parser.parse_args()))))
