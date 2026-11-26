# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Распаковка литералов в скрипте, строке и вложенном исходнике."""
import unittest

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin


def run(source):
    return typhon.run(source, 10 ** 6, DANGER_run_in_current_process=True)


class LiteralUnpackingTest(unittest.TestCase):
    def test_list_tuple_and_fstring(self):
        result = run('xs = [3, 4]\n[[0, *xs, 5], (*xs, 1), f"{  [2, *xs]}"]')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [[0, 3, 4, 5], (3, 4, 1), '[2, 3, 4]'])

    def test_invalid_syntax_has_a_syntax_error(self):
        for source in ('value = (*xs)', 'value = (*xs for xs in x)', 'value = [*xs for xs in x]',
                       'value = [*]', 'value = [*xs 2]', 'value = (2 *)', 'value = {*xs for xs in x}'):
            with self.subTest(source=source):
                result = run(source)
                self.assertFalse(result.ok)
                self.assertEqual(result.error.kind, ErrorKind.SYNTAX, result.error)
                self.assertIsNone(result.error.mismatch)

    def test_existing_syntax_for_multiplication_assignment_and_text(self):
        result = run('''head, *tail = [1, 2, 3]
label = "[*xs]"  # (*xs,)
[head, tail, (2 * 3, 3 * 4), [6 * 7], label]
''')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, [1, [2, 3], (6, 12), [42], '[*xs]'])

    def test_literal_in_nested_source(self):
        result = run('xs = [3]\nexec("combined = [1, *xs]")\neval("(*combined,)")')
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, (1, 3))
        source = 'if False:\n    eval("[*xs]")\n42'
        self.assertEqual(run(source).value, 42)
        analysis = typhon.analyze(source, 10 ** 6, DANGER_run_in_current_process=True)
        self.assertTrue(analysis.ok, analysis.error)
        self.assertFalse(analysis.uses_dynamic)
        self.assertIn('xs', analysis.free)

    def test_parser_budget_can_run_out_before_the_diagnostic(self):
        source = '[1, *' + '(' * 25 + '2' + ')' * 25 + ']'
        tokens = tokenize(Serotonin(10 ** 6), source)
        with self.assertRaises(TyphonError) as caught:
            parse(Serotonin(100), tokens)
        self.assertEqual(caught.exception.kind, ErrorKind.BURNOUT)
        source = 'if False:\n    eval(' + repr(source) + ')'
        analysis = typhon.analyze(source, 300, DANGER_run_in_current_process=True)
        self.assertFalse(analysis.ok)
        self.assertEqual(analysis.error.kind, ErrorKind.BURNOUT)
