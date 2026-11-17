# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Этап 2: флаги регулярок как члены модуля re (tre.I/tre.M/tre.S/tre.X) И рантайм-аргумент flags=,
который РЕАЛЬНО влияет на поиск (а не пустышка). Значения 1-в-1 с питоном; flags= комбинируется через |;
сверяем с настоящим Python re.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestFlagValues(unittest.TestCase):
    def test_values_match_python(self):
        self.assertEqual(run(r'tre.I'), re.I)
        self.assertEqual(run(r'tre.IGNORECASE'), re.IGNORECASE)
        self.assertEqual(run(r'tre.M'), re.M)
        self.assertEqual(run(r'tre.MULTILINE'), re.MULTILINE)
        self.assertEqual(run(r'tre.S'), re.S)
        self.assertEqual(run(r'tre.DOTALL'), re.DOTALL)
        self.assertEqual(run(r'tre.X'), re.X)
        self.assertEqual(run(r'tre.VERBOSE'), re.VERBOSE)

    def test_combine_with_or(self):
        self.assertEqual(run(r'tre.I | tre.M'), re.I | re.M)


class TestFlagsReallyWork(unittest.TestCase):
    def test_ignorecase_search(self):
        self.assertEqual(run(r'bool(tre.search("abc", "xxABCyy", flags=tre.I))'), True)
        self.assertEqual(run(r'bool(tre.search("abc", "xxABCyy"))'), False)   # без флага — мимо

    def test_ignorecase_differential(self):
        self.assertEqual(run(r'tre.findall("a", "aAaA", flags=tre.I)'),
                         re.findall("a", "aAaA", flags=re.I))
        self.assertEqual(run(r'tre.sub("a", "X", "aAaA", flags=tre.I)'),
                         re.sub("a", "X", "aAaA", flags=re.I))

    def test_dotall(self):
        self.assertEqual(run(r'bool(tre.search("a.b", "a\nb", flags=tre.S))'), True)
        self.assertEqual(run(r'bool(tre.search("a.b", "a\nb"))'), False)     # точка не ловит перевод строки

    def test_multiline(self):
        self.assertEqual(run(r'tre.findall("^x", "x\nx\nx", flags=tre.M)'),
                         re.findall("^x", "x\nx\nx", flags=re.M))

    def test_verbose(self):
        # в verbose пробелы в шаблоне игнорируются → "a b c" матчит "abc"
        self.assertEqual(run(r'bool(tre.search("a b c", "abc", flags=tre.X))'), True)
        self.assertEqual(run(r'bool(tre.search("a b c", "abc"))'), False)

    def test_flags_positional(self):
        # flags можно и позиционно (3-й аргумент search), как в питоне
        self.assertEqual(run(r'bool(tre.search("abc", "ABC", tre.I))'), True)

    def test_combined_flags_work(self):
        self.assertEqual(run(r'tre.findall("^a.b", "A\nB", flags=tre.I | tre.S | tre.M)'),
                         re.findall("^a.b", "A\nB", flags=re.I | re.S | re.M))

    def test_compile_with_flags(self):
        self.assertEqual(run(r'bool(tre.compile("abc", flags=tre.I).search("ABC"))'), True)

    def test_inline_and_runtime_combine(self):
        # инлайновый (?m) и рантайм re.I действуют вместе
        self.assertEqual(run(r'tre.findall("(?m)^a", "a\nA\na", flags=tre.I)'),
                         re.findall("(?m)^a", "a\nA\na", flags=re.I))


class TestAsciiFlag(unittest.TestCase):
    def test_digit_word_space(self):
        for pat, s in [(r"\d+", "1٢3"), (r"\w+", "café"), (r"\s", "a\u00a0b"), (r"\W", "Ω9")]:
            self.assertEqual(run(r'tre.findall("(?a)%s", "%s")' % (pat, s)),
                             re.findall("(?a)" + pat, s), (pat, s))

    def test_boundary_ascii(self):
        self.assertEqual(run(r'tre.findall("(?a)\\b\\w+\\b", "café déjà")'),
                         re.findall(r"(?a)\b\w+\b", "café déjà"))

    def test_ascii_ignorecase_no_kelvin(self):
        self.assertEqual(run('bool(tre.search("k", "\u212a", flags=tre.A | tre.I))'), False)
        self.assertEqual(run('bool(tre.search("a", "A", flags=tre.A | tre.I))'), True)

    def test_scoped_ascii(self):
        self.assertEqual(run(r'tre.findall("(?a:\\d)", "1٢3")'), re.findall(r"(?a:\d)", "1٢3"))

    def test_runtime_flag_value(self):
        self.assertEqual(run(r'tre.A'), re.A)
        self.assertEqual(run(r'tre.ASCII'), re.ASCII)


class TestFlagsErrors(unittest.TestCase):
    def _kind(self, src, kind):
        with self.assertRaises(TyphonError) as cm:
            run(src)
        self.assertEqual(cm.exception.kind, kind, "ожидался %s на %r" % (kind, src))

    def test_ascii_flag_now_works(self):
        # re.A (=256) теперь поддержан: \d под ASCII не ловит юникод-цифры
        self.assertEqual(run(r'tre.findall("\\d", "1٢3", flags=tre.A)'),
                         re.findall(r"\d", "1٢3", flags=re.A))
        self.assertEqual(run(r'bool(tre.search("\\d", "٢"))'), True)            # без флага — юникод-цифра ловится
        self.assertEqual(run(r'bool(tre.search("\\d", "٢", flags=tre.A))'), False)  # под ASCII — нет

    def test_unsupported_locale_flag(self):
        self._kind(r'tre.search("a", "a", flags=4)', ErrorKind.VALUE)   # re.L (locale) — не умеем

    def test_flags_must_be_int(self):
        self._kind(r'tre.search("a", "a", flags="i")', ErrorKind.TYPE)

    def test_negative_flag(self):
        self._kind(r'tre.search("a", "a", flags=-1)', ErrorKind.VALUE)


if __name__ == "__main__":
    unittest.main()
