# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from unittest.mock import patch

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_argbind as argbind
from typhon_light.values import DANGER_dictionary as ddict
from typhon_light.values import DANGER_index as index
from typhon_light.values import DANGER_ops as ops


class DictionaryUnionTests(unittest.TestCase):
    def parity(self, source, answer):
        namespace = {}
        exec(source, namespace)
        expected = eval(answer, namespace)
        result = typhon.run(source + "\n" + answer, 10_000_000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(repr(result.value), repr(expected))

    def test_order_identity_and_shallow_values(self):
        self.parity("""shared = []
a = {1: 'first', 'body': shared}
b = {True: 'last', 'tail': 2}
c = a | b
c['body'].append(7)
alias = c
c |= [('tail', 8), ('extra', 9)]
c |= c
empty = {} | {}
copy = c | c
del copy['body']""", "[list(a.items()), list(b.items()), list(c.items()), alias, empty, list(copy)]")

    def test_indexed_equal_keys(self):
        self.parity("""left = {k:k for k in range(600)}
right = {True: 'new', 700: 8}
out = left | right
out[True] = 'set'
out.update([(True, 'updated')])
del out[4]
out |= [(True, 'final')]""", "[list(out)[:3], list(out)[-2:], left[1], out[1], len(out)]")

    def test_iterables_and_partial_updates(self):
        for source, error in (("[(0,1), (2,3,4)]", "ValueError"),
                              ("[(0,1), ([],2)]", "TypeError"),
                              ("[(0,1), None]", "TypeError")):
            with self.subTest(source=source):
                self.parity("d={}\na=d\ntry: d |= " + source +
                            "\nexcept " + error + ": caught=True", "[caught, list(a.items()), d]")
        self.parity("""d = {}
d |= zip(range(5), range(5))
d |= [range(2), 'xy', b'ab']
d |= ()
r = {}
r.update([('x',1)])
try: wrong = r | [('y', 2)]
except TypeError: caught = True
try: wrong = [] | r
except TypeError: reversed_caught = True""", "[list(d.items()),r,caught,reversed_caught]")

    def test_augmented_and_plain_targets(self):
        self.parity("""events = []
a = [{'v': 0}]
alias = a[0]
def receiver(): events.append('receiver'); return a
def key(i): events.append('key'); return i
def rhs():
    events.append('rhs')
    a[0] = {'other': 3}
    return {'v': 9}
receiver()[key(0)] |= rhs()
try: receiver()[key(10)] |= rhs()
except IndexError: events.append('miss')
receiver()[key(0)] = rhs()""", "[events, a, alias]")
        self.parity("""d = {}
holder = (d,)
try: holder[0] |= [('x', 3)]
except TypeError: caught = True""", "[caught, d]")
        self.parity("""x = 2
def change():
    global x
    x = 70
    return 3
x *= change()
s = {1}
s |= {2}
items=[0]
alias=items
items += [1]
n=2
n |= 4""", "[x, sorted(s), alias, n]")

    def test_analyze_includes_augmented_target_and_rhs(self):
        result = typhon.analyze("data[key] |= incoming", 100_000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(set(result.free), {'data', 'key', 'incoming'})

    def test_prepaid_copy_registration_and_diagnostics(self):
        budget = Serotonin(1000000)
        mapping = ddict.new(budget, [(i, i) for i in range(100)])
        budget.remaining = 20
        with patch.object(ddict, 'TyphonDict', side_effect=AssertionError("unpaid allocation")):
            with self.assertRaises(TyphonError) as caught:
                ddict.shallow_copy(mapping)
        self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)

        budget = Serotonin(1000000)
        mapping = ddict.new(budget, [(i, i) for i in range(100)])
        self.assertEqual(mapping[3], 3)
        with patch.object(index.Index, 'register', side_effect=TyphonError(ErrorKind.BURNOUT, 'stop')):
            with self.assertRaises(TyphonError):
                mapping[110] = 9
        self.assertEqual(len(mapping), 100)
        self.assertNotIn(110, mapping)

        with self.assertRaises(TyphonError) as caught:
            argbind.bind(Serotonin(50), 'x' * 200, [argbind.req('a')], [], {})
        self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)

    def test_nested_key_pays_on_descent(self):
        key = []
        for _ in range(25):
            key = (key,)
        with self.assertRaises(TyphonError) as caught:
            ops.check_dict_key(Serotonin(50), key)
        self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)
        with self.assertRaises(TyphonError) as caught:
            ops.check_dict_key(Serotonin(100000), key)
        self.assertEqual(caught.exception.kind, ErrorKind.TYPE)

    def test_metering_and_worker_recovery(self):
        def cost(n):
            budget = Serotonin(10_000_000)
            d = ddict.new(budget)
            ops.update_dict(budget, d, [(i, i) for i in range(n)])
            before = budget.remaining
            ops.update_dict(budget, d, [(0, i) for i in range(n)])
            return 10_000_000 - before, before - budget.remaining
        small, repeated_small = cost(10)
        big, repeated_big = cost(600)
        self.assertGreater(big, small)
        self.assertGreater(repeated_big, repeated_small)
        stopped = typhon.run("d={}\ntry: d |= enumerate(range(5000))\nfinally: print(999)", 15000)
        self.assertEqual(stopped.error.kind, ErrorKind.BURNOUT)
        self.assertFalse(stopped.output)
        self.assertEqual(typhon.run("a={}\na |= [(1,2)]\na[1]", 10000).value, 2)
