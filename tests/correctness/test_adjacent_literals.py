# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from unittest.mock import patch

import typhon_light as typhon
from typhon_light.errors import ErrorKind
from typhon_light.evaluator import Evaluator
from typhon_light.lang import parser
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin


def run(source, budget=1_000_000):
    return typhon.run(source, budget, DANGER_run_in_current_process=True)


class AdjacentLiteralsTest(unittest.TestCase):
    def test_python_parity(self):
        for source in (r'("a\t" r"\n" """b""")', r'b"a" rb"\n" b"\x62"',
                       '"a" \\\n "b"', '("a" # comment\n "b") * 2',
                       '"a" "bc"[1:]', '("a", "b" "")', '["a" "b", "c"]',
                       'f"{{" "}}" f"{12:0{4}d}"', '"x" f"" "y"', 'b"" b""',
                       'rf"raw\t{2}" "{"', 'f"{(\'a\' \'b\')!r}" "x"'):
            with self.subTest(source=source):
                result = run(source)
                self.assertTrue(result.ok, result.error)
                self.assertEqual(result.value, eval(source, {}))
        self.assertEqual(run('x="a"\n"b"\nx').value, 'a')

    def test_fields_once_in_order(self):
        source = 'events=[]\ndef mark(x):\n    events.append(x)\n    return x\ns=(f"{mark(1)}" ":" f"{mark(2)}")\n[s,events]'
        self.assertEqual(run(source).value, ['1:2', [1, 2]])

    def test_positions(self):
        for source, position in [('("a"\n b"")', (2, 2)), ('b"" f""', (1, 5)),
                                 ('f"{1}" b"a"', (1, 8))]:
            result = run(source)
            self.assertEqual(result.error.kind, ErrorKind.SYNTAX)
            self.assertEqual(result.error.position, position)
            self.assertIn('mix bytes', result.error.message)
        result = run('("a"\n rf"""line\n{ missing }""")')
        self.assertEqual(result.error.position, (3, 3))

    def test_static_analysis(self):
        result = typhon.analyze('eval("extern" "al")', 1_000_000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertIn('external', result.free)
        self.assertFalse(result.uses_dynamic)
        result = typhon.analyze('"before" f"{external}"', 1_000_000, DANGER_run_in_current_process=True)
        self.assertIn('external', result.free)
        tree = parse(Serotonin(100000), tokenize(Serotonin(100000), 'getattr(obj, "na" "me")'))
        self.assertEqual(tree.body[0].value.args[1].value, 'name')

    def test_budget_and_worker_recovery(self):
        for fragment in ('"x" ', '"" ', 'f"{1}" '):
            small = run(fragment * 100)
            large = run(fragment * 500)
            self.assertTrue(small.ok, small.error)
            self.assertTrue(large.ok, large.error)
            self.assertGreater(small.serotonin_remaining, large.serotonin_remaining)
            self.assertEqual(run(fragment * 500, 300).error.kind, ErrorKind.BURNOUT)
        tokens = tokenize(Serotonin(1000000), '"abc" ' * 500)
        from typhon_light.errors import TyphonError
        with self.assertRaises(TyphonError) as failure:
            parse(Serotonin(100), tokens)
        self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)
        # Repeated evaluation in the normal worker eats the budget after parsing a short source.
        result = typhon.run('while True:\n    x = "begin" f"{123}" "end"', 10000)
        self.assertEqual(result.error.kind, ErrorKind.BURNOUT)
        self.assertEqual(typhon.run('"o" "k"', 100000).value, 'ok')

    def test_nested_format_fields_share_depth_in_both_phases(self):
        source = 'f"{1:{2:{1}}}"'
        with patch.object(parser, "depth_cost", wraps=parser.depth_cost) as depth:
            parse(Serotonin(10000), tokenize(Serotonin(10000), source))
            nested = max(call.args[0] for call in depth.call_args_list)
            depth.reset_mock()
            flat = 'f"{1}{2}{1}"'
            parse(Serotonin(10000), tokenize(Serotonin(10000), flat))
            self.assertGreaterEqual(nested, max(call.args[0] for call in depth.call_args_list) + 2)

        depths = []
        original = Evaluator._fstring

        def observe(ev, node):
            depths.append(ev.depth)
            return original(ev, node)

        with patch.object(Evaluator, "_fstring", observe):
            result = run(source)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(len(depths), 3)
        self.assertLess(depths[0], depths[1])
        self.assertLess(depths[1], depths[2])
