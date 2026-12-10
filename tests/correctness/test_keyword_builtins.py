# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from unittest.mock import patch

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_codec as codec


def run(source, budget=1_000_000):
    return typhon.run(source, budget, DANGER_run_in_current_process=True)


class KeywordBuiltinsTest(unittest.TestCase):
    def assert_parity(self, expression):
        expected = eval(expression)
        result = run(expression)
        self.assertTrue(result.ok, result.error)
        self.assertIs(type(result.value), type(expected))
        self.assertEqual(result.value, expected)

    def test_keywords_and_unpacking(self):
        for expression in (
            r'b"\xffx".decode(errors="replace")',
            r'b"\xe9".decode(**{"errors":"strict","encoding":"latin-1"})',
            'list(enumerate(start=-2, iterable="ab"))',
            'list(enumerate(**{"start":True, "iterable":(4,5)}))',
            'min(range(0), default=None)', 'max("", default=[])',
            'min([9,11], **{"default":0})', 'max([1,True], default="a")',
            'min(7, 6, 8)', 'max(range(50), default=False)',
        ):
            with self.subTest(expression=expression):
                self.assert_parity(expression)

    def test_sort_stability_and_alias(self):
        values = [1, True, 0, False, 2.0, 0.0, 2, 1.0] * 11
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                script = "a=" + repr(values) + "\nb=a\nr=a.sort(**{'reverse':" + str(reverse) + "})\n[b,r]"
                result = run(script)
                self.assertTrue(result.ok, result.error)
                actual, returned = result.value
                self.assertIsNone(returned)
                self.assertEqual([(type(x), x) for x in actual],
                                 [(type(x), x) for x in sorted(values, reverse=reverse)])
        result = run('[].sort(reverse=True)')
        self.assertTrue(result.ok, result.error)
        self.assertIsNone(result.value)

    def test_errors_are_guest_exceptions(self):
        for expression, error in (
            ('b"a".decode("utf-8", encoding="ascii")', TypeError),
            ('b"a".decode(errors=None)', TypeError),
            ('b"a".decode(spelling="utf-8")', TypeError),
            ('[].sort(True)', TypeError), ('[].sort(extra=True)', TypeError),
            ('min(1,2,default=0)', TypeError), ('max(default=0)', TypeError),
            ('min(1,default=0)', TypeError), ('min(())', ValueError),
            ('max([], unknown=0)', TypeError), ('enumerate([], iterable=[])', TypeError),
            ('enumerate([], start=1.5)', TypeError), ('enumerate(iterable=3)', TypeError),
        ):
            with self.subTest(expression=expression):
                with self.assertRaises(error):
                    eval(expression)
                result = run("try: " + expression + "\nexcept " + error.__name__ + ": caught=True\ncaught")
                self.assertIs(result.value, True, result.error)

    def test_lazy_and_analysis(self):
        self.assertEqual(run('for i,x in enumerate(start=-2, iterable=range(10000000)):\n    break\n(i,x)',
                             10000).value, (-2, 0))
        result = typhon.analyze('answer=min(items, default=fallback)', 100000,
                                DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(set(result.free), {'items', 'fallback'})

    def test_large_arguments_prepaid_and_recovery(self):
        # The codec must stop before normalizing a long name, including an invalid one.
        with patch.object(codec, "_normalize", side_effect=AssertionError("unpaid normalization")):
            with self.assertRaises(TyphonError) as failure:
                codec.decode(Serotonin(100), b"", "a" * 1000)
            self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)
        class ObservedSource(str):
            def replace(self, *args):
                raise AssertionError("unpaid newline normalization")
        with self.assertRaises(TyphonError) as failure:
            tokenize(Serotonin(100), ObservedSource("a" * 1000))
        self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)
        self.assertLess(run('min(range(100), default=0)').serotonin_remaining,
                        run('min(range(10), default=0)').serotonin_remaining)
        stopped = typhon.run('try: max(range(100000),default=0)\nfinally: print(999)', 10000)
        self.assertEqual(stopped.error.kind, ErrorKind.BURNOUT)
        self.assertFalse(stopped.output)
        self.assertEqual(typhon.run('max([],default=17)', 10000).value, 17)
