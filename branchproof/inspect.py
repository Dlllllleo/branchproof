"""Inspect a trajectory or reconstruct its exact model request without network access."""
import argparse
import json
from pathlib import Path
from .audit import suite_for
from .engine import ARMS, Node, baseline, evaluate
from .model import Journal, digest, payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('task')
    p.add_argument('--run', type=Path, default=Path('runs/qwen-7b'))
    p.add_argument('--arm', choices=ARMS, default='history')
    p.add_argument('--path', help='show request for this path, e.g. "1=0" or "" for the root')
    args = p.parse_args()
    cfg = json.loads((args.run/'config.json').read_text())
    tasks = {t.uid: t for t in suite_for(args.run)}
    if args.task not in tasks:
        p.error('unknown task')
    t = tasks[args.task]
    journal = Journal(args.run/'calls.jsonl', cfg['model'], cfg['grammar'])
    # The two prompted arms share a root. Replay the history root first.
    if args.arm == 'filtered':
        journal.policy('history')(Node(t, t.root, t.budget, ()))
    result = evaluate(t, journal.policy(args.arm))
    if args.path is None:
        data = dict(task=t.to_dict(), model=result, oracle=baseline(t, 'oracle'))
    else:
        n = next((n for n in result['nodes'] if n['path'] == args.path), None)
        if n is None:
            p.error('unreached path')
        node = Node(t, n['rows'], n['remaining'], tuple(tuple(z.split('=')) for z in args.path.split()))
        req = payload(node, args.arm, cfg['model'], cfg['grammar'])
        data = dict(request=req, response=journal.calls[digest(req)], audit=n)
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
