# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Фича 1: \\p{…}/\\P{…} — общие категории Юникода (вариант A, чистый stdlib unicodedata.category).
Поддержаны однобуквенные семейства (L,M,N,P,S,Z,C) и двухбуквенные категории (Lu,Ll,Nd,Po,…),
короткая форма \\pX, отрицание \\P и \\p{^…}, применение и отдельно, и внутри [...]. Скрипты/блоки/
бинарные свойства (\\p{Greek}, \\p{Alphabetic}, \\p{IsGreek}) НЕ поддержаны → честный отказ.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE

F = lambda: Serotonin(10 ** 7)


def m(pat, s):
    tp = R._re_compile(F(), RE, pat)
    return R._do_search(F(), tp.program, tp.source, s)


def hit(pat, s):
    r = m(pat, s)
    return r is not None and r.caps[1] > r.caps[0]


class TestUnicodeCategorySingle(unittest.TestCase):
    def test_letter_family(self):
        for s in ["a", "A", "α", "я", "語", "ǅ"]:
            self.assertTrue(hit(r"\p{L}", s), s)
        for s in ["7", "!", " ", "_"]:
            self.assertFalse(hit(r"\p{L}", s), s)

    def test_uppercase(self):
        self.assertTrue(hit(r"\p{Lu}", "G"))
        self.assertFalse(hit(r"\p{Lu}", "g"))

    def test_lowercase(self):
        self.assertTrue(hit(r"\p{Ll}", "g"))
        self.assertFalse(hit(r"\p{Ll}", "G"))

    def test_titlecase(self):
        self.assertTrue(hit(r"\p{Lt}", "ǅ"))      # U+01C5 — титульная
        self.assertFalse(hit(r"\p{Lt}", "g"))

    def test_number_family_and_decimal(self):
        self.assertTrue(hit(r"\p{N}", "7"))
        self.assertTrue(hit(r"\p{Nd}", "7"))
        self.assertTrue(hit(r"\p{No}", "½"))      # U+00BD — дробь (No, не Nd)
        self.assertFalse(hit(r"\p{Nd}", "½"))

    def test_punctuation(self):
        self.assertTrue(hit(r"\p{P}", "!"))
        self.assertTrue(hit(r"\p{Po}", "!"))
        self.assertFalse(hit(r"\p{P}", "a"))

    def test_separator_space(self):
        self.assertTrue(hit(r"\p{Z}", " "))
        self.assertTrue(hit(r"\p{Zs}", " "))
        self.assertFalse(hit(r"\p{Z}", "a"))

    def test_symbol(self):
        self.assertTrue(hit(r"\p{S}", "€"))       # Sc — валютный символ
        self.assertTrue(hit(r"\p{Sc}", "€"))
        self.assertTrue(hit(r"\p{Sm}", "+"))      # Sm — математический

    def test_mark(self):
        self.assertTrue(hit(r"\p{M}", "\u0301"))  # комбинируемое ударение (Mn)
        self.assertTrue(hit(r"\p{Mn}", "\u0301"))

    def test_control(self):
        self.assertTrue(hit(r"\p{C}", "\x00"))    # Cc
        self.assertTrue(hit(r"\p{Cc}", "\t"))


class TestUnicodeNegationAndForms(unittest.TestCase):
    def test_capital_p_negation(self):
        self.assertTrue(hit(r"\P{L}", "7"))
        self.assertFalse(hit(r"\P{L}", "a"))

    def test_brace_caret_negation(self):
        self.assertTrue(hit(r"\p{^L}", "7"))
        self.assertFalse(hit(r"\p{^L}", "a"))

    def test_short_form(self):
        self.assertTrue(hit(r"\pL", "g"))
        self.assertTrue(hit(r"\pN", "5"))
        self.assertTrue(hit(r"\PL", "7"))         # короткое отрицание

    def test_quantified(self):
        r = m(r"\p{L}+", "abcñ7")
        self.assertEqual((r.caps[0], r.caps[1]), (0, 4))


class TestUnicodeInClass(unittest.TestCase):
    def test_prop_in_class_union(self):
        self.assertTrue(hit(r"[\p{L}\d]", "g"))
        self.assertTrue(hit(r"[\p{L}\d]", "5"))
        self.assertFalse(hit(r"[\p{L}\d]", "!"))

    def test_negated_class_with_prop(self):
        self.assertTrue(hit(r"[^\p{L}]", "7"))
        self.assertFalse(hit(r"[^\p{L}]", "a"))

    def test_prop_negation_inside_class(self):
        # \P{L} как пункт внутри класса
        self.assertTrue(hit(r"[\P{N}]", "a"))
        self.assertFalse(hit(r"[\P{N}]", "7"))

    def test_mixed_class(self):
        self.assertTrue(hit(r"[\p{Lu}_]", "X"))
        self.assertTrue(hit(r"[\p{Lu}_]", "_"))
        self.assertFalse(hit(r"[\p{Lu}_]", "x"))


class TestUnicodeUnsupportedRefused(unittest.TestCase):
    def test_scripts_blocks_binary_refused(self):
        for pat in [r"\p{Greek}", r"\p{Latin}", r"\p{Cyrillic}", r"\p{Alphabetic}",
                    r"\p{White_Space}", r"\p{IsGreek}", r"\p{Xyz}", r"\p{Zz}"]:
            with self.assertRaises(TyphonError, msg=pat):
                R._re_compile(F(), RE, pat)

    def test_unclosed_brace_refused(self):
        with self.assertRaises(TyphonError):
            R._re_compile(F(), RE, r"\p{L")


if __name__ == "__main__":
    unittest.main()
