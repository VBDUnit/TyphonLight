# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты матчера-ВМ (слой 7): корректность совпадений по всем конструкциям, захваты, защита от пустого
цикла, списание серотонина.

Оракул для матчинга — стандартный модуль `re`: сверяем accept/reject. Серотонин проверяем МЕХАНИЗМОМ
(tariff на границах; рост цены откатов; BURNOUT на ЛИНЕЙНОМ откате `a*b` без `b` при крошечном
серотонине). Катастрофический бэктрекинг НЕ гоняем — он по построению сжигает серотонин квадратично, это
свойство модели, а не предмет прогона.
"""

import re
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import compile, search, match
from typhon_light.regex.vm import _tariff, _Matcher

B = 10 ** 7


def accepts(pattern, s, serotonin=B):
    prog = compile(Serotonin(serotonin), pattern)
    return search(Serotonin(serotonin), prog, s) is not None


def caps(pattern, s, serotonin=B):
    prog = compile(Serotonin(serotonin), pattern)
    r = search(Serotonin(serotonin), prog, s)
    return None if r is None else r[0]      # движок теперь отдаёт (захваты, lastindex)


class TestVMAgreesWithRe(unittest.TestCase):
    """Широкая сверка accept/reject со стандартным re по всем конструкциям движка."""

    CASES = [
        # литералы, альтернатива
        ("abc", "abc", True), ("abc", "abx", False), ("a|b|c", "c", True), ("a|b|c", "d", False),
        # кванторы: жадный/ленивый/счётчик
        ("a*", "aaa", True), ("a*b", "b", True), ("a+", "", False), ("a+", "aaa", True),
        ("ab?c", "ac", True), ("ab?c", "abc", True),
        ("a{2,3}", "a", False), ("a{2,3}", "aa", True), ("a{2,3}", "aaaa", True),
        ("a{3,}", "aaaa", True), ("a{3,}", "aa", False), ("a{3}", "aaa", True), ("a{3}", "aa", False),
        ("(ab){2,4}", "ababab", True), ("(ab){2,4}", "ab", False),
        # классы и сокращения
        ("[a-z]+", "hello", True), ("[a-z]+", "HELLO", False), ("[^0-9]+", "abc", True),
        (r"\d+", "123", True), (r"\d+", "12a", True), (r"^\d+$", "12a", False),
        (r"\w+", "ab_3", True), (r"\s", " ", True),
        # якоря и границы слова
        ("^abc$", "abc", True), ("^abc$", "abcd", False),
        (r"\bword\b", "a word here", True), (r"\bword\b", "wording", False),
        (r"\Bin\B", "things", True), (r"\Bin\B", "in", False),
        # бэкреференсы и захваты
        (r"(a)\1", "aa", True), (r"(a)\1", "ab", False), (r"(\w+)\s\1", "hi hi", True),
        (r"(\w+)\s\1", "hi ho", False),
        # группы, незахватные, вложенность
        ("(?:ab)+", "abab", True), ("(a|b)*c", "ababc", True), ("(a(b))c", "abc", True),
        # окружения
        ("(?=ab)a", "ab", True), ("(?=ab)a", "ac", False),
        ("(?!ab)a.", "ac", True), ("(?!ab)a.", "ab", False),
        ("(?<=ab)c", "abc", True), ("(?<=ab)c", "xbc", False),
        ("(?<!ab)c", "xbc", True), ("(?<!ab)c", "abc", False),
        # атомарные и притяжательные (a+ съедает всё, отдать назад нельзя)
        ("(?>a+)b", "aaab", True), ("(?>a+)ab", "aaab", False),
        ("a*+b", "aaab", True), ("a*+ab", "aaab", False),
        # условные группы (заякорено: иначе search нашёл бы подстроку 'x' без кавычек)
        (r'^(")?x(?(1)"|)$', '"x"', True), (r'^(")?x(?(1)"|)$', "x", True),
        (r'^(")?x(?(1)"|)$', '"x', False),
        # точка не матчит перевод строки
        ("a.c", "abc", True), ("a.c", "a\nc", False),
    ]

    def test_all(self):
        for pat, s, _ in self.CASES:
            with self.subTest(pattern=pat, text=s):
                self.assertEqual(accepts(pat, s), re.search(pat, s) is not None)

    def test_expected_table(self):
        # независимая сверка с заранее проставленным ожиданием (не только с re)
        for pat, s, want in self.CASES:
            with self.subTest(pattern=pat, text=s):
                self.assertEqual(accepts(pat, s), want)


class TestVMCaptures(unittest.TestCase):
    def test_group_spans(self):
        # (\d+)-(\d+) на "12-345": группа0=0..6, группа1=0..2, группа2=3..6
        c = caps(r"(\d+)-(\d+)", "12-345")
        self.assertEqual(c, [0, 6, 0, 2, 3, 6])

    def test_nested_groups(self):
        # (a(b)) на "ab": g0=0..2, g1=0..2, g2=1..2
        self.assertEqual(caps(r"(a(b))", "ab"), [0, 2, 0, 2, 1, 2])

    def test_optional_group_unset(self):
        # (a)?b на "b": группа 1 не участвовала → None,None
        c = caps(r"(a)?b", "b")
        self.assertEqual(c[2], None)
        self.assertEqual(c[3], None)

    def test_match_anchored_at_start(self):
        # match стартует только с 0: "bca" не совпадёт с "a", а search — да
        prog = compile(Serotonin(B), "a")
        self.assertIsNone(match(Serotonin(B), prog, "bca"))
        self.assertIsNotNone(search(Serotonin(B), prog, "bca"))


class TestVMEmptyLoop(unittest.TestCase):
    """Защита от пустого цикла: тело, матчащее пустоту, под `*`/`+`/`{n,}` не зацикливается."""

    def test_nullable_star(self):
        self.assertTrue(accepts("(a?)*b", "b"))
        self.assertTrue(accepts("(a?)*b", "aaab"))

    def test_nullable_inner_star(self):
        self.assertTrue(accepts("(a*)*b", "b"))
        self.assertTrue(accepts("(a*)*b", "aaab"))

    def test_nullable_plus(self):
        self.assertTrue(accepts("(a?)+b", "b"))

    def test_agrees_with_re(self):
        for pat, s in [("(a?)*b", "b"), ("(a*)*c", "aac"), ("(a?)+b", "aab")]:
            with self.subTest(pattern=pat, text=s):
                self.assertEqual(accepts(pat, s), re.search(pat, s) is not None)


class TestVMSerotoninModel(unittest.TestCase):
    """Списание серотонина матчером — проверяется механизмом, без катастрофических паттернов."""

    def test_tariff_boundaries(self):
        self.assertEqual(_tariff(1), 1)
        self.assertEqual(_tariff(100_000), 1)
        self.assertEqual(_tariff(100_001), 2)
        self.assertEqual(_tariff(500_000), 2)
        self.assertEqual(_tariff(500_001), 3)
        self.assertEqual(_tariff(1_000_001), 4)

    def _linear_backtrack_cost(self, n):
        # a*b на n штук 'a' без 'b': ровно n+1 откатов (линейно, безопасно). Вернуть (откаты, серотонин).
        prog = compile(Serotonin(B), "a*b")
        f = Serotonin(B)
        m = _Matcher(f, "a" * n)
        m.captures = [None, None]
        self.assertIsNone(m._exec(prog, 0))     # 'b' нет → не совпало
        return m.backtracks, B - f.remaining

    def test_backtracks_counted(self):
        bt, _ = self._linear_backtrack_cost(20)
        self.assertEqual(bt, 21)                # 20 отдач 'a' + финальный провал

    def test_backtrack_cost_superlinear(self):
        # надбавка на откатах квадратична: при учетверении длины цена растёт быстрее, чем вчетверо
        _, c200 = self._linear_backtrack_cost(200)
        _, c800 = self._linear_backtrack_cost(800)
        self.assertGreater(c800, 4 * c200)      # сверхлинейный рост цены откатов

    def test_out_of_serotonin_on_backtracking(self):
        # крошечный серотонин: даже линейный откат упирается в потолок → BURNOUT
        prog = compile(Serotonin(B), "a*b")
        f = Serotonin(40)
        m = _Matcher(f, "a" * 200)
        m.captures = [None, None]
        with self.assertRaises(TyphonError) as cm:
            m._exec(prog, 0)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_normal_match_well_within_serotonin(self):
        # обычное совпадение не должно бить по серотонину
        prog = compile(Serotonin(B), r"(\d{1,3}\.){3}\d{1,3}")
        f = Serotonin(B)
        m = _Matcher(f, "192.168.0.1")
        m.captures = [None] * 4
        self.assertIsNotNone(m._exec(prog, 0))
        self.assertLess(B - f.remaining, 10_000)


class TestVMLookbehindFixedWidth(unittest.TestCase):
    def test_variable_lookbehind_rejected(self):
        # как в re: lookbehind переменной ширины недопустим (ошибка на компиляции)
        with self.assertRaises(TyphonError) as cm:
            compile(Serotonin(B), "(?<=a+)b")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_fixed_lookbehind_ok(self):
        self.assertTrue(accepts("(?<=abc)d", "abcd"))
        self.assertTrue(accepts("(?<=a{3})d", "aaad"))


if __name__ == "__main__":
    unittest.main()
