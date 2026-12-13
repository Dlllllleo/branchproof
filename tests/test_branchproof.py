import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from branchproof.check import check_worlds, exhaustive
from branchproof.core import Task, ceiling_after, classify, fixed_ceiling, gains, oracle
from branchproof.engine import ARMS, LOSSES, Node, baseline, evaluate
from branchproof.generate import FAMILIES, clean, suite
from branchproof.model import Journal, messages, payload
from branchproof.report import paired, random_ceiling
from branchproof.rotate import rotations


class TestDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = list(suite())

    def test_regeneration_and_layout(self):
        self.assertEqual(self.tasks, list(suite()))
        self.assertEqual(len({t.uid for t in self.tasks}), 96)
        for t, p in zip(self.tasks[::2], self.tasks[1::2]):
            self.assertTrue(clean(t) and classify(t) and classify(p))
            self.assertEqual(p.labels, ''.join(t.labels[i] for i in p.worlds))
            for i, r in enumerate(p.worlds):
                self.assertEqual(p.rows[i], ''.join(t.rows[r][j] for j in p.probes))
            self.assertEqual(p.costs, tuple(t.costs[j] for j in p.probes))
            self.assertEqual(exhaustive(t), exhaustive(p))
            self.assertEqual(random_ceiling(t), random_ceiling(p))

    def test_solver_against_enumeration_including_tiebreak(self):
        for t in self.tasks + list(suite(303, 3)):
            result = baseline(t, 'oracle')
            check_worlds(t, result)
            best, price = exhaustive(t)
            self.assertEqual((best, price), oracle(t)(t.root, t.budget)[:2])
            self.assertEqual((best, price), (result['count']['certified'], result['count']['paid']))
            self.assertLessEqual(fixed_ceiling(t), best)
            self.assertLessEqual(random_ceiling(t), best)
            self.assertEqual(best, 6 if t.family == 'alias' else 8)

    def test_greedy_trap_survives_tie_breaking(self):
        for t in self.tasks:
            if t.family != 'trap':
                continue
            self.assertLess(fixed_ceiling(t), 8)
            gain = gains(t, t.root, t.budget)
            for j, g in gain.items():
                if g == max(gain.values()):
                    self.assertLessEqual(ceiling_after(t, oracle(t), t.root, t.budget, j), 6)

    def test_conflicting_duplicate_is_impossible(self):
        for t in self.tasks:
            if t.family == 'alias':
                unbounded = replace(t, budget=sum(t.costs))
                r = baseline(unbounded, 'oracle')
                self.assertEqual(r['count']['certified'], 6)
                self.assertEqual(r['count']['deferred'], 2)

    def test_new_rotation_blocks(self):
        known = {(t.rows, t.labels, t.costs) for t in self.tasks}
        blocks = list(rotations())
        self.assertEqual(len(blocks), 32)
        for block in blocks:
            for t in block:
                self.assertNotIn((t.rows, t.labels, t.costs), known)
                self.assertEqual(t.labels, block[0].labels)
            for j in range(6):
                self.assertEqual({t.probes[j] for t in block}, set(range(6)))

    def test_invalid_task(self):
        with self.assertRaises(ValueError):
            replace(self.tasks[0], costs=(0,)*6)


