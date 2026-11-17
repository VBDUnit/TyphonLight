# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Паритет escape-последовательностей с Python: восьмеричные \\ooo (1–3 цифры) и именованные \\N{ИМЯ}.

Проверяем в обычных строках И f-строках (литеральные куски), сырые строки не затрагиваем. Значения
сверены с настоящим Python."""

import unicodedata
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


BULLET = unicodedata.lookup("BULLET")   # «•»


class TestOctalEscapes(unittest.TestCase):

    def test_octal_plain(self):
        self.assertEqual(run(r'"\101"'), "A")
        self.assertEqual(run(r'"\12"'), "\n")
        self.assertEqual(run(r'"\0"'), "\x00")
        self.assertEqual(run(r'"\00"'), "\x00")
        self.assertEqual(run(r'"\000"'), "\x00")
        self.assertEqual(run(r'"\777"'), chr(0o777))            # 511 — допустимо в строке
        self.assertEqual(run(r'"\1234"'), chr(0o123) + "4")     # максимум 3 цифры: \123='S', потом '4'

    def test_octal_fstring(self):
        self.assertEqual(run(r'f"\101"'), "A")
        self.assertEqual(run(r'f"x\12y"'), "x\ny")

    def test_octal_raw_untouched(self):
        self.assertEqual(run(r'r"\101"'), "\\101")
        self.assertEqual(run(r'rf"\101"'), "\\101")


class TestNamedEscapes(unittest.TestCase):

    def test_named_plain(self):
        self.assertEqual(run(r'"\N{BULLET}"'), BULLET)
        self.assertEqual(run(r'"a\N{BULLET}b"'), "a" + BULLET + "b")

    def test_named_fstring(self):
        self.assertEqual(run(r'f"\N{BULLET}"'), BULLET)
        # \N{ИМЯ} рядом с настоящим полем подстановки: скобки escape'а не путаются с полем
        self.assertEqual(run(r'f"\N{BULLET}{1 + 1}"'), BULLET + "2")

    def test_named_raw_is_literal(self):
        self.assertEqual(run(r'r"\N{BULLET}"'), "\\N{BULLET}")

    def test_bad_name_errors(self):
        with self.assertRaises(TyphonError) as cm:
            run(r'"\N{СОВЕРШЕННО НЕСУЩЕСТВУЮЩЕЕ ИМЯ}"')
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_unclosed_named_errors(self):
        with self.assertRaises(TyphonError) as cm:
            run(r'"\N{BULLET"')
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)


if __name__ == "__main__":
    unittest.main()
