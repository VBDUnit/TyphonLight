# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import typhon_light as typhon
from typhon_light import builtins
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_methods as methods


def run(source, **options):
    return typhon.run(source, 10 ** 6, DANGER_run_in_current_process=True, **options)


class GetattrTest(unittest.TestCase):
    def test_reads_public_values_and_evaluates_all_arguments_once(self):
        result = run('''events = []
def record(label, value):
    events.append(label)
    return value
selected = getattr(record("object", math), record("name", "p" + "i"), record("default", 99))
[selected == math.pi, events, getattr(ValueError("message"), "args"), getattr(math, "missing", None),
 getattr(tre.search("a", "a"), "lastindex", 99)]
''')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [True, ['object', 'name', 'default'], ('message',), None, None])

    def test_missing_member_raises_guest_attribute_error(self):
        result = run('''try:
    getattr(math, "missing")
except AttributeError:
    result = "caught"
result
''')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, 'caught')

    def test_error_categories_and_positions(self):
        for expression, kind, message in (
                ('getattr()', ErrorKind.TYPE, 'from 2 to 3'),
                ('getattr(math, "pi", 0, 0)', ErrorKind.TYPE, 'from 2 to 3'),
                ('getattr(math, "pi", default=0)', ErrorKind.TYPE, 'keyword'),
                ('getattr(math, 1, 0)', ErrorKind.TYPE, 'non-empty string'),
                ('getattr(math, "", 0)', ErrorKind.TYPE, 'non-empty string'),
                ('getattr(math, "__class__", 0)', ErrorKind.VALUE, 'private'),
                ('getattr(math, "pi_", 0)', ErrorKind.VALUE, 'private'),
                ('getattr(math, "sqrt", 0)', ErrorKind.PYTHON_MISMATCH, 'can only be called')):
            with self.subTest(expression=expression):
                result = run('x = 1\nresult = ' + expression)
                self.assertFalse(result.ok)
                self.assertEqual(result.error.kind, kind, result.error)
                self.assertIn(message, result.error.message)
                self.assertEqual(tuple(result.error.position), (2, 10))

    def test_nested_eval_and_exec_use_the_same_dispatch(self):
        result = run('''code = 'getattr(math, "pi")'
exec('pi = ' + code)
[eval(code) == pi, pi == math.pi]
''')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [True, True])
        refused = run('code = "getattr(math, \'__class__\', 0)"\neval(code)')
        self.assertFalse(refused.ok)
        self.assertEqual(refused.error.kind, ErrorKind.VALUE)

    def test_budget_for_name_lookup_and_getter(self):
        calls = []

        def lookup(value, name):
            calls.append('lookup')

            def getter(serotonin):
                calls.append('getter')
                serotonin.stress(20)
                return 1

            return getter

        with patch.object(methods, 'member_read_lookup', lookup):
            cases = [('x' * 100, 25, []), ('x', 6, []), ('x', 25, ['lookup', 'getter'])]
            for name, budget, expected in cases:
                with self.subTest(length=len(name), budget=budget):
                    calls.clear()
                    evaluator = SimpleNamespace(serotonin=Serotonin(budget), registry=None, type_registry=None)
                    with self.assertRaises(TyphonError) as caught:
                        builtins.call(evaluator, 'getattr', [0, name, 99], {})
                    self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)
                    self.assertEqual(calls, expected)