class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.t = next(suite(201, 1))
        self.root = Node(self.t, self.t.root, self.t.budget, ())

    def test_chance_hits_and_witness(self):
        r = evaluate(self.t, lambda n: 'A')
        self.assertEqual((r['count']['hit'], r['count']['certified']), (4, 0))
        self.assertEqual(r['count']['lost_guess'], 8)
        check_worlds(self.t, r)
        r['leaves'][1]['witness'] = 1
        with self.assertRaises(ValueError):
            check_worlds(self.t, r)

    def test_defer_and_invalid_actions(self):
        for bad in (None, '', 'A.', 'AB', '? ', '9', 'A\nB'):
            r = evaluate(self.t, lambda n: bad)
            self.assertEqual(r['count']['invalid'], 8)
            self.assertEqual(r['count']['lost_format'], 8)
        self.assertEqual(evaluate(self.t, lambda n: '?')['count']['lost_defer'], 8)

    def test_over_budget_and_repeated(self):
        for price in (1, 2):
            a = str(self.t.costs.index(price) + 1)
            r = evaluate(self.t, lambda n: a)
            self.assertEqual(r['count']['invalid'], 8)
            self.assertEqual(r['count']['paid'], price*8)
            check_worlds(self.t, r)
        expensive = str(self.t.costs.index(2)+1)
        limited = replace(self.t, budget=1)
        self.assertEqual(evaluate(limited, lambda n: expensive)['count']['paid'], 0)

    def test_stop_only_pure_and_wrong_readout(self):
        t = replace(self.t, budget=0, labels='C'*8)
        self.assertEqual(evaluate(t, lambda n: 'A')['count']['lost_readout'], 8)
        self.assertEqual(evaluate(t, lambda n: 'C')['count']['certified'], 8)
        self.assertEqual(evaluate(t, lambda n: '?')['count']['lost_defer'], 8)
        t = replace(t, labels='AB'*4)
        self.assertEqual(oracle(t)(t.root, 0)[0], 0)

    def test_noninformative_test_does_not_duplicate_worlds(self):
        t = replace(self.t, rows=tuple('1'+s[1:] for s in self.t.rows))
        r = evaluate(t, lambda n: '?' if n.history else '1')
        self.assertEqual(len(r['nodes']), 2)
        check_worlds(t, r)

    def test_regret_identity_for_many_policies(self):
        for t in suite(66, 3):
            for j in range(10):
                r = evaluate(t, lambda n: n.options[j % len(n.options)])
                check_worlds(t, r)
                c = r['count']
                self.assertEqual(c['certified'] + sum(c['lost_'+k] for k in LOSSES), c['ceiling'])

    def test_information_boundary(self):
        for arm in ARMS:
            content = messages(self.root, arm)[1]['content']
            self.assertNotIn(self.t.uid, content)
            self.assertNotIn(self.t.family, content)
        self.assertEqual(messages(self.root, 'history'), messages(self.root, 'filtered'))
        t = self.t
        left, _ = t.partition(t.root, 0)
        child = Node(t, left, t.budget-t.costs[0], (('1', '0'),))
        self.assertNotIn('1', child.available)
        self.assertEqual(messages(child, 'filtered')[1]['content'].count('Row '), len(left))
        self.assertEqual(messages(child, 'history')[1]['content'].count('Row '), 8)

    def test_cue_interventions_change_only_expected_lines(self):
        def get(arm):
            return payload(self.root, arm, 'test', True)['messages'][1]['content'].splitlines()
        lines = get('history')
        for k in range(1, 6):
            for cue, changed in [('header', [0]), ('menu', [12, 13])]:
                other = get(f'{cue}-{k}')
                self.assertEqual([i for i, line in enumerate(lines) if line != other[i]], changed)
                self.assertEqual(other[0 if cue=='header' else 12].split()[-6:],
                                 list('123456'[k:] + '123456'[:k]))

    def test_caching_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'calls.jsonl'
            journal = Journal(path, 'test', url='unused')
            with patch('branchproof.model.complete', return_value={'content': 'A'}) as call:
                for arm in ARMS:
                    self.assertEqual(journal.policy(arm)(self.root), 'A')
                self.assertEqual(call.call_count, 2)
            log = Journal(path, 'test')
            with self.assertRaises(ValueError):
                log.check()
            with self.assertRaises(ValueError):
                Journal(path, 'changed').policy('plain')(self.root)
            data = path.read_text()
            path.write_text(data+data)
            with self.assertRaises(ValueError):
                Journal(path,'test')

    def test_zero_paired_difference(self):
        ts = list(suite(42, 2))
        data = [baseline(t, 'greedy') for t in ts]
        self.assertEqual(paired(ts, data, data, draws=80)['percentile_95_pp'], [0, 0])


if __name__ == '__main__':
    unittest.main()
