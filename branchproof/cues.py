"""Root-only sensitivity checks. Reuse one unmodified call across three interventions."""
import argparse
import json
from collections import Counter
from pathlib import Path
from .engine import Node
from .model import Journal
from .rotate import rotations

CUES = ('header', 'menu')


def measure(log, reference):
    summaries, groups = {}, {}
    for cue in CUES:
        counters, choices, blocks = Counter(), Counter(), []
        for views, ref in zip(rotations(), reference):
            t = views[0]
            node = Node(t, t.root, t.budget, ())
            ids = [ref['displayed'][0]]
            for k in range(1, 6):
                a = log.policy(f'{cue}-{k}')(node)
                ids.append(a if len(a) == 1 and a in node.options else '!')
            choices.update(ids)
            # A left shift k puts printed ID a in slot (a - 1 - k) mod 6.
            moved_slots = [((int(a)-1-k) % 6)+1 if a in '123456' else None
                           for k, a in enumerate(ids)]
            if None not in moved_slots:
                counters['complete'] += 1
                counters['same_id'] += int(len(set(ids)) == 1)
                counters['same_slot'] += int(len(set(moved_slots)) == 1)
            blocks.append(dict(uid=t.uid, ids=ids, slots=moved_slots))
        groups[cue] = blocks
        summaries[cue] = {key: counters[key] for key in ('complete', 'same_id', 'same_slot')}
        summaries[cue]['opening'] = dict(choices)
    log.check()
    return summaries, groups


def main():
    from .rotate import measure as column_test
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--base-url', help='omit for offline replay')
    args = p.parse_args()
    spec = json.loads((args.directory / 'config.json').read_text())
    ref = column_test(Journal(args.directory/'rotations.jsonl', spec['model'], spec['grammar']))
    log = Journal(args.directory/'cues.jsonl', spec['model'], spec['grammar'], args.base_url)
    summary, _ = measure(log, ref['groups'])
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
