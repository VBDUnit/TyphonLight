# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Диагностика звёздочки в литералах без расширения исполняемой грамматики."""
import unittest

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin


def run(source):
    return typhon.run(source, 10 ** 6, DANGER_run_in_current_process=True)


class LiteralUnpackingTest(unittest.TestCase):
    def test_reports_the_star_in_the_script(self):
        for source in ('result = [first, *xs]', 'result = (*rgb, 1.0)', 'result = (1, *xs,)',
                       'result = [*xs]', 'result = [(1, *xs)]',
                       'result = f"{  [2, *xs]}"', 'result = rf"""heading\n{[*xs]}"""',
                       'result = f"{1:{[*xs]}}"', 'result = f"{f\'{[*xs]}\'}"'):
            with self.subTest(source=source):
                result = run(source)
                self.assertFalse(result.ok)
                self.assertEqual(result.error.kind, ErrorKind.PYTHON_MISMATCH, result.error)
                self.assertEqual(result.error.mismatch, 'literal-unpacking')
                self.assertIn('List the items explicitly', result.error.message)
                self.assertIn('(rgb[0], rgb[1], rgb[2], 1.0)', result.error.message)
                lines = source.splitlines()
                self.assertEqual(tuple(result.error.position), (len(lines), lines[-1].index('*') + 1))

    def test_invalid_syntax_and_call_keep_their_diagnostics(self):
        for source in ('value = (*xs)', 'value = (*xs for xs in x)', 'value = [*xs for xs in x]',
                       'value = [*]', 'value = [*xs 2]', 'value = (2 *)', 'value = max(*xs)'):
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

    def test_nested_source_reports_both_locations_at_execution(self):
        for name in ('eval', 'exec'):
            with self.subTest(builtin=name):
                result = run(f'xs = []\n{name}("bad = [1, *xs]")')
                self.assertFalse(result.ok)
                self.assertEqual(result.error.kind, ErrorKind.PYTHON_MISMATCH, result.error)
                self.assertEqual(result.error.mismatch, 'literal-unpacking')
                self.assertEqual(tuple(result.error.position), (2, 1))
                self.assertIn(f'in the code passed to {name}() at line 1, column 11', result.error.message)

                inactive = f'if False:\n    {name}("bad = [1, *xs]")\n42'
                self.assertEqual(run(inactive).value, 42)
                analysis = typhon.analyze(inactive, 10 ** 6, DANGER_run_in_current_process=True)
                self.assertTrue(analysis.ok, analysis.error)
                self.assertTrue(analysis.uses_dynamic)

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
