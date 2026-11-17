# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""str.maketrans (статик) + str.translate (инстанс) — пара. Сверка с Python + ошибки + DoS.

Словарь-результат maketrans сравниваем в языке (== над словарями)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9


class TestMaketrans(unittest.TestCase):
    def test_values(self):
        oks = [
            "str.maketrans('abc', 'xyz') == {97: 120, 98: 121, 99: 122}",
            "str.maketrans('ab', 'xy', 'c') == {97: 120, 98: 121, 99: None}",
            "str.maketrans({97: 'X', 98: None}) == {97: 'X', 98: None}",
            "str.maketrans({'a': 'X', 98: 'YY'}) == {97: 'X', 98: 'YY'}",
        ]
        for src in oks:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertIs(r.value, True, "%s -> %r" % (src, r.value))

    def test_errors(self):
        self.assertEqual(run("str.maketrans('ab', 'xyz')", B).error.kind, ErrorKind.VALUE)  # разная длина
        self.assertEqual(run("str.maketrans('a')", B).error.kind, ErrorKind.TYPE)           # 1 арг не словарь
        self.assertEqual(run("str.maketrans({'ab': 'x'})", B).error.kind, ErrorKind.VALUE)  # ключ не 1 символ


class TestTranslate(unittest.TestCase):
    def test_values(self):
        cases = [
            ("s.translate(str.maketrans('abc', 'xyz'))", "abcdef", "abcdef".translate(str.maketrans("abc", "xyz"))),
            ("s.translate({108: None})", "hello", "hello".translate({108: None})),
            ("s.translate({97: 'XX'})", "abc", "abc".translate({97: "XX"})),
            ("s.translate({})", "abc", "abc".translate({})),
        ]
        for src, recv, exp in cases:
            with self.subTest("%s | %r" % (src, recv)):
                r = run(src, B, inputs={"s": recv})
                self.assertTrue(r.ok, "%s(%r): %s" % (src, recv, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)

    def test_errors(self):
        self.assertEqual(run("s.translate('nope')", B, inputs={"s": "abc"}).error.kind, ErrorKind.TYPE)
        # значение таблицы не int/str/None → TYPE
        self.assertEqual(run("s.translate({97: [1]})", B, inputs={"s": "abc"}).error.kind, ErrorKind.TYPE)


class TestTranslateDoS(unittest.TestCase):
    def test_huge_replacement_burns(self):
        # таблица с гигантской заменой раздула бы результат → заряд ∝ длине×замене → выгорание
        src = "s.translate({97: big})"
        r = run(src, 100000, inputs={"s": "aaaa", "big": "x" * 10_000_000})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
