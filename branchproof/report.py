"""Paired comparisons. The independent unit is the base task, not a row or prompt."""
import random
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from .generate import FAMILIES


def random_ceiling(t):
    """Uniform affordable unused probes; perfect terminal decoder; expectation, not rollout."""
    @lru_cache(None)
    def go(s, b, unused):
        if len(t.targets(s)) == 1:
            return Fraction(len(s))
        options = [j for j in unused if t.costs[j] <= b]
        if not options:
            return Fraction(0)
        total = sum(go(p, b - t.costs[j], unused - {j})
                    for j in options for p in t.partition(s, j) if p)
        return total / len(options)
    return go(t.root, t.budget, frozenset(range(len(t.costs))))


def totals(results):
    c = Counter()
    for r in results:
        c.update(r['count'])
    return dict(c)


def describe(tasks, results):
    group = defaultdict(list)
    for t, r in zip(tasks, results):
        group[t.family].append(r)
    opening = Counter(r['nodes'][0]['action'] for r in results)
    agreement = Counter(both_tests=0, same_column=0, same_probe=0)
    for k in range(0, len(tasks), 2):
        a, b = [r['nodes'][0]['action'] for r in results[k:k + 2]]
        if a in '123456' and b in '123456':
            agreement['both_tests'] += 1
            agreement['same_column'] += int(a == b)
            agreement['same_probe'] += int(tasks[k].probes[int(a)-1] == tasks[k+1].probes[int(b)-1])
    return dict(total=totals(results), by_family={f: totals(group[f]) for f in FAMILIES},
                opening=dict(opening), paired_opening=dict(agreement))


def paired(tasks, before, after, draws=4000):
    """CI for percentage-point change. Keep both layouts and every hidden row together."""
    rng = random.Random(314159)
    strata = defaultdict(list)
    for k in range(0, len(tasks), 2):
        def wins(items):
            return sum(r['count']['certified'] for r in items[k:k+2])
        strata[tasks[k].family].append(wins(after) - wins(before))
    mult = 100.0 / (len(tasks) * 8)
    diff = sum(sum(arr) for arr in strata.values())
    samples = sorted(sum(sum(rng.choices(v, k=len(v))) for v in strata.values())
                     for _ in range(draws))
    return dict(delta_pp=round(diff * mult, 3),
                percentile_95_pp=[round(samples[i] * mult, 3)
                                  for i in (draws // 40, draws - draws // 40 - 1)],
                draws=draws, seed=314159, clusters=len(tasks)//2)
