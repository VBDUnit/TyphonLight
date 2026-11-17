# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

r"""
Эскейп-таблица \<буква> — паритет с regex. Поддержаны: \h (гориз. пробел), \R (перенос: \r\n как одно
либо одиночный, атомарно), \m/\M (нач./кон. слова), \G (старт поиска), \K (сброс начала), hex \xNN,
unicode \uNNNN, имя \N{ИМЯ}, восьмеричные \NNN/\0NN. Здесь проверяются отказы: ошибка (как в regex) на
отвергаемых буквах (\c \e \k \q \H \V …), на \x{…}/\o{…}/\cA, на отложенных \X/\g/голом \N, а также
якоря/\R/\K/\m внутри [...].
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.errors import TyphonError

from tests.correctness._rehelp import compile_ours as _c, span, syntax


class TestHorizontalSpace(unittest.TestCase):
    def test_H_refused(self):
        syntax(self, r"\H")


class TestLinebreak(unittest.TestCase):
    def test_R_in_class_refused(self):
        syntax(self, r"[\R]")


class TestWordEdges(unittest.TestCase):
    def test_in_class_refused(self):
        syntax(self, r"[\m]")
        syntax(self, r"[\M]")


class TestSearchStart(unittest.TestCase):
    def test_in_class_refused(self):
        syntax(self, r"[\G]")


class TestKeep(unittest.TestCase):
    def test_in_class_refused(self):
        syntax(self, r"[\K]")


class TestHexOctUnicode(unittest.TestCase):
    def test_hex_needs_two_digits(self):
        syntax(self, r"\x4")
        syntax(self, r"\xZZ")

    def test_hex_brace_refused(self):
        syntax(self, r"\x{41}")

    def test_named_unknown_refused(self):
        syntax(self, r"\N{NOT A REAL NAME XYZ}")

class TestBackrefVsOctal(unittest.TestCase):
    def test_two_digit_backref_to_missing_group_refused(self):
        syntax(self, r"\12")                   # нет группы 12 → бэкреф-ошибка (как regex)
        syntax(self, r"\1")
        syntax(self, r"\8")


class TestRefusedLetters(unittest.TestCase):
    r"""Буквы, которые regex отвергает — мы тоже (паритет). И deferred \X/\g/голый \N."""

    def test_regex_rejected(self):
        for c in "ceijkloqyCEFHIJLOQTUVY":
            with self.subTest(c=c):
                syntax(self, "\\" + c)

    def test_deferred(self):
        syntax(self, r"\X")
        syntax(self, r"\g")
        syntax(self, r"\g<1>")
        syntax(self, r"\N")                    # голый \N (без {}) — отложен

    def test_co_refused(self):
        syntax(self, r"\cA")
        syntax(self, r"\o{101}")

if __name__ == "__main__":
    unittest.main()
