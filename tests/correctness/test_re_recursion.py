# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Фича 2: синтаксис рекурсии — (?R)/(?0) (весь паттерн), (?1)/(?2) (группа по номеру), (?&имя)/(?P>имя)
(группа по имени). Парсер рождает узлы Call; механика — уже внесённая база (CALL + реестр + снимок/
восстановление + стресс за глубину). Плюс фикс scoped-флагов (подпрограмма группы компилируется с флагами
МЕСТА ОПРЕДЕЛЕНИЯ). Левая/пустая рекурсия выгорает по серотонину (эталон regex там сам виснет/крашится —
наш BURNOUT это graceful-эквивалент).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE

F = lambda b=10 ** 7: Serotonin(b)


def search(pat, s):
    tp = R._re_compile(F(), RE, pat)
    return R._do_search(F(), tp.program, tp.source, s)


def span(pat, s):
    r = search(pat, s)
    return None if r is None else (r.caps[0], r.caps[1])


def mspan(pat, s):
    tp = R._re_compile(F(), RE, pat)
    r = R._do_match(F(), tp.program, tp.source, s)        # заякорен в 0 (вся строка/префикс)
    return None if r is None else (r.caps[0], r.caps[1])


class TestRecursionWhole(unittest.TestCase):
    def test_R_self_recursion(self):
        self.assertEqual(span(r"a(?R)?", "aaa"), (0, 3))
        self.assertEqual(span(r"a(?R)?", "a"), (0, 1))

    def test_0_equals_whole(self):
        self.assertEqual(span(r"a(?0)?", "aaa"), (0, 3))   # (?0) — синоним (?R)

    def test_balanced_parens(self):
        for s, exp in [("()", (0, 2)), ("(())", (0, 4)), ("(a(b)(c))", (0, 9))]:
            self.assertEqual(mspan(r"\((?:[^()]|(?R))*\)", s), exp, s)
        self.assertIsNone(mspan(r"\((?:[^()]|(?R))*\)", "(a(b)c"))   # внешняя не закрыта (заякорено)

    def test_balanced_angles(self):
        self.assertEqual(mspan(r"<(?:[^<>]|(?R))*>", "<a<b>c>"), (0, 7))

    def test_palindrome(self):
        self.assertEqual(mspan(r"(.)(?R)?\1", "abccba"), (0, 6))
        self.assertIsNone(mspan(r"(.)(?R)?\1", "abccbb"))            # не палиндром с позиции 0


class TestRecursionByNumber(unittest.TestCase):
    def test_call_group_1(self):
        self.assertEqual(span(r"(\w)(?1)?", "ab"), (0, 2))
        self.assertEqual(span(r"(\w)(?1)?", "a"), (0, 1))

    def test_call_group_2(self):
        self.assertEqual(span(r"(x)(\d)(?2)?", "x12"), (0, 3))

    def test_call_nonoptional(self):
        self.assertEqual(span(r"(\d)(?1)", "12"), (0, 2))
        self.assertIsNone(span(r"(\d)(?1)", "1a"))

    def test_forward_number_ref(self):
        # (?2) до того, как группа 2 встретилась inline — допустимо (резолв на компиляции)
        self.assertEqual(span(r"(?2)?(x)(\d)", "x1"), (0, 2))


class TestRecursionByName(unittest.TestCase):
    def test_amp_name(self):
        self.assertEqual(span(r"(?P<x>\w)(?&x)?", "ab"), (0, 2))

    def test_P_gt_name(self):
        self.assertEqual(span(r"(?P<x>\w)(?P>x)?", "ab"), (0, 2))

    def test_name_recursion_balanced(self):
        self.assertEqual(span(r"(?P<p>\((?:[^()]|(?&p))*\))", "(a(b)c)"), (0, 7))

    def test_unknown_name_refused(self):
        with self.assertRaises(TyphonError):
            R._re_compile(F(), RE, r"(?&nope)x")


class TestRecursionCapturesAndFlags(unittest.TestCase):
    def test_captures_local(self):
        r = search(r"(\w)(?1)?", "ab")
        self.assertEqual(r.caps[2:4], [0, 1])             # группа 1 = "a" (местная, восстановлена)

    def test_scoped_flag_inherited_by_call(self):
        # группа 1 в (?i:…), позвана снаружи → остаётся регистронезависимой (как regex)
        self.assertEqual(span(r"(?i:(a))b(?1)", "abA"), (0, 3))
        self.assertEqual(span(r"(?i:(a))b(?1)", "aba"), (0, 3))

    def test_no_flag_leak_without_scope(self):
        # без (?i:…) вызов группы регистрозависим
        self.assertIsNone(span(r"(a)b(?1)", "abA"))
        self.assertEqual(span(r"(a)b(?1)", "aba"), (0, 3))


class TestRecursionSafety(unittest.TestCase):
    def test_left_recursion_dies_by_serotonin(self):
        # (a|(?R)) на «b»: левая рекурсия, regex сам виснет — у нас graceful BURNOUT
        with self.assertRaises(TyphonError) as cm:
            tp = R._re_compile(F(200000), RE, r"(a|(?R))")
            R._do_match(F(200000), tp.program, tp.source, "b")
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_nonexistent_group_refused(self):
        with self.assertRaises(TyphonError):
            R._re_compile(F(), RE, r"(?5)x")               # группы 5 нет


if __name__ == "__main__":
    unittest.main()
