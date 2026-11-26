# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

import unittest

from typhon_light import api


def run(source, serotonin=10**7, **options):
    return api.run(source, serotonin, DANGER_run_in_current_process=True, **options)


class LanguageExtensionsTest(unittest.TestCase):
    def test_re_import_uses_existing_module_and_binds_name(self):
        result = run('re = 7\nbefore = re\nimport re as rx\nimport re\n'
                     'from re import search as find\n'
                     '[before, re is tre, rx is re, find("b+", "abbb").group()]')
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, [7, True, True, 'bbb'])

    def test_re_can_be_an_input_before_import(self):
        result = run('re + 1', inputs={'re': 2})
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, 3)
        self.assertIsNotNone(run('re.search("a", "a")').error)

    def test_matrix_operator_has_its_own_diagnostic(self):
        for source, mismatch in (('@wrap\ndef f(): pass', 'decorator'),
                                 ('x @= 2', 'matrix-assignment'),
                                 ('1 @ 2', 'matrix-multiplication')):
            with self.subTest(source=source):
                self.assertEqual(run(source).error.mismatch, mismatch)
        self.assertIn('Matrix multiplication with `@` is not available here. Only', run('1 @ 2').error.message)
        self.assertEqual(run('"@" # @').value, '@')

    def test_unpacking_in_calls_and_displays(self):
        code = ('def combine(a, b, c=0): return (a, b, c)\n'
                '[combine(*[1], *[2], **{"c": 3}), [0, *range(2), 3], '
                '(*[1, 2],), sorted({*range(2), *[1, 2]}), '
                '{**{1: "a", None: "n"}, 1: "b", **{2: "c"}}]')
        result = run(code)
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, [(1, 2, 3), [0, 0, 1, 3], (1, 2),
                                        [0, 1, 2], {1: 'b', None: 'n', 2: 'c'}])

    def test_unpacking_checks_keywords_before_target_entry(self):
        code = ('def target(a=0): print("entered"); return a\n'
                'try: target(**{"a": 1}, a=2)\n'
                'except TypeError: print("duplicate")\n'
                'try: target(**{1: 7})\n'
                'except TypeError: print("key type")')
        result = run(code)
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.output, ['duplicate\n', 'key type\n'])

    def test_unpacking_evaluates_each_part_once_and_in_order(self):
        source = ('def log(mark, value): print(mark); return value\n'
                  'def f(a, b): return a + b\n'
                  'r = f(b=log("b", 2), *log("a", [1]))\n'
                  'd = {**log("first", {"x": 1}), "x": log("last", 2)}\n'
                  '[r, d]')
        result = run(source)
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.output, ['a\n', 'b\n', 'first\n', 'last\n'])
        self.assertEqual(result.value, [3, {'x': 2}])

    def test_unpacking_burnout_is_terminal(self):
        result = run('try: x = [*range(1000000)]\nexcept: print("caught")\n'
                     'print("finished")', serotonin=4000)
        self.assertEqual(result.error.kind, 'burnout')
        self.assertEqual(result.output, [])

    def test_variadic_positional_parameters(self):
        result = run('def f(head=7, *rest): return (head, rest)\n'
                     '[f(), f(head=5), f(*[1, 2, 2]), f(1, *(), **{})]')
        self.assertIsNone(result.error, result.error)
        self.assertEqual(result.value, [(7, ()), (5, ()), (1, (2, 2)), (1, ())])
        error = run('def f(*rest): return rest\nf(rest=1)').error
        self.assertEqual(error.guest_type, 'TypeError')
        self.assertIn('unexpected keyword', error.message)

    def test_variadic_parameter_local_to_function_analysis(self):
        result = api.analyze('def f(one, *rest): return len(rest) + outside\nf(0)',
                             10**7, DANGER_run_in_current_process=True)
        self.assertIsNone(result.error, result.error)
        self.assertEqual(set(result.free), {'outside'})
        self.assertEqual(result.functions['f'], 1)
