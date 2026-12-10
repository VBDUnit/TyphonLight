# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import importlib
import itertools
import unittest
from unittest.mock import patch

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_ops as ops


class SliceAssignmentTests(unittest.TestCase):
    def parity(self, source, answer):
        namespace = {}
        exec(source, namespace)
        expected = eval(answer, namespace)
        result = typhon.run(source + "\n" + answer, 1_000_000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(repr(result.value), repr(expected))

    def test_reference_boundaries_and_lengths(self):
        for lo, hi, step in itertools.product((None, -30, -3, 0, 3, 30, True),
                                              (None, -30, -1, 0, 3, 30, False),
                                              (None, -3, -1, 0, True, 2, 1 << 100)):
            for n in (0, 2, 5):
                with self.subTest(lo=lo, hi=hi, step=step, n=n):
                    expected = list(range(5))
                    actual = expected.copy()
                    replacement = [9] * n
                    try:
                        expected[lo:hi:step] = replacement
                    except ValueError:
                        with self.assertRaises(TyphonError) as failure:
                            ops.set_slice(Serotonin(100000), actual, lo, hi, step, replacement)
                        self.assertEqual(failure.exception.kind, ErrorKind.VALUE)
                    else:
                        ops.set_slice(Serotonin(100000), actual, lo, hi, step, replacement)
                    self.assertEqual(actual, expected)

    def test_aliases_snapshots_and_iterables(self):
        self.parity("""a = [1, 2, 3]
alias = a
a[1:] = a
a[::-1] = a
a[0:0] = range(2)
a[10**48:-(10**48)] = 'xy'
a[:False] = b'ab'
a[1:3] = []
a[::2] = list(reversed(a[::2]))
a[-1:] += range(2)
a[:1] *= False
a[0:1] *= 3
x = a[True::True]
del a[False:True:True]""", "[a, alias, x]")
        self.parity("""item = [1]
a = []
a[:] = [item]
item.append(2)""", "a")

    def test_evaluation_order_and_renormalization(self):
        self.parity("""a = [0,1,2,3]
events = []
def mark(x): events.append(x); return x
def receiver(): events.append('receiver'); return a
def replacement():
    events.append('rhs')
    a[:] = [7]
    return [5]
receiver()[mark(-2):mark(4):mark(1)] += replacement()
first = list(a)
receiver()[mark(2):mark(2)] = replacement()
try: receiver()[::mark(0)] += replacement()
except ValueError: events.append('invalid')""", "[first,a,events]")

    def test_failures_preserve_target(self):
        self.parity("""a = [0,1,2]
alias = a
try: a[::2] = [9]
except ValueError: one = list(a)
try: a[1:] = 6
except TypeError: two = list(a)
try: a[::0] = []
except ValueError: three = list(a)
try: a[::2] += [4]
except ValueError: four = list(a)
t = (3,4)
try: t[:] = [7]
except TypeError: immutable = True""", "[alias,one,two,three,four,immutable]")

    def test_analysis_and_parse_budget(self):
        result = typhon.analyze("a[lo:hi:step] += changes", 100_000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(set(result.free), {'a','lo','hi','step','changes'})
        source = "a[lo:hi:step] = b"
        tokens = tokenize(Serotonin(100000), source)
        with self.assertRaises(TyphonError) as stop:
            parse(Serotonin(3), tokens)
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)

    def test_static_walker_prepays_literal_runs_and_parameter_names(self):
        walker_type = importlib.import_module("typhon_light.analyze")._NameWalker
        with self.assertRaises(TyphonError) as stop:
            walker_type(Serotonin(20)).walk([""] * 100)
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)
        source = "def f(*, " + "x" * 250 + "): pass"
        budget = Serotonin(100000)
        tree = parse(budget, tokenize(budget, source))
        with self.assertRaises(TyphonError) as stop:
            walker_type(Serotonin(100)).walk(tree)
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)

    def test_snapshot_and_tail_prepaid_before_write(self):
        a = list(range(100))
        original = a.copy()
        with self.assertRaises(TyphonError) as stop:
            ops.set_slice(Serotonin(40), a, 0, 0, None, [7])
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)
        self.assertEqual(a, original)
        ops.set_slice(Serotonin(40), a, 100, 100, None, [7])
        self.assertEqual(a, original + [7])

        with patch.object(ops, 'iter_elements', side_effect=AssertionError('unpaid materialization')):
            with self.assertRaises(TyphonError) as stop:
                ops.set_slice(Serotonin(25), a, -(1 << 256), None, None, [7])
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)
        with self.assertRaises(TyphonError) as stop:
            ops._snapshot_stream(Serotonin(10), iter(range(50)))
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)
        with self.assertRaises(TyphonError) as stop:
            ops.in_place_mul(Serotonin(15), a, 0)
        self.assertEqual(stop.exception.kind, ErrorKind.BURNOUT)
        self.assertEqual(a, original + [7])
        def broken():
            yield 1
            raise TyphonError(ErrorKind.VALUE, "iteration failed", guest_type="ValueError")
        with patch.object(ops, 'iter_elements', side_effect=lambda *args: ops._snapshot_stream(args[0], broken())):
            with self.assertRaisesRegex(TyphonError, 'iteration failed'):
                ops.set_slice(Serotonin(1000), a, None, None, None, ())
        self.assertEqual(a, original + [7])

    def test_pool_terminal_stop_and_recovery(self):
        result = typhon.run("a = [1]\ntry: a[:] = range(20000)\nfinally: print(999)", 15000)
        self.assertEqual(result.error.kind, ErrorKind.BURNOUT)
        self.assertFalse(result.output)
        self.assertEqual(typhon.run("a=[0,1,2]\na[::2]=[4,5]\na", 10000).value, [4,1,5])
