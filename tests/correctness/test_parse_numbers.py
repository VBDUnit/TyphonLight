# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность ручного разбора строки в число (слой значений, parse_numbers).

Эталон (оракул) — питоновские int()/float() В ТЕСТЕ (в саму библиотеку они не попадают).
Проверяем на маленьких корректных входах, что наш ручной разбор даёт тот же результат,
а также что стресс списывается и кривой вход даёт чистую ошибку Typhon.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from decimal import Decimal

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values.DANGER_parse_numbers import (
    parse_int_digits, parse_float_text, parse_int_text, parse_decimal_text)


def F():
    return Serotonin(10 ** 7)


class TestParseInt(unittest.TestCase):
    def test_decimal_matches_python(self):
        for s in ["0", "7", "42", "100", "999999", "1000000000000000000000"]:
            self.assertEqual(parse_int_digits(F(), s, 10), int(s, 10))

    def test_hex_matches_python(self):
        for s in ["0", "ff", "FF", "deadbeef", "10", "7fffffffffffffff"]:
            self.assertEqual(parse_int_digits(F(), s, 16), int(s, 16))

    def test_octal_matches_python(self):
        for s in ["0", "17", "777", "12345670"]:
            self.assertEqual(parse_int_digits(F(), s, 8), int(s, 8))

    def test_binary_matches_python(self):
        for s in ["0", "1", "1010", "11111111"]:
            self.assertEqual(parse_int_digits(F(), s, 2), int(s, 2))

    def test_empty_is_zero(self):
        self.assertEqual(parse_int_digits(F(), "", 10), 0)

    def test_bad_digit_for_base(self):
        with self.assertRaises(TyphonError) as cm:
            parse_int_digits(F(), "12a", 10)
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_stresses_serotonin_until_exhausted(self):
        with self.assertRaises(TyphonError) as cm:
            parse_int_digits(Serotonin(1), "999999999999", 10)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestParseFloat(unittest.TestCase):
    def test_matches_python(self):
        for s in ["0.0", "3.14", "1.5", "2.0", "1e3", "1.5e-3", "0.1", "1234.5678"]:
            self.assertEqual(parse_float_text(F(), s), float(s))

    def test_overflow_to_inf(self):
        # очень большой показатель — Python даёт inf, без ошибки; мы возвращаем то же
        self.assertEqual(parse_float_text(F(), "1e400"), float("1e400"))

    def test_bad_text(self):
        with self.assertRaises(TyphonError) as cm:
            parse_float_text(F(), "1.2.3")
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_stresses_serotonin(self):
        with self.assertRaises(TyphonError) as cm:
            parse_float_text(Serotonin(1), "3.14159")
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def _both(self, s):
        """Рантайм float(s) идёт через ту же функцию; где float() отвергает — наша обязана тоже."""
        try:
            expected = float(s)
        except (ValueError, OverflowError):
            with self.assertRaises(TyphonError, msg="float(%r): Python отверг, мы — нет" % s):
                parse_float_text(F(), s)
            return
        got = parse_float_text(F(), s)
        if expected != expected:                # nan != nan
            self.assertTrue(got != got, "%r должно быть nan" % s)
        else:
            self.assertEqual(got, expected, "%r" % s)

    def test_runtime_inputs_match_python(self):
        # формы, которых НЕТ у дробных литералов лексера, но допустимы у рантайм-float():
        cases = [
            "inf", "-inf", "+inf", "Infinity", "INF", "-Infinity",
            "nan", "-nan", "NaN",
            "  1.5  ", "\t-2.5\n", "+1.5", "-1.5", "-0.0",
            "1_000.5", "1_000", "3.141_592", "1e10", "1E-10", "1_0e2",
            ".5", "5.", "0", "1234567.89", "1e400", "0.000001",
            # отвергаемые (float() тоже отвергает):
            "1__0.5", "_1.5", "1.5_", "1.2.3", "", "  ", "abc",
            "1e", "1e+", "++1", "1 2", "0x1.8p3", "inf inity",
        ]
        for s in cases:
            self._both(s)


