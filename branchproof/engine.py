"""Expand each observation prefix once. Terminal rows are exhaustive, not samples."""
from collections import Counter
from dataclasses import dataclass
from .core import ceiling_after, greedy, oracle

ARMS = ('plain', 'history', 'filtered')
LOSSES = ('probe', 'guess', 'defer', 'readout', 'format')


@dataclass(frozen=True)
class Node:
    task: object
    state: tuple
    remaining: int
    history: tuple

    @property
    def available(self):
        used = {a for a, _ in self.history}
        return ''.join(str(j + 1) for j, c in enumerate(self.task.costs)
                       if c <= self.remaining and str(j + 1) not in used)

    @property
    def options(self):
        return self.available + 'ABC?'

    @property
    def path(self):
        return ' '.join(a + '=' + bit for a, bit in self.history)


def evaluate(task, policy):
    solve = oracle(task)
    nodes, leaves, loss = [], [], Counter({reason: 0 for reason in LOSSES})

    def visit(node):
        state, budget = node.state, node.remaining
        value, _, best = solve(state, budget)
        action = policy(node)
        if not isinstance(action, str) or len(action) != 1 or action not in node.options:
            action = '!'
        ix = len(nodes)
        record = dict(path=node.path, rows=state, remaining=budget, action=action,
                      best=best, ceiling=value, children={})
        nodes.append(record)
        if action in node.available:
            j = int(action) - 1
            gap = value - ceiling_after(task, solve, state, budget, j)
            record.update(loss=gap, kind='probe')
            loss['probe'] += gap
            for bit, part in zip('01', task.partition(state, j)):
                if part:
                    child = Node(task, part, budget - task.costs[j], node.history + ((action, bit),))
                    record['children'][bit] = visit(child)
            return ix

        labels = task.targets(state)
        pure = len(labels) == 1
        if action == '!':
            kind = 'format'
        elif action == '?':
            kind = 'defer'
        elif not pure:
            kind = 'guess'
        else:
            kind = 'certified' if action in labels else 'readout'
        gap = 0 if kind == 'certified' else value
        if gap:
            loss[kind] += gap
        record.update(loss=gap, kind=kind)
        for i in state:
            witness = next((k for k in state if task.labels[k] != task.labels[i]), None)
            leaves.append(dict(row=i, world=task.worlds[i], leaf=ix, paid=task.budget - budget,
                               hit=action == task.labels[i], certificate=kind == 'certified',
                               witness=witness, answer=action, truth=task.labels[i],
                               ambiguous=not pure))
        return ix

    visit(Node(task, task.root, task.budget, ()))
    count = Counter(dict(n=len(leaves), ceiling=nodes[0]['ceiling'], nodes=len(nodes)))
    count.update({'lost_' + k: v for k, v in loss.items()})
    count.update(dict(hit=sum(x['hit'] for x in leaves),
                      certified=sum(x['certificate'] for x in leaves),
                      guessed=sum(x['ambiguous'] and x['answer'] in 'ABC' for x in leaves),
                      deferred=sum(x['answer'] == '?' for x in leaves),
                      justified_defer=sum(x['answer'] == '?' and x['ambiguous'] for x in leaves),
                      invalid=sum(x['answer'] == '!' for x in leaves),
                      paid=sum(x['paid'] for x in leaves)))
    if (sorted(x['row'] for x in leaves) != list(task.root)
            or count['certified'] + sum(loss.values()) != count['ceiling']
            or any(x['loss'] < 0 for x in nodes)):
        raise ValueError('broken partition or regret identity')
    return dict(uid=task.uid, count=dict(count), nodes=nodes,
                leaves=sorted(leaves, key=lambda x: x['row']))


def baseline(t, name):
    if name == 'oracle':
        solve = oracle(t)
        return evaluate(t, lambda n: solve(n.state, n.remaining)[2])
    if name == 'greedy':
        return evaluate(t, lambda n: greedy(t, n.state, n.remaining))
    raise ValueError(name)
