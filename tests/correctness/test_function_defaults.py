# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from typhon_light.evaluator import run_source
from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind


def run(code):
    return run_source(Serotonin(10000000), code)


class FunctionDefaults(unittest.TestCase):
    def test_call_target_resolved_before_arguments(self):
        import typhon_light
        result = typhon_light.run('def remove():\n    exec("def f(a,b=100): return a+b")\n    return 4\n'
                                  'def f(a,b=2): return a+b\nf(remove())', 1000000,
                                  DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.value, 6)

    def test_analyzer_and_input_reads(self):
        import typhon_light
        code = 'def f(a=source): return a\nf()'
        analyzed = typhon_light.analyze(code, 1000000, DANGER_run_in_current_process=True)
        self.assertTrue(analyzed.ok)
        self.assertEqual(set(analyzed.free), {'source'})
        result = typhon_light.run(code, 1000000, inputs={'source': 7, 'unused': 8},
                                  DANGER_run_in_current_process=True)
        self.assertTrue(result.ok)
        self.assertEqual(result.value, 7)
        self.assertEqual(result.input_reads, {'source': 1, 'unused': 0})

    def test_binder_has_own_charge(self):
        from typhon_light.values.DANGER_argbind import bind_function
        with self.assertRaises(TyphonError) as cm:
            bind_function(Serotonin(0), 'f', [], [], None, [], {})
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_error_binding_evaluates_all_arguments_once(self):
        import typhon_light
        result = typhon_light.run('def v(x):\n    print(x)\n    return x\n'
                                  'def f(a): return a\nf(v(1),a=v(2))', 1000000,
                                  DANGER_run_in_current_process=True)
        self.assertFalse(result.ok)
        self.assertEqual(result.error.kind, ErrorKind.TYPE)
        self.assertEqual(result.output, ['1\n', '2\n'])

    def test_binding(self):
        self.assertEqual(run('def f(a,b=2,c=3): return [a,b,c]\nf(c=9,a=1)'), [1,2,9])

    def test_definition_time(self):
        self.assertEqual(run('x=2\ndef f(a=x): return a\nx=5\nf()'), 2)

    def test_mutable_default_and_run_isolation(self):
        code='def f(a=[]):\n    a.append(1)\n    return len(a)\n[f(), f()]'
        self.assertEqual(run(code), [1,2])
        self.assertEqual(run(code), [1,2])

    def test_forward_explicit(self):
        self.assertEqual(run('x=f(b=3,a=2)\ndef f(a,b=9): return a+b\nx'), 5)

    def test_forward_default_not_ready(self):
        with self.assertRaises(TyphonError) as cm:
            run('f()\ndef f(a=1): return a')
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)

    def test_invalid_calls(self):
        for call in ('f()', 'f(1,2,3)', 'f(1,a=2)', 'f(x=1)'):
            with self.subTest(call=call), self.assertRaises(TyphonError) as cm:
                run('def f(a,b=2): return a+b\n'+call)
            self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_invalid_definition(self):
        for signature in ('a=1,b', 'a,a=2', 'a='):
            with self.subTest(signature=signature), self.assertRaises(TyphonError) as cm:
                run('def f('+signature+'): return 1')
            self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_evaluation_order(self):
        self.assertEqual(run('xs=[]\ndef v(x):\n    xs.append(x)\n    return x\ndef f(a,b=0): return 0\nf(v(1),b=v(2))\nxs'), [1,2])

    def test_nested_exec_defaults(self):
        self.assertEqual(run('def outer(x):\n    exec("def inner(a=x): return a")\nouter(7)\ninner()'), 7)

    def test_dict_keywords(self):
        self.assertEqual(run('d=dict({"a":1},a=2,b=3)\n[d["a"],d["b"],d.keys()]'), [2,3,['a','b']])
        self.assertEqual(run('dict(arrowstyle="-|>",color="red")["color"]'), 'red')
