# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Числовые методы (int/float), Decimal-методы (питоновские имена) и dict.popitem — сверка с Python.

int/float-приёмник подаём входом `n`/`x`; Decimal минтим в языке через Decimal('...')."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9


class TestIntMethods(unittest.TestCase):
    def test_values(self):
        cases = [
            ("n.bit_length()", 255, (255).bit_length()),
            ("n.bit_length()", 0, (0).bit_length()),
            ("n.bit_length()", -1024, (-1024).bit_length()),
            ("n.as_integer_ratio()", 255, (255).as_integer_ratio()),
            ("n.as_integer_ratio()", -7, (-7).as_integer_ratio()),
        ]
        for src, n, exp in cases:
            with self.subTest("%s | %d" % (src, n)):
                r = run(src, B, inputs={"n": n})
                self.assertTrue(r.ok, "%s(%d): %s" % (src, n, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)


class TestFloatMethods(unittest.TestCase):
    def test_values(self):
        cases = [
            ("x.is_integer()", 2.0, (2.0).is_integer()),
            ("x.is_integer()", 2.5, (2.5).is_integer()),
            ("x.hex()", 2.5, (2.5).hex()),
            ("x.hex()", 0.1, (0.1).hex()),
            ("x.as_integer_ratio()", 0.5, (0.5).as_integer_ratio()),
            ("x.as_integer_ratio()", 0.25, (0.25).as_integer_ratio()),
        ]
        for src, x, exp in cases:
            with self.subTest("%s | %r" % (src, x)):
                r = run(src, B, inputs={"x": x})
                self.assertTrue(r.ok, "%s(%r): %s" % (src, x, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)

    def test_as_integer_ratio_inf_errors(self):
        r = run("x.as_integer_ratio()", B, inputs={"x": float("inf")})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.VALUE)


class TestDecimalMethods(unittest.TestCase):
    """Имена ровно питоновские: is_infinite (не is_inf!). Огромный КОНЕЧНЫЙ Dec — финитен (не inf)."""

    def test_values(self):
        cases = [
            ("Decimal('nan').is_nan()", True), ("Decimal('1.5').is_nan()", False),
            ("Decimal('Infinity').is_infinite()", True), ("Decimal('1.5').is_infinite()", False),
            ("Decimal('1.5').is_finite()", True), ("Decimal('Infinity').is_finite()", False),
            ("Decimal('nan').is_finite()", False),
            ("Decimal('0').is_zero()", True), ("Decimal('1.5').is_zero()", False),
            ("Decimal('-1.5').is_signed()", True), ("Decimal('1.5').is_signed()", False),
            ("Decimal('-0').is_signed()", True),
            ("Decimal('snan').is_snan()", True), ("Decimal('nan').is_snan()", False),
            ("Decimal('nan').is_qnan()", True), ("Decimal('snan').is_qnan()", False),
            # огромный, но конечный — финитен, не бесконечен (через float соврал бы)
            ("Decimal('1E400').is_finite()", True), ("Decimal('1E400').is_infinite()", False),
        ]
        for src, exp in cases:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp, "%s: %r != %r" % (src, r.value, exp))


class TestDictPopitem(unittest.TestCase):
    def test_popitem_lifo(self):
        # словарь через присваивания, затем popitem → последняя вставленная пара
        src = "d = {}\nd['a'] = 1\nd['b'] = 2\nd.popitem()"
        r = run(src, B)
        self.assertTrue(r.ok, "" if r.ok else r.error.kind)
        self.assertEqual(r.value, ("b", 2))

    def test_popitem_empty_errors(self):
        r = run("d = {}\nd.popitem()", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.KEY)


class TestBoolMethods(unittest.TestCase):
    """bool — подтип int, наследует его методы (как в Python)."""

    def test_values(self):
        cases = [
            ("b.bit_length()", True, (True).bit_length()),
            ("b.bit_length()", False, (False).bit_length()),
            ("b.as_integer_ratio()", True, (True).as_integer_ratio()),
        ]
        for src, b, exp in cases:
            with self.subTest("%s | %r" % (src, b)):
                r = run(src, B, inputs={"b": b})
                self.assertTrue(r.ok, "%s(%r): %s" % (src, b, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)


if __name__ == "__main__":
    unittest.main()
