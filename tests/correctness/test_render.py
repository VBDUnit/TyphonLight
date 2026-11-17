# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность вывода числа в текст (подэтап 5.6.1).

Эталон — `str` / `format` настоящего Python В ТЕСТЕ (в библиотеку они не попадают). Наш ручной
вывод обязан совпасть с ними на корректных числах.
"""

import os
import sys
import unittest
from decimal import Decimal as PyD            # нативный Decimal — ТОЛЬКО оракул

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values.DANGER_render import (int_to_text, decimal_to_text, format_value,
                                        to_text, to_repr, to_ascii)
from typhon_light.values import DANGER_dictionary as ddict
from typhon_light.values.DANGER_decimal import Dec
from typhon_light.values.DANGER_parse_numbers import parse_decimal_text as _parse_dec
def Decimal(sv):                              # значение Typhon: наш Dec из строки
    return _parse_dec(Serotonin(10**12), str(sv))


def F():
    return Serotonin(10 ** 7)


class TestIntToText(unittest.TestCase):
    def test_base10_matches_python(self):
        for n in [0, 1, -1, 7, 9, 10, -10, 42, 255, 1000, -999999,
                  123456789, -123456789, 2 ** 64, -(2 ** 100), 10 ** 50]:
            self.assertEqual(int_to_text(F(), n), str(n), "base10 на %r" % n)

    def test_base16(self):
        for n in [0, 1, -1, 15, 16, 255, 4096, -255, 2 ** 64 - 1]:
            self.assertEqual(int_to_text(F(), n, 16), format(n, "x"), "base16 на %r" % n)

    def test_base8(self):
        for n in [0, 1, 8, 64, -8, 511]:
            self.assertEqual(int_to_text(F(), n, 8), format(n, "o"), "base8 на %r" % n)

    def test_base2(self):
        for n in [0, 1, 2, 5, 255, -5, 1024]:
            self.assertEqual(int_to_text(F(), n, 2), format(n, "b"), "base2 на %r" % n)

    def test_bad_base(self):
        with self.assertRaises(TyphonError) as cm:
            int_to_text(F(), 5, 37)
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_serotonin_runs_out_on_huge(self):
        with self.assertRaises(TyphonError) as cm:
            int_to_text(Serotonin(3), 10 ** 100)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestDecimalToText(unittest.TestCase):
    CASES = [
        "0", "-0", "1", "-1", "123", "-45.67", "1.5", "0.001", "100", "1.00",
        "12300", "0.00001", "0.0000001", "1E+5", "1E-7", "1.23E10", "123E-2",
        "9.999", "-0.5", "1000000", "0.1", "2.50", "10.0",
    ]

    def test_matches_python_str(self):
        for sv in self.CASES:
            d = Decimal(sv)                    # наш Dec
            self.assertEqual(decimal_to_text(F(), d), str(PyD(sv)), "Decimal %r" % sv)


class TestFormatSpec(unittest.TestCase):
    """Сверка format_value с Python format(): где Python отвергает — наш тоже обязан отвергнуть."""

    def _both(self, value, spec):
        try:
            expected = format(value, spec)
        except (ValueError, TypeError):
            with self.assertRaises(TyphonError, msg="%r спец %r: Python отверг, мы — нет" % (value, spec)):
                format_value(F(), value, spec)
            return
        self.assertEqual(format_value(F(), value, spec), expected, "%r спец %r" % (value, spec))

    def _both_dec(self, sval, spec):
        """Как _both, но оракул — нативный Decimal (наш Dec не имеет __format__).

        Язык ведёт себя как Python 3.13: группировку `_` у Decimal принимает. Python 3.11–3.12
        её отвергает, поэтому там такие указатели не сверяются с оракулом, а проверяются на
        то, что формат собирается."""
        if "_" in spec and sys.version_info < (3, 13) and not any(c in spec for c in "xXobn"):
            format_value(F(), Decimal(sval), spec)
            return
        try:
            expected = format(PyD(sval), spec)
        except (ValueError, TypeError):
            with self.assertRaises(TyphonError, msg="Dec %r спец %r: Python отверг, мы — нет" % (sval, spec)):
                format_value(F(), Decimal(sval), spec)
            return
        self.assertEqual(format_value(F(), Decimal(sval), spec), expected, "Dec %r спец %r" % (sval, spec))

    INT_SPECS = [
        "", "5", "10", "1", "05", "08", "010",
        "<5", ">5", "^5", "<10", ">10", "^10", "=10",
        "+", "-", " ", "+5", "-5", " 5", "+08", " 010",
        "*<10", "*>10", "*^10", "0=10", "x>6",
        "b", "o", "x", "X", "d",
        "#x", "#X", "#o", "#b", "#10x", "+#08x",
        ",", "_", "08", "+,", ",d", "10,", "+12,",
        "_x", "_o", "_b", "#_x",
        "8b", "+8x", "08b",
        ">05", "<05", "^05", "=05", "+05", "0", "00",
        "08,", "09,", "010,", "011,", "012,", "013,", "+012,", "=010,",
        ">08,", "<08,", "08_", "012_", "_b", "010_b", "08x", "010_x",
    ]
    INT_VALUES = [0, 5, -5, 1, -1, 42, 255, -255, 1234567, -1000, 16, 8, 2]

    def test_int(self):
        for v in self.INT_VALUES:
            for spec in self.INT_SPECS:
                self._both(v, spec)

    STR_SPECS = [
        "", "10", "3", "<10", ">10", "^10", "<3", ">3",
        ".3", ".0", "10.3", "<10.3", "^10.5",
        "*<10", "*>10", "*^11", "s", "10s", ">10s", ".2s",
        "05", "<05", ">05", "^05", "08", "0",
    ]
    STR_VALUES = ["", "a", "abc", "hello", "hello world", "x" * 20]

    def test_str(self):
        for v in self.STR_VALUES:
            for spec in self.STR_SPECS:
                self._both(v, spec)

    def test_rejects_bad_specs(self):
        # эти Python тоже отвергает — _both проверит зеркальность
        for v, spec in [(5, ".2"), (5, ".2d"), (5, "s"), ("a", "+10"), ("a", "=5"),
                        (5, ",x"), (5, "5.3"), (5, "q"), ("a", "d")]:
            self._both(v, spec)

    FLOAT_SPECS = [
        "", "f", "F", "e", "E", "g", "G", "%",
        ".0f", ".2f", ".5f", ".2e", ".3g", ".1%", ".0%",
        "+", "-", " ", "+.2f", " .2f", "-.2f",
        "10.2f", "<10.2f", ">10.2f", "^10.2f", "=10.2f", "012.2f", "+012.2f",
        ",", "_", ",.2f", "_.2f", ",.0f", "+,.2f", ",.2%",
        "012,.2f", "015,.2f", "+012,.2f", ">012,.2f", "020,.3f",
        "#.0f", "#g", "*^14.2f", "*>10.2e",
    ]
    FLOAT_VALUES = [0.0, -0.0, 1.5, -1.5, 3.14159, -3.14159, 1234.5, -1234.5,
                    1234567.89, -1234567.89, 0.001, 0.5, 100.0, 1e16, 123456789.0]

    def test_float(self):
        for v in self.FLOAT_VALUES:
            for spec in self.FLOAT_SPECS:
                self._both(v, spec)

    def test_float_inf_nan(self):
        for v in [float("inf"), float("-inf"), float("nan")]:
            for spec in ["", "f", "e", "g", "10.2f", ">10", "<10", "^10", "+", " "]:
                self._both(v, spec)

    DEC_SPECS = [
        "", "10", "<10", ">10", "^10", "+", "-", " ",
        ",", "010", "+,", "012,", "015,", ">012,", "*^12", "+010",
        # типы и точность (теперь поддержаны — сверяем с нативным Decimal)
        "f", "F", "e", "E", "g", "G", "%", "n",
        ".0f", ".2f", ".5f", ".0e", ".2e", ".3e", ".0g", ".1g", ".3g", ".6g",
        ".2%", ".0%", "#.0f", "#.3g", "#.0e",
        "+.2f", " .2f", "-.2f", "10.2f", "<10.2f", ">10.2f", "^10.2f", "=10.2f",
        "012.2f", "+012.2f", ",.2f", ",.0f", "+,.2f", ",.2%", "012,.2f", "+012,.2f",
        "*^14.2f", "*>10.2e", ".4e", ".10g",
        # то, что Python отвергает у Decimal — наш движок обязан тоже отвергнуть
        "_", "_.2f", ",n", "00", "008", "<08", "_x",
    ]
    DEC_VALUES = ["0", "1.5", "-1.5", "1234.5", "-1234.5", "1234567.89",
                  "0.001", "100", "-0", "12345678901234.5", "1E+2", "1E-7",
                  "9.999999", "0.00012345", "Infinity", "-Infinity", "NaN", "sNaN",
                  "0.00", "0E+5", "2.5", "9.5"]

    def test_decimal_plain(self):
        for sv in self.DEC_VALUES:
            for spec in self.DEC_SPECS:
                self._both_dec(sv, spec)

    def test_decimal_half_even_rounding(self):
        # округление к ЧЁТНОМУ в формате (сверка с нативным Decimal-оракулом)
        for sv in ["0.125", "0.135", "2.5", "3.5", "1.25", "1.35", "0.5", "1.5",
                   "9.995", "0.0625"]:
            for spec in [".0f", ".1f", ".2f", ".0e", ".2e", ".2g", ".3g"]:
                self._both_dec(sv, spec)


if __name__ == "__main__":
    unittest.main()


class TestValueToText(unittest.TestCase):
    """Вывод значения в текст (5.6.6): str/repr/ascii НАШИМ обходом — сверка с Python.
    Эталон — питоновские str/repr/ascii/format В ТЕСТЕ (в библиотеку не попадают)."""

    def _check(self, v, py):
        self.assertEqual(to_text(F(), v), str(py), "str %r" % (py,))
        self.assertEqual(to_repr(F(), v), repr(py), "repr %r" % (py,))
        self.assertEqual(to_ascii(F(), v), ascii(py), "ascii %r" % (py,))

    def test_scalars(self):
        for v in (None, True, False, 0, 42, -7):
            self._check(v, v)

    def test_strings(self):
        for s in ("hi", "a'b", 'a"b', "tab\tend", "line\nbreak", "кот", "back\\slash"):
            self._check(s, s)

    def test_lists_and_tuples(self):
        self._check([1, 2, "a"], [1, 2, "a"])
        self._check([], [])
        self._check((1,), (1,))
        self._check((1, 2), (1, 2))
        self._check([True, None, [1, 2]], [True, None, [1, 2]])

    def test_dict(self):
        d = ddict.new(F(), [("a", 1), ("b", [2, 3])])
        self.assertEqual(to_text(F(), d), str({"a": 1, "b": [2, 3]}))
        self.assertEqual(to_repr(F(), d), repr({"a": 1, "b": [2, 3]}))

    def test_format_value_bool_none_container(self):
        self.assertEqual(format_value(F(), True, ""), "True")
        self.assertEqual(format_value(F(), False, ""), "False")
        self.assertEqual(format_value(F(), True, "d"), "1")          # непустой указатель — как целое
        self.assertEqual(format_value(F(), None, ""), "None")
        with self.assertRaises(TyphonError):                        # непустой указатель на «ничего» — ошибка
            format_value(F(), None, ">6")
        self.assertEqual(format_value(F(), [1, 2], ""), "[1, 2]")
        self.assertEqual(format_value(F(), [1, 2], ">8"), "  [1, 2]")


class TestStrReprExact(unittest.TestCase):
    """repr()/ascii() строки точь-в-точь как CPython, включая непечатаемые символы (C1-управляющие,
    нулевой ширины, мягкий перенос, комбинирующие, разделители) и астральные кодовые точки. Эталон —
    настоящие repr()/ascii() Python В ТЕСТЕ. Маленькие корректные входы (по символу + короткие)."""

    _samples = [
        "hello", "a'b", 'a"b', "a'\"b",                    # выбор кавычки и её экранирование
        "back\\slash", "tab\tx", "nl\nx", "cr\rx",         # слеш, табуляция, перевод строки, возврат
        chr(0x00), chr(0x07), chr(0x1f), chr(0x7f),        # C0-управляющие + DEL
        chr(0x80), chr(0x85), chr(0x9f),                   # C1-управляющие (не-ASCII, непечатаемы)
        chr(0xa0), chr(0xad), chr(0x200b), chr(0x200d),    # nbsp, мягкий перенос, zwsp, ZWJ
        chr(0x2028), chr(0x0301),                          # разделитель строк, комбинирующий акцент
        "é", "Ω", "naïve", "кириллица", "中文",            # печатаемые не-ASCII — выводятся как есть
        chr(0x1f600), chr(0x10ffff), chr(0xffff),          # астральные и край BMP
        "mix é" + chr(0x80) + chr(0x200b) + "\t\"",        # смесь печатаемого и непечатаемого
    ]

    def test_repr_matches_python(self):
        for s in self._samples:
            self.assertEqual(to_repr(F(), s), repr(s), "repr расходится для входа %r" % (s,))

    def test_ascii_matches_python(self):
        for s in self._samples:
            self.assertEqual(to_ascii(F(), s), ascii(s), "ascii расходится для входа %r" % (s,))


if __name__ == "__main__":
    unittest.main()
