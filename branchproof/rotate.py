"""Follow-up on 32 fresh tables. Rotate tests, keeping row order and labels fixed."""
import argparse
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from .core import ceiling_after, oracle
from .engine import Node
from .generate import suite
from .model import Journal

FOLLOWUP_SEED = 81173


def rotations():
    for t in list(suite(FOLLOWUP_SEED, 8))[::2]:
        block = []
        for k in range(6):
            order = t.probes[k:] + t.probes[:k]
            block.append(replace(t, uid=f'{t.uid}-r{k}', probes=order,
                                 costs=tuple(t.costs[j] for j in order),
                                 rows=tuple(row[k:] + row[:k] for row in t.rows)))
        yield block


def measure(log):
    position, groups = Counter(), []
    for block in rotations():
        t = block[0]
        solve = oracle(t)
        limit = solve(t.root, t.budget)[0]
        ceilings = [ceiling_after(t, solve, t.root, t.budget, j) for j in range(6)]
        displayed, underlying = [], []
        for view in block:
            a = log.policy('history')(Node(view, view.root, view.budget, ()))
            if len(a) != 1 or a not in '123456ABC?':
                a = '!'
            position[a] += 1
            displayed.append(a)
            underlying.append(view.probes[int(a)-1] + 1 if a in '123456' else None)
        groups.append(dict(uid=t.uid, displayed=displayed, underlying=underlying,
                           ceiling=limit, after=ceilings,
                           saved=sum(ceilings[a-1] for a in underlying if a is not None)))
    log.check()
    valid = [g for g in groups if None not in g['underlying']]
    return dict(opening=dict(position), complete_blocks=len(valid), blocks=len(groups),
                constant_position=sum(len(set(g['displayed'])) == 1 for g in valid),
                constant_probe=sum(len(set(g['underlying'])) == 1 for g in valid),
                oracle=sum(g['ceiling']*6 for g in groups),
                uniform=sum(sum(g['after']) for g in groups),
                model_then_oracle=sum(g['saved'] for g in groups), groups=groups)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--base-url', help='omit for offline replay')
    args = p.parse_args()
    spec = json.loads((args.directory / 'config.json').read_text())
    log = Journal(args.directory / 'rotations.jsonl', spec['model'], spec['grammar'], args.base_url)
    report = measure(log)
    print(json.dumps({k: v for k, v in report.items() if k != 'groups'}, indent=2))


if __name__ == '__main__':
    main()
