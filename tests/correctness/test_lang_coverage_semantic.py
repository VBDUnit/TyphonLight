# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Адресное покрытие НЕсинтаксических возможностей Typhon (этап 4, завершение). Эти возможности детектор
не видит из исходника (они про РАНТАЙМ: стресс, типы Decimal, вид ошибки), поэтому покрыты явными
списками ≥10 кейсов каждая. Списки вынесены константами; реестр COVERS — для мета-теста Стадии 5.

  • err_* (7): Typhon отвергает с КОНКРЕТНЫМ видом ошибки (NAME/TYPE/ZERO_DIVISION/INDEX/KEY/VALUE).
  • serotonin_* (4): при малом серотонине — упор в BURNOUT, а не зависание (истина зашита).
  • num_decimal_arith / num_int_decimal_coerce: дифференциал с decimal Python (через str).
  • num_float_decimal_forbidden: float+Decimal запрещён (наш отказ, вид TYPE).
"""

import decimal
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.errors import ErrorKind
from tests.correctness._langhelp import raises_kind, serotonin_burnout_ty, run_ty


# ─────────────────────────── ошибки (точный вид) ───────────────────────────

ERR_UNDEFINED = ["nosuch", "foo + 1", "x = bar\nx", "1 + missing", "undefined_var",
                 "[unknown]", "len(nope)", "y = 1\ny + zzz", "absent * 2", "a\na"]
ERR_TYPE = ["1 + 'a'", "'a' + 1", "1 - 'b'", "[1] + 'x'", "None + 1", "True + 'x'",
            "{} + 1", "len(5)", "'a' + []", "1 + None"]
ERR_DIV_ZERO = ["1 / 0", "1 // 0", "5 % 0", "10 / 0", "0 / 0", "7 // 0", "3 % 0",
                "100 / 0", "x = 5\nx / 0", "(2 + 3) / 0"]
ERR_INDEX = ["[1, 2][5]", "[][0]", "[1][10]", "'ab'[5]", "(1, 2)[9]", "[1, 2, 3][-9]",
             "'x'[1]", "[1][1]", "(1,)[3]", "'abc'[100]"]
ERR_KEY = ["{'a': 1}['b']", "{}['x']", "{'k': 1}['m']", "{'a': 1, 'b': 2}['c']", "{1: 'a'}[2]",
           "{'x': 0}['y']", "{'p': 1}['q']", "{'one': 1}['two']", "{'a': 1}['z']", "{'k': 9}['j']"]
ERR_NO_ATTR = ["'abc'.foo", "(5).bar", "[1].nope", "{}.missing", "(1, 2).x", "True.y",
               "None.z", "(3.14).w", "[].zzz", "'s'.qux()"]
ERR_UNPACK = ["a, b = 1, 2, 3\na", "a, b, c = 1, 2\na", "a, b = [1, 2, 3]\na", "a, b, c = [1]\na",
              "x, y = (1, 2, 3)\nx", "p, q, r = 1, 2\np", "a, b = []\na", "m, n = [1, 2, 3, 4]\nm",
              "a, b, c = 1, 2\nb", "x, y = [1]\nx"]


class TestErrorKinds(unittest.TestCase):
    def _check(self, cases, kind):
        for src in cases:
            with self.subTest(src=src):
                raises_kind(self, src, kind)

    def test_undefined_name(self):   self._check(ERR_UNDEFINED, ErrorKind.NAME)
    def test_type_mismatch(self):    self._check(ERR_TYPE, ErrorKind.TYPE)
    def test_div_zero(self):         self._check(ERR_DIV_ZERO, ErrorKind.ZERO_DIVISION)
    def test_index_oob(self):        self._check(ERR_INDEX, ErrorKind.INDEX)
    def test_key_missing(self):      self._check(ERR_KEY, ErrorKind.KEY)
    def test_no_attr(self):          self._check(ERR_NO_ATTR, ErrorKind.TYPE)
    def test_unpack_mismatch(self):  self._check(ERR_UNPACK, ErrorKind.VALUE)


# ─────────────────────────── стресс ───────────────────────────

# (исходник, серотонин) — при серотонине упор в BURNOUT, не зависание.
SEROTONIN_OUT = [("while True:\n    x = 1", 3000), ("x = 0\nwhile True:\n    x = x + 1", 3000),
            ("while 1:\n    pass", 3000), ("while True:\n    y = [1, 2, 3]", 3000),
            ("while True:\n    z = 'a' + 'b'", 3000), ("n = 0\nwhile True:\n    n += 2", 3000),
            ("while True:\n    a = {1: 2}", 3000), ("while True:\n    1 + 1", 3000),
            ("while True:\n    s = len([1])", 3000), ("while (1 + 1):\n    pass", 3000)]
SEROTONIN_LOOP_LINEAR = [("s = 0\nfor x in range(%d):\n    s += x\ns" % n, 20000)
                    for n in [50000, 60000, 70000, 80000, 90000, 100000, 110000, 120000, 130000, 140000]]
SEROTONIN_POW = [("10 ** 100000", 5000), ("2 ** 500000", 5000), ("3 ** 200000", 5000), ("7 ** 150000", 5000),
            ("5 ** 300000", 5000), ("11 ** 100000", 5000), ("2 ** 1000000", 5000), ("9 ** 250000", 5000),
            ("4 ** 400000", 5000), ("6 ** 200000", 5000)]
SEROTONIN_DEPTH = [("(" * d + "1" + ")" * d, 3000) for d in [200, 250, 300, 400, 500]] + \
             [("[" * d + "1" + "]" * d, 3000) for d in [200, 300, 400, 500, 600]]


class TestSerotoninGuardsLang(unittest.TestCase):
    def _check(self, cases):
        for src, serotonin in cases:
            with self.subTest(src=src[:40], serotonin=serotonin):
                serotonin_burnout_ty(self, src, serotonin)

    def test_out(self):           self._check(SEROTONIN_OUT)
    def test_loop_linear(self):   self._check(SEROTONIN_LOOP_LINEAR)
    def test_pow_stress(self):    self._check(SEROTONIN_POW)
    def test_depth_nesting(self): self._check(SEROTONIN_DEPTH)


# ─────────────────────────── Decimal ───────────────────────────

DECIMAL_ARITH = ["Decimal('1.1') + Decimal('2.2')", "Decimal('1.5') * Decimal('2')",
                 "Decimal('10') / Decimal('4')", "Decimal('5') - Decimal('3')",
                 "Decimal('0.1') + Decimal('0.2')", "Decimal('100') / Decimal('8')",
                 "Decimal('1.1') + Decimal('2.2') + Decimal('3.3')", "Decimal('9.99') - Decimal('0.99')",
                 "Decimal('2.5') * Decimal('4')", "Decimal('7') / Decimal('2')"]
DECIMAL_COERCE = ["1 + Decimal('2')", "Decimal('2') + 3", "5 * Decimal('1.5')", "Decimal('10') - 4",
                  "2 * Decimal('3')", "Decimal('7') + 0", "Decimal('1.5') * 2", "10 - Decimal('3')",
                  "Decimal('100') / 4", "Decimal('9') + 1"]
FLOAT_FORBIDDEN = ["1.0 + Decimal('2')", "Decimal('1') + 2.5", "2.5 * Decimal('3')",
                   "Decimal('1.1') - 0.5", "Decimal('2') / 1.5", "0.1 + Decimal('0.2')",
                   "Decimal('5') + 1.0", "1.5 - Decimal('1')", "Decimal('3') * 2.0", "2.0 / Decimal('4')"]


class TestDecimalSemantics(unittest.TestCase):
    def _dec_diff(self, expr):
        self.assertEqual(run_ty("str(%s)" % expr), str(eval(expr, {"Decimal": decimal.Decimal})))

    def test_decimal_arith(self):
        for expr in DECIMAL_ARITH:
            with self.subTest(expr=expr):
                self._dec_diff(expr)

    def test_int_decimal_coerce(self):
        for expr in DECIMAL_COERCE:
            with self.subTest(expr=expr):
                self._dec_diff(expr)

    def test_float_decimal_forbidden(self):
        for expr in FLOAT_FORBIDDEN:
            with self.subTest(expr=expr):
                raises_kind(self, expr, ErrorKind.TYPE)


# Реестр покрытия для мета-теста Стадии 5: возможность → список кейсов (длина — перечислимый floor).
COVERS = {
    "err_undefined_name": ERR_UNDEFINED, "err_type_mismatch": ERR_TYPE, "err_div_zero": ERR_DIV_ZERO,
    "err_index_oob": ERR_INDEX, "err_key_missing": ERR_KEY, "err_no_attr": ERR_NO_ATTR,
    "err_unpack_mismatch": ERR_UNPACK,
    "serotonin_out": SEROTONIN_OUT, "serotonin_loop_linear": SEROTONIN_LOOP_LINEAR, "serotonin_pow_cost": SEROTONIN_POW,
    "serotonin_depth_nesting": SEROTONIN_DEPTH,
    "num_decimal_arith": DECIMAL_ARITH, "num_int_decimal_coerce": DECIMAL_COERCE,
    "num_float_decimal_forbidden": FLOAT_FORBIDDEN,
}


if __name__ == "__main__":
    unittest.main()
