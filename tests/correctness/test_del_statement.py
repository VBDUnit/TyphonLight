# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Оператор `del` — по образцу TyphonHeavy 0.10.0 (ТЗ_del_Light).

Значения каждой формы сверяются с настоящим Python; тексты ошибок — питоновские, кроме
общих с Heavy (`… doesn't support item deletion`, отказ про внешнюю переменную) и наших
текстов чтения (`index out of range`, `key not found`)."""

import unittest

from typhon_light.errors import ErrorKind
from typhon_light.evaluator import __run_internal as run_proc
from typhon_light import analyze as _публичный_analyze

ЗАПАС = 10_000_000


def _ty(исходник, запас=ЗАПАС):
    return run_proc(исходник, запас)


def _py(исходник):
    пространство = {}
    exec(исходник, пространство)
    return пространство["результат"]


class ЗначенияКакВPython(unittest.TestCase):

    СЛУЧАИ = [
        "a = [1, 2, 3, 4, 5]\ndel a[1]\ndel a[-1]\nрезультат = a",
        "a = list(range(10))\ndel a[::2]\nрезультат = a",
        "a = list(range(10))\ndel a[::-3]\nрезультат = a",
        "a = list(range(10))\ndel a[2:5], a[0]\nрезультат = a",
        "a = list(range(10))\ndel a[5:2]\nрезультат = a",
        "a = list(range(10))\ndel a[-100:100]\nрезультат = a",
        "d = {'a': 1, 'b': 2, 'c': 3}\ndel d['b']\nрезультат = d",
        "d = {(1, 2): 'x', 3: 'y'}\ndel d[(1, 2)]\nрезультат = d",
        "x = 1\ny = 2\nz = 3\ndel x, y\nрезультат = z",
        "a = [1, 2, 3]\ndel (a[0], [a[0]])\nрезультат = a",
        "a = [1, 2, 3]\ndel a[1],\nрезультат = a",
        "x = 5\ndef f():\n    global x\n    del x\nf()\nрезультат = 'x' in [k for k in ['y']]",
        "a = [[1, 2], [3, 4]]\ndel a[0][1], a[1]\nрезультат = a",
        "a = list(range(5))\nfor i in range(3):\n    del a[0]\nрезультат = a",
    ]

    def test_values_match_python(self):
        for исходник in self.СЛУЧАИ:
            with self.subTest(исходник=исходник):
                r = _ty(исходник + "\nрезультат")
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, _py(исходник))

    def test_deleted_name_is_gone(self):
        r = _ty("x = 1\ndel x\nx")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertEqual(r.error.message, "line 3: name 'x' is not defined")

    def test_inside_exec(self):
        r = _ty("a = [1, 2]\nexec('del a[0]')\na")
        self.assertEqual(r.value, [2])


class Локальность(unittest.TestCase):
    """`del x` делает `x` локальной, как присваивание."""

    def test_deleted_parameter_does_not_read_outer(self):
        r = _ty("def f(x):\n    del x\n    return x\nx = 9\nf(1)")
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("cannot access local variable 'x'", r.error.message)

    def test_deleted_local_does_not_read_outer(self):
        r = _ty("x = 5\ndef f():\n    x = 1\n    del x\n    return x\nf()")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("cannot access local variable 'x'", r.error.message)

    def test_outer_without_global_is_explained(self):
        r = _ty("x = 5\ndef f():\n    del x\nf()")
        self.assertEqual(r.error.message,
                         "line 3: local variable 'x' referenced before assignment; "
                         "declare 'global x' to delete the outer one")

    def test_outer_stays_after_local_delete(self):
        r = _ty("x = 5\ndef f():\n    x = 1\n    del x\nf()\nx")
        self.assertEqual(r.value, 5)

    def test_analyze_sees_delete(self):
        r = _публичный_analyze("def f():\n    y = 1\n    del y\ndel z", 10 ** 6,
                               DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error)
        # `del z` читает z (как `z += 1`) и пишет его; локальная `y` наружу не просится
        self.assertIn("z", r.reads)
        self.assertNotIn("y", r.free)
        self.assertNotIn("y", r.reads)


class ТекстыОшибок(unittest.TestCase):

    РАЗБОР = [("del 1", "cannot delete literal"), ("del 'x'", "cannot delete literal"),
              ("del f()", "cannot delete function call"), ("del *a", "cannot delete starred"),
("del a + b", "cannot delete expression"),
              ("del -a", "cannot delete expression"), ("del None", "cannot delete None")]

    def test_parse_errors_as_python(self):
        for исходник, текст in self.РАЗБОР:
            with self.subTest(исходник=исходник):
                with self.assertRaises(SyntaxError) as cm:
                    compile(исходник, "<t>", "exec")
                self.assertEqual(cm.exception.msg, текст)
                r = _ty(исходник)
                self.assertEqual(r.error.kind, ErrorKind.SYNTAX)
                self.assertEqual(r.error.message, "line 1: " + текст)

    ИСПОЛНЕНИЕ = [
        ("t = (1, 2)\ndel t[0]", ErrorKind.TYPE, "'tuple' object doesn't support item deletion"),
        ("s = 'ab'\ndel s[0]", ErrorKind.TYPE, "'str' object doesn't support item deletion"),
        ("s = {1}\ndel s[0]", ErrorKind.TYPE, "'set' object doesn't support item deletion"),
        ("a = (1, 2)\ndel a[0:1]", ErrorKind.TYPE, "'tuple' object doesn't support item deletion"),
        ("a = [1]\ndel a[5]", ErrorKind.INDEX, "index out of range"),
        ("d = {}\ndel d['k']", ErrorKind.KEY, "key not found"),
        ("d = {}\ndel d[[1]]", ErrorKind.TYPE, "unhashable type: 'list'"),
        ("a = [1, 2]\ndel a[::0]", ErrorKind.VALUE, "slice step cannot be zero"),
        ("a = [1, 2]\ndel a['x':]", ErrorKind.TYPE, "slice indices must be integers or None, not 'str'"),
        ("s = 'abc'\ndel s.upper", ErrorKind.TYPE, "'str' object attribute 'upper' is read-only"),
        ("l = []\ndel l.foo", ErrorKind.TYPE, "'list' object has no attribute 'foo'"),
        ("del zz", ErrorKind.NAME, "name 'zz' is not defined"),
    ]

    def test_runtime_errors(self):
        for исходник, вид, текст in self.ИСПОЛНЕНИЕ:
            with self.subTest(исходник=исходник):
                r = _ty(исходник)
                self.assertEqual(r.error.kind, вид)
                self.assertTrue(r.error.message.endswith(текст), r.error.message)

    def test_del_as_plain_name_still_works(self):
        self.assertEqual(_ty("del = 7\ndel").value, 7)


class Цена(unittest.TestCase):

    def test_floor_per_target(self):
        база = ЗАПАС - _ty("x = 1\ny = 2\nz = 3\n0").serotonin_remaining
        одна = ЗАПАС - _ty("x = 1\ny = 2\nz = 3\ndel x\n0").serotonin_remaining
        три = ЗАПАС - _ty("x = 1\ny = 2\nz = 3\ndel x, y, z\n0").serotonin_remaining
        self.assertGreaterEqual(одна - база, 10)
        self.assertGreaterEqual(три - одна, 20)

    def test_draining_from_the_front_burns(self):
        r = _ty("a = [0] * 1000000\nwhile a:\n    del a[0]\n0", 1_000_000_000)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_slice_pays_for_tail(self):
        n = 100_000
        база = 10 ** 9 - _ty("a = [0] * %d\n0" % n, 10 ** 9).serotonin_remaining
        с_начала = 10 ** 9 - _ty("a = [0] * %d\ndel a[0:2]\n0" % n, 10 ** 9).serotonin_remaining
        с_конца = 10 ** 9 - _ty("a = [0] * %d\ndel a[-2:]\n0" % n, 10 ** 9).serotonin_remaining
        self.assertGreaterEqual(с_начала - база, n - 2)
        self.assertLess(с_конца - база, 1000)


if __name__ == "__main__":
    unittest.main()
