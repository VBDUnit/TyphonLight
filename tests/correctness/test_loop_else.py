# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin


def run(source):
    return typhon.run(source, 1_000_000, DANGER_run_in_current_process=True)


class LoopElseTest(unittest.TestCase):
    def assert_python_result(self, body):
        source = "events = []\n" + body
        reference = {}
        exec(source, reference)
        result = run(source + "\nevents")
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, reference["events"])

    def test_completion_and_break(self):
        for loop, last in (("for n in []", "pass"), ("while False", "pass"),
                           ("for n in [1, 2]", "continue"), ("while len(events) < 2", "continue"),
                           ("for n in [1]", "break"), ("while True", "break")):
            with self.subTest(loop=loop, last=last):
                self.assert_python_result(loop + ": events.append(1); " + last +
                                          "\nelse: events.append(2); events.append(3)")

    def test_return_and_exception(self):
        for loop in ("for n in [1]", "while True"):
            for action in ("return 9", 'raise ValueError("stop")'):
                with self.subTest(loop=loop, action=action):
                    self.assert_python_result("def search():\n    " + loop + ":\n"
                                              "        try: " + action + "\n"
                                              "        finally: events.append(1)\n"
                                              "    else: events.append(2)\n"
                                              "try: events.append(search())\n"
                                              "except ValueError: events.append(3)")

    def test_nested_target_and_else_binding(self):
        for outer in ("for i in [1, 2]", "while len(events) < 2"):
            for inner in ("for j in []", "while False"):
                for jump in ("break", "continue"):
                    with self.subTest(outer=outer, inner=inner, jump=jump):
                        self.assert_python_result(outer + ":\n    " + inner + ": pass\n"
                                                  "    else:\n        events.append(1)\n"
                                                  "        if True: " + jump + "\n"
                                                  "        else: events.append(2)\n"
                                                  "    events.append(3)\nelse: events.append(4)")

    def test_finally_changes_exit(self):
        for pending, final in (("continue", "break"), ("break", "continue")):
            with self.subTest(pending=pending):
                self.assert_python_result("for i in [1, 2]:\n    try: " + pending +
                                          "\n    finally:\n        events.append(i)\n        " + final +
                                          "\nelse: events.append(3)")

    def test_invalid_jump_is_diagnosed_before_execution(self):
        for loop in ("for n in [1]", "while True"):
            for jump in ("break", "continue"):
                source = 'print(123)\n' + loop + ': break\nelse:\n    if False: ' + jump
                with self.subTest(source=source):
                    with self.assertRaises(SyntaxError):
                        compile(source, "<guest>", "exec")
                    result = run(source)
                    self.assertEqual(result.error.kind, ErrorKind.SYNTAX)
                    self.assertEqual(result.error.position, (4, 15))
                    self.assertIn(jump, result.error.message)
                    self.assertFalse(result.output)
        for source in ("for n in []: pass\nelse: pass\nelse: pass",
                       "while False: pass\nelse pass", "else: pass"):
            with self.subTest(source=source):
                self.assertEqual(run(source).error.kind, ErrorKind.SYNTAX)

    def test_nested_source_has_its_own_loop_scope(self):
        for jump in ("break", "continue"):
            with self.subTest(jump=jump):
                self.assert_python_result("for i in [1]:\n    try: exec(" + repr(jump) +
                                          ")\n    except SyntaxError: events.append(1)\n"
                                          "else: events.append(2)")
        info = typhon.analyze('exec("while False: pass\\nelse: x = external")',
                              100000, DANGER_run_in_current_process=True)
        self.assertTrue(info.ok, info.error)
        self.assertIn("external", info.free)

    def test_analysis_and_function_scope(self):
        for loop in ("for i in []", "while False"):
            with self.subTest(loop=loop):
                source = loop + ": pass\nelse: result = external"
                info = typhon.analyze(source, 100000, DANGER_run_in_current_process=True)
                self.assertTrue(info.ok, info.error)
                self.assertIn("external", info.free)
                self.assertIn("result", info.assigns)
                self.assert_python_result("x = 0\ndef change():\n    " + loop +
                                          ": pass\n    else:\n        global x\n        x = 9\n"
                                          "change()\nevents.append(x)")
                result = run("x = 0\ndef f():\n    return x\n    " + loop +
                             ": pass\n    else: x = 1\nf()")
                self.assertIn("local variable 'x'", result.error.message)

    def test_tree_and_budget(self):
        for loop in ("while False", "for i in []"):
            with self.subTest(loop=loop):
                source = loop + ": pass\nelse: pass"
                tree = parse(Serotonin(100000), tokenize(Serotonin(100000), source))
                self.assertEqual(type(tree.body[0].orelse[0]).__name__, "Pass")
                self.assertEqual(tree.body[0].orelse[0].pos, (2, 7))
                long = source + "; pass" * 150
                self.assertLess(run(long).serotonin_remaining, run(source).serotonin_remaining)
                tokens = tokenize(Serotonin(100000), long)
                with self.assertRaises(TyphonError) as failure:
                    parse(Serotonin(25), tokens)
                self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)

    def test_budget_stop_skips_else_and_worker_recovers(self):
        for loop in ("while True", "for i in range(100000)"):
            source = ("try:\n    " + loop + ": pass\n    else: print(123)\n"
                      "except Exception: print(456)\nfinally: print(789)")
            result = typhon.run(source, 10000)
            self.assertEqual(result.error.kind, ErrorKind.BURNOUT)
            self.assertFalse(result.output)
        self.assertEqual(typhon.run("while False: pass\nelse: x = 7\nx", 100000).value, 7)
