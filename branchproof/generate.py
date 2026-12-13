"""Seeded paired benchmark with no dependency on model predictions."""
import random
from dataclasses import replace
from .core import Task, classify

FAMILIES = ('shortcut', 'adaptive', 'trap', 'alias')


def proposal(rng, uid, family):
    labels = list('AAAABBBB' if family == 'shortcut' else 'AAABBBCC')
    rng.shuffle(labels)
    costs = [1, 1, 1, 2, 2, 2]
    rng.shuffle(costs)
    bits = [[rng.choice('01') for _ in costs] for _ in labels]
    budget = 3
    if family == 'shortcut':
        budget = 2
        j = rng.choice([j for j, c in enumerate(costs) if c == 2])
        positive = rng.choice('AB')
        for i, label in enumerate(labels):
            bits[i][j] = str(int(label == positive))
    if family == 'alias':
        a, b = rng.choice([(i, j) for i in range(8) for j in range(i)
                           if labels[i] != labels[j]])
        bits[a] = bits[b][:]
    return Task(uid, family, tuple(map(''.join, bits)), ''.join(labels), tuple(costs), budget)


def clean(t):
    # Eliminate constant probes and duplicate/complement columns.
    normalized = {tuple(int(row[j] != t.rows[0][j]) for row in t.rows)
                  for j in range(len(t.costs))}
    return (len(set(t.rows)) == 8 - int(t.family == 'alias')
            and len(normalized) == len(t.costs) and all(any(col) for col in normalized))


def permute(t, rng):
    cols = rng.sample(range(6), 6)
    rows = rng.sample(range(8), 8)
    return replace(t, uid=t.uid + 'p',
                   rows=tuple(''.join(t.rows[i][j] for j in cols) for i in rows),
                   labels=''.join(t.labels[i] for i in rows),
                   costs=tuple(t.costs[j] for j in cols), probes=tuple(cols), worlds=tuple(rows))


def suite(seed=20261213, per_family=12):
    if per_family < 1:
        raise ValueError('positive per_family required')
    for family in FAMILIES:
        for k in range(per_family):
            uid = f'{family}-{k + 1:02d}'
            rng = random.Random(f'branchproof:v1:{seed}:{uid}')
            for _ in range(20000):
                t = proposal(rng, uid, family)
                if clean(t) and classify(t):
                    yield t
                    yield permute(t, rng)
                    break
            else:
                raise RuntimeError(f'generator exhausted at {uid}')
