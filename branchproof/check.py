"""Independent release checks: enumerate decision trees; replay every world singly."""
from itertools import product


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exhaustive(t):
    """No solver imports. Keep all achievable (wins, cost) pairs, even dominated ones."""
    def dfs(rows, columns, budget):
        if len({t.labels[r] for r in rows}) == 1:
            return {(len(rows), 0)}
        outcomes = {(0, 0)}
        for j in columns:
            c = t.costs[j]
            if c > budget:
                continue
            ones = {r for r in rows if t.rows[r][j] == '1'}
            if not ones or ones == rows:
                continue
            a = dfs(rows - ones, columns - {j}, budget - c)
            b = dfs(ones, columns - {j}, budget - c)
            outcomes.update((u + w, v + x + c * len(rows)) for (u, v), (w, x) in product(a, b))
        return outcomes
    points = dfs(set(range(len(t.rows))), set(range(len(t.costs))), t.budget)
    return max(points, key=lambda z: (z[0], -z[1]))


def check_worlds(t, result):
    """Recompute all evidence directly from observations instead of trusting partitions."""
    visited = set()
    for hidden, row in enumerate(t.rows):
        tests, paid, cursor = {}, 0, 0
        while True:
            node = result['nodes'][cursor]
            visited.add(cursor)
            alive = [i for i, bits in enumerate(t.rows)
                     if all(bits[j] == bit for j, bit in tests.items())]
            require(alive == list(node['rows']) and node['remaining'] == t.budget - paid,
                    f'wrong evidence at {t.uid}/{cursor}')
            a = node['action']
            if a not in '123456':
                break
            j = int(a) - 1
            require(j not in tests, 'duplicate probe')
            paid += t.costs[j]
            require(paid <= t.budget, 'budget exceeded')
            tests[j] = row[j]
            cursor = node['children'][row[j]]
        leaf = result['leaves'][hidden]
        require(leaf['row'] == hidden and leaf['paid'] == paid and leaf['leaf'] == cursor
                and leaf['answer'] == a and leaf['hit'] == (a == t.labels[hidden])
                and leaf['certificate'] == all(t.labels[i] == a for i in alive),
                'terminal mismatch')
        w = leaf['witness']
        if len({t.labels[i] for i in alive}) > 1:
            require(w in alive and t.labels[w] != t.labels[hidden], 'missing counterexample')
        else:
            require(w is None, 'spurious counterexample')
    require(len(visited) == len(result['nodes']), 'unreachable nodes')
