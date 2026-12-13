"""All payoffs count equally likely rows. No language model in the judge."""
from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from typing import Tuple


@dataclass(frozen=True)
class Task:
    uid: str
    family: str
    rows: Tuple[str, ...]   # six noiseless bits per row
    labels: str             # one target per row
    costs: Tuple[int, ...]
    budget: int
    probes: Tuple[int, ...] = (0, 1, 2, 3, 4, 5)  # display column -> base column
    worlds: Tuple[int, ...] = tuple(range(8))   # display row -> base row

    def __post_init__(self):
        if not (len(self.rows) == len(self.labels) == len(self.worlds) == 8
                and len(self.costs) == 6 and sorted(self.probes) == list(range(6))
                and sorted(self.worlds) == list(range(8))
                and all(len(row) == 6 and not set(row) - set('01') for row in self.rows)
                and not set(self.labels) - set('ABC')
                and all(type(c) is int and c > 0 for c in self.costs)
                and type(self.budget) is int and self.budget >= 0):
            raise ValueError('malformed task')

    @property
    def root(self):
        return tuple(range(len(self.rows)))

    def targets(self, state):
        return {self.labels[i] for i in state}

    def partition(self, state, j):
        return tuple(tuple(i for i in state if self.rows[i][j] == bit) for bit in '01')

    def useful(self, state, budget):
        for j, cost in enumerate(self.costs):
            if cost <= budget:
                left, right = self.partition(state, j)
                if left and right:
                    yield j, left, right

    def to_dict(self):
        return asdict(self)


def oracle(t):
    """Return a memoized Bellman solver. Objective: certify, then minimize total spend."""
    @lru_cache(None)
    def solve(state, remaining):
        labels = t.targets(state)
        if len(labels) == 1:
            return len(state), 0, next(iter(labels))
        best = (0, 0, '?')
        for j, left, right in t.useful(state, remaining):
            cost = t.costs[j]
            a, b, _ = solve(left, remaining - cost)
            x, y, _ = solve(right, remaining - cost)
            candidate = (a + x, b + y + cost * len(state), str(j + 1))
            if (candidate[0], -candidate[1]) > (best[0], -best[1]):
                best = candidate
        return best
    return solve


def impurity(t, state):
    """Size times Gini impurity, using exact rationals to detect ties."""
    return len(state) - Fraction(sum(sum(t.labels[i] == label for i in state) ** 2
                                     for label in 'ABC'), len(state))


def gains(t, state, budget):
    before = impurity(t, state)
    return {j: (before - impurity(t, left) - impurity(t, right)) / t.costs[j]
            for j, left, right in t.useful(state, budget)}


def greedy(t, state, budget):
    if len(t.targets(state)) == 1:
        return t.labels[state[0]]
    scores = gains(t, state, budget)
    return str(max(scores, key=scores.get) + 1) if scores else '?'


def fixed_ceiling(t):
    """Best non-adaptive set of tests under the same per-path budget."""
    best = 0
    for k in range(len(t.costs) + 1):
        for cols in combinations(range(len(t.costs)), k):
            if sum(t.costs[j] for j in cols) > t.budget:
                continue
            groups = {}
            for i, row in enumerate(t.rows):
                groups.setdefault(tuple(row[j] for j in cols), []).append(i)
            best = max(best, sum(len(s) for s in groups.values() if len(t.targets(s)) == 1))
    return best


def ceiling_after(t, solve, state, budget, j):
    return sum(solve(part, budget - t.costs[j])[0]
               for part in t.partition(state, j) if part)


def classify(t):
    """Semantic filters, applied before querying any model."""
    n = len(t.rows)
    solve = oracle(t)
    best = solve(t.root, t.budget)[0]
    if t.family == 'alias':
        # Exactly one mixed pair is identical even with unlimited budget.
        return best == n - 2 and solve(t.root, sum(t.costs))[0] == n - 2
    if best != n:
        return False
    after = {j: ceiling_after(t, solve, t.root, t.budget, j)
             for j, _, _ in t.useful(t.root, t.budget)}
    if t.family == 'shortcut':
        return (any(all(len(t.targets(p)) == 1 for p in t.partition(t.root, j))
                    for j in after) and min(after.values()) < n)
    if fixed_ceiling(t) == n:
        return False
    scores = gains(t, t.root, t.budget)
    roots = [j for j in scores if scores[j] == max(scores.values())]
    if t.family == 'trap':
        return max(after[j] for j in roots) <= n - 2
    if t.family == 'adaptive':
        return min(after[j] for j in roots) == n
    raise ValueError(t.family)