class TestParseIntText(unittest.TestCase):
    """Сверка parse_int_text с питоновским int(s, base): где int() отвергает — наш тоже обязан."""

    def _both(self, s, base):
        try:
            expected = int(s, base)
        except ValueError:
            with self.assertRaises(TyphonError, msg="int(%r,%d): Python отверг, мы — нет" % (s, base)):
                parse_int_text(F(), s, base)
            return
        self.assertEqual(parse_int_text(F(), s, base), expected, "%r база %d" % (s, base))

    CASES = [
        ("0", 10), ("42", 10), ("-42", 10), ("+42", 10), ("1_000", 10), ("1_000_000", 10),
        ("  42  ", 10), ("\t-7\n", 10), ("007", 10), ("-0", 10),
        ("ff", 16), ("0xff", 16), ("0XFF", 16), ("0x_ff", 16), ("+0x10", 16), ("-0xA", 16),
        ("1010", 2), ("0b1010", 2), ("-0b11", 2), ("0o17", 8), ("0O17", 8),
        ("z", 36), ("ZZ", 36), ("10", 36),
        ("0x1f", 0), ("0o17", 0), ("0b101", 0), ("42", 0), ("0", 0), ("00", 0), ("-0x10", 0),
        # отвергаемые (int() тоже отвергает):
        ("1__0", 10), ("_1", 10), ("1_", 10), ("0x", 16), ("", 10), ("  ", 10),
        ("0x10", 10), ("010", 0), ("12", 2), ("8", 8), ("abc", 10), ("+-1", 10), ("0x_", 16),
    ]

    def test_matches_python(self):
        for s, base in self.CASES:
            self._both(s, base)

    def test_bad_base(self):
        for base in (1, 37, -2):
            with self.assertRaises(TyphonError):
                parse_int_text(F(), "10", base)

    def test_huge_dies_on_serotonin(self):
        with self.assertRaises(TyphonError) as cm:
            parse_int_text(Serotonin(50), "1" * 100000, 10)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestParseDecimalText(unittest.TestCase):
    """Сверка parse_decimal_text с Decimal(s): совпадать должны и значение, и представление."""

    def _both(self, s):
        try:
            expected = Decimal(s)
        except Exception:
            with self.assertRaises(TyphonError, msg="Decimal(%r): Python отверг, мы — нет" % s):
                parse_decimal_text(F(), s)
            return
        got = parse_decimal_text(F(), s)
        # сравниваем представление (as_tuple) — значит совпадают и значение, и значимые нули
        self.assertEqual(got.as_tuple(), expected.as_tuple(), "%r" % s)

    CASES = [
        "0", "0.0", "0.000", "00", "000", "100", "1.50", "0.001", "00.5", "123.45",
        ".5", "5.", "+1.5", "-1.5", "12300", "1.5e3", "1.5E3", "-1.5E-2", "1E10", "1e-10",
        "1_000", "1.5_0", "  1.5  ", "-0", "0.00", "999999999999999999.000000001",
        "inf", "-inf", "Infinity", "nan", "+0.0",
        # отвергаемые:
        "", "  ", "1.2.3", "1e", "1e+", "abc", "1.5x", "++1", "1e1.5",
    ]

    def test_matches_python(self):
        for s in self.CASES:
            self._both(s)

    def test_nan_representation(self):
        # nan != nan, поэтому сверяем по представлению (as_tuple)
        self.assertEqual(parse_decimal_text(F(), "nan").as_tuple(), Decimal("nan").as_tuple())

    def test_huge_dies_on_serotonin(self):
        with self.assertRaises(TyphonError) as cm:
            parse_decimal_text(Serotonin(50), "1" * 100000 + ".5")
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
