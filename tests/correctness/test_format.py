# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""str.format / str.format_map (Фаза 2) — сверка с Python + ошибки + DoS + явные пределы.

Переиспользуют машинку f-строк (render.format_value/to_*), поэтому вывод 1:1 с f-строками."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9

_OK = [
    ("'{} + {} = {}'.format(1, 2, 3)", "{} + {} = {}".format(1, 2, 3)),
    ("'{0} {1} {0}'.format('a', 'b')", "{0} {1} {0}".format("a", "b")),
    ("'{x}/{y}'.format(x=1, y=2)", "{x}/{y}".format(x=1, y=2)),
    ("'{:.2f}'.format(3.14159)", "{:.2f}".format(3.14159)),
    ("'{:>6}'.format('hi')", "{:>6}".format("hi")),
    ("'{:<6}|'.format('hi')", "{:<6}|".format("hi")),
    ("'{:^7}'.format('hi')", "{:^7}".format("hi")),
    ("'{:05d}'.format(42)", "{:05d}".format(42)),
    ("'{:+d}'.format(42)", "{:+d}".format(42)),
    ("'{:x}'.format(255)", "{:x}".format(255)),
    ("'{:b}'.format(5)", "{:b}".format(5)),
    ("'{!r}'.format('a')", "{!r}".format("a")),
    ("'{!s}'.format(123)", "{!s}".format(123)),
    ("'{{literal}} {}'.format(9)", "{{literal}} {}".format(9)),
    ("'no fields'.format()", "no fields".format()),
    ("'{0}{0}{0}'.format('x')", "{0}{0}{0}".format("x")),
    ("'{}-{name}'.format(1, name='z')", "{}-{name}".format(1, name="z")),
    # вложенные указатели (любой глубины — ограничивает только серотонин):
    ("'{:{}}'.format('x', 5)", "{:{}}".format("x", 5)),
    ("'{0:>{1}}'.format('x', 5)", "{0:>{1}}".format("x", 5)),
    ("'{:.{}f}'.format(3.14159, 2)", "{:.{}f}".format(3.14159, 2)),
    ("'{0:{1}.{2}f}'.format(3.14159, 8, 2)", "{0:{1}.{2}f}".format(3.14159, 8, 2)),
    ("'{0:{1}}'.format(42, '+^10')", "{0:{1}}".format(42, "+^10")),
]

_OK_MAP = [
    ("'{a}-{b}'.format_map({'a': 1, 'b': 2})", "{a}-{b}".format_map({"a": 1, "b": 2})),
    ("'{k:.1f}'.format_map({'k': 2.5})", "{k:.1f}".format_map({"k": 2.5})),
]

_ERR = [
    ("'{} {}'.format(1)", ErrorKind.INDEX),         # мало позиционных
    ("'{2}'.format(1)", ErrorKind.INDEX),
    ("'{x}'.format()", ErrorKind.KEY),              # нет именованного
    ("'{0} {}'.format(1, 2)", ErrorKind.VALUE),     # смешение нумерации
    ("'{!q}'.format(1)", ErrorKind.TYPE),           # неизвестная конверсия
    ("'{'.format(1)", ErrorKind.VALUE),             # незакрытая скобка
    ("'}'.format(1)", ErrorKind.VALUE),             # одиночная }
]


class TestFormat(unittest.TestCase):
    def test_values(self):
        for src, exp in _OK + _OK_MAP:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp, "%s: %r != %r" % (src, r.value, exp))

    def test_errors(self):
        for src, kind in _ERR:
            with self.subTest(src):
                r = run(src, B)
                self.assertFalse(r.ok, "%s: неожиданно ок (%r)" % (src, r.value if r.ok else None))
                self.assertEqual(r.error.kind, kind, "%s: вид %s, ждали %s" % (src, r.error.kind, kind))

    def test_field_paths(self):
        # доступ по индексу/ключу в поле: {0[i]} / {name[key]}
        cases = [
            ("'{0[0]}'.format(p)", {"p": [10, 20]}, "10"),
            ("'{0[1]}'.format(p)", {"p": [10, 20]}, "20"),
            ("'{0[name]}'.format(p)", {"p": {"name": "Bob"}}, "Bob"),
            ("'{p[0]}+{p[1]}'.format(p=q)", {"q": [3, 4]}, "3+4"),
        ]
        for src, inp, exp in cases:
            with self.subTest(src):
                r = run(src, B, inputs=inp)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)

    def test_dunder_access_blocked(self):
        # питоновский футган {0.__class__...} у нас закрыт: member-read баннит служебные _-имена
        r = run("'{0.__class__}'.format(5)", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.VALUE)

    def test_format_map_needs_dict(self):
        r = run("'{a}'.format_map('not a dict')", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TYPE)


class TestFormatDoS(unittest.TestCase):
    def test_huge_width_burns(self):
        # ширина указателя огромна → format_value заряжает ∝ ширине → выгорание (как у f-строк)
        r = run("'{:>100000000}'.format('x')", 100000)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def _deep_template(self, depth):
        # валидная глубокая вложенность указателей: {0:{0:{0:...0...}}}
        t = "0"
        for _ in range(depth):
            t = "0:{" + t + "}"
        return "'{" + t + "}'.format(1)"

    def test_deep_nesting_burns_not_crashes(self):
        # экспоненциальный depth_cost выгорает раньше, чем кончается стек Python.
        # Проверяется и на БОЛЬШОМ запасе: чистый burnout, не RecursionError.
        for budget in (10 ** 7, 10 ** 9):
            with self.subTest(budget=budget):
                r = run(self._deep_template(400), budget)
                self.assertFalse(r.ok, "глубина 400 не должна проходить")
                self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_shallow_nesting_ok(self):
        # неглубокая вложенность (1 уровень) стоит копейки и проходит
        r = run("'{:{}}'.format('x', 3)", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, "{:{}}".format("x", 3))


if __name__ == "__main__":
    unittest.main()
