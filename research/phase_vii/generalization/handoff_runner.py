"""Export questions or score ordered answers from a trusted offline evaluation."""
import argparse
import json
from pathlib import Path

from research.phase_vi.assets import require
from research.phase_vi.pipeline import read
from . import handoff as h, handoff_grade as g
from .handoff_plan import STUDIES


def evaluate(panel, mode, rows):
    expected = [t['id'] for t in h.tasks(panel)]
    require([r['id'] for r in rows] == expected and all(isinstance(r['text'], str) for r in rows),
            'One ordered text per prompt required')
    evidence = g.grade(panel, rows, mode)['rows']
    return dict(panel=panel, mode=mode, metrics=g.metrics(evidence), rows=evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', choices=STUDIES)
    parser.add_argument('--answers', type=Path, help='JSON array of {id,text} in question order')
    args = parser.parse_args()
    panel, mode, _ = STUDIES[args.study]
    data = evaluate(panel, mode, read(args.answers)) if args.answers else h.inputs(panel, mode)
    print(json.dumps(data, ensure_ascii=False))


if __name__ == '__main__':
    main()
