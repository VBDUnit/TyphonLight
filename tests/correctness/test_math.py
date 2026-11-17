# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты языкового модуля `math`.

Корректность сверяется с НАСТОЯЩИМ питоновским `math` (эталон вычисляется на прогоне, не хардкодим).
Правило сверки: если Python вернул число — Typhon должен совпасть (точно/в пределах допуска float/покортежно);
если Python бросил (домен/диапазон/тип) — Typhon должен дать ошибку (любой вид).
Плюс: Decimal-аргументы, ошибки, и DoS — тяжёлые Кат.3 выгорают (а не вешают систему)."""

import math as PY
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9          # большой запас для корректности
DEC = __import__("decimal").Decimal


def _approx(got, exp):
    if isinstance(exp, bool):
        return got is exp or got == exp
    if isinstance(exp, float):
        if PY.isnan(exp):
            return isinstance(got, float) and PY.isnan(got)
        if PY.isinf(exp):
            return got == exp
        return isinstance(got, (int, float)) and abs(got - exp) <= 1e-9 * max(1.0, abs(exp))
    if isinstance(exp, tuple):
        return (isinstance(got, tuple) and len(got) == len(exp)
                and all(_approx(g, e) for g, e in zip(got, exp)))
    return got == exp


# Корректные вызовы: (исходник, ожидаемое из настоящего math). Эталон считается при загрузке модуля.
_OK = [
    ("math.sin(1.0)", PY.sin(1.0)), ("math.cos(0.5)", PY.cos(0.5)), ("math.tan(0.3)", PY.tan(0.3)),
    ("math.asin(0.5)", PY.asin(0.5)), ("math.acos(0.5)", PY.acos(0.5)), ("math.atan(2.0)", PY.atan(2.0)),
    ("math.atan2(1.0, 2.0)", PY.atan2(1.0, 2.0)),
    ("math.sinh(1.0)", PY.sinh(1.0)), ("math.cosh(1.0)", PY.cosh(1.0)), ("math.tanh(1.0)", PY.tanh(1.0)),
    ("math.asinh(1.0)", PY.asinh(1.0)), ("math.acosh(2.0)", PY.acosh(2.0)), ("math.atanh(0.5)", PY.atanh(0.5)),
    ("math.exp(2.0)", PY.exp(2.0)), ("math.expm1(0.001)", PY.expm1(0.001)), ("math.exp2(10.0)", PY.exp2(10.0)),
    ("math.log(8.0)", PY.log(8.0)), ("math.log(8.0, 2.0)", PY.log(8.0, 2.0)),
    ("math.log2(16.0)", PY.log2(16.0)), ("math.log10(1000.0)", PY.log10(1000.0)),
    ("math.log1p(0.001)", PY.log1p(0.001)),
    ("math.sqrt(2.0)", PY.sqrt(2.0)), ("math.cbrt(27.0)", PY.cbrt(27.0)),
    ("math.pow(2.0, 10.0)", PY.pow(2.0, 10.0)),
    ("math.fabs(-3.5)", PY.fabs(-3.5)), ("math.copysign(3.0, -1.0)", PY.copysign(3.0, -1.0)),
    ("math.fmod(7.0, 3.0)", PY.fmod(7.0, 3.0)), ("math.remainder(7.0, 3.0)", PY.remainder(7.0, 3.0)),
    ("math.degrees(math.pi)", PY.degrees(PY.pi)), ("math.radians(180.0)", PY.radians(180.0)),
    ("math.gamma(5.0)", PY.gamma(5.0)), ("math.lgamma(5.0)", PY.lgamma(5.0)),
    ("math.erf(0.5)", PY.erf(0.5)), ("math.erfc(0.5)", PY.erfc(0.5)),
    ("math.ldexp(1.5, 3)", PY.ldexp(1.5, 3)), ("math.frexp(8.0)", PY.frexp(8.0)),
    ("math.modf(3.25)", PY.modf(3.25)), ("math.ulp(1.0)", PY.ulp(1.0)),
    ("math.nextafter(1.0, 2.0)", PY.nextafter(1.0, 2.0)),
    ("math.hypot(3.0, 4.0)", PY.hypot(3.0, 4.0)), ("math.hypot(1.0, 2.0, 2.0)", PY.hypot(1.0, 2.0, 2.0)),
    ("math.dist([0.0, 0.0], [3.0, 4.0])", PY.dist([0.0, 0.0], [3.0, 4.0])),
    ("math.fsum([0.1, 0.2, 0.3])", PY.fsum([0.1, 0.2, 0.3])),
    ("math.isclose(1.0, 1.0000000001)", PY.isclose(1.0, 1.0000000001)),
    ("math.isclose(1.0, 1.1)", PY.isclose(1.0, 1.1)),
    ("math.isclose(1.0, 1.05, 0.1)", PY.isclose(1.0, 1.05, rel_tol=0.1)),
    # проверки
    ("math.isnan(0.0)", False), ("math.isnan(math.nan)", True),
    ("math.isinf(1.0)", False), ("math.isinf(math.inf)", True),
    ("math.isfinite(1.0)", True), ("math.isfinite(math.inf)", False),
    ("math.isnan(5)", False), ("math.isinf(5)", False), ("math.isfinite(5)", True),
    # округление
    ("math.floor(2.7)", PY.floor(2.7)), ("math.floor(-2.3)", PY.floor(-2.3)),
    ("math.ceil(2.1)", PY.ceil(2.1)), ("math.ceil(-2.7)", PY.ceil(-2.7)),
    ("math.trunc(2.7)", PY.trunc(2.7)), ("math.trunc(-2.7)", PY.trunc(-2.7)),
    ("math.floor(5)", 5), ("math.ceil(-5)", -5), ("math.trunc(7)", 7),
    # целочисленные / комбинаторика
    ("math.isqrt(0)", 0), ("math.isqrt(1)", 1), ("math.isqrt(50)", PY.isqrt(50)),
    ("math.isqrt(1000000)", PY.isqrt(1000000)),
    ("math.gcd(12, 18)", PY.gcd(12, 18)), ("math.gcd(12, 18, 24)", PY.gcd(12, 18, 24)),
    ("math.gcd()", 0), ("math.gcd(7)", 7),
    ("math.lcm(4, 6)", PY.lcm(4, 6)), ("math.lcm(4, 6, 10)", PY.lcm(4, 6, 10)), ("math.lcm()", 1),
    ("math.factorial(0)", 1), ("math.factorial(1)", 1), ("math.factorial(10)", PY.factorial(10)),
    ("math.factorial(100)", PY.factorial(100)),
    ("math.comb(10, 3)", PY.comb(10, 3)), ("math.comb(52, 5)", PY.comb(52, 5)),
    ("math.comb(5, 0)", 1), ("math.comb(5, 10)", 0),
    ("math.perm(10, 3)", PY.perm(10, 3)), ("math.perm(5)", PY.perm(5)), ("math.perm(5, 10)", 0),
    ("math.prod([1, 2, 3, 4, 5])", PY.prod([1, 2, 3, 4, 5])),
    ("math.prod([])", 1), ("math.prod([2.0, 3.0])", PY.prod([2.0, 3.0])),
    # константы
    ("math.pi", PY.pi), ("math.e", PY.e), ("math.tau", PY.tau),
    ("math.inf", PY.inf), ("math.nan", PY.nan),
]

# Вызовы, где Python бросает → Typhon тоже должен дать ошибку (вид указан).
_ERR = [
    ("math.sqrt(-1.0)", ErrorKind.VALUE),
    ("math.log(0.0)", ErrorKind.VALUE),
    ("math.log(-1.0)", ErrorKind.VALUE),
    ("math.acos(2.0)", ErrorKind.VALUE),
    ("math.factorial(-1)", ErrorKind.VALUE),
    ("math.isqrt(-1)", ErrorKind.VALUE),
    ("math.sqrt('x')", ErrorKind.TYPE),
    ("math.factorial('x')", ErrorKind.TYPE),
    ("math.gcd(1.5, 2)", ErrorKind.TYPE),
    ("math.sin(1, 2)", ErrorKind.TYPE),        # лишний аргумент
    ("math.nope(1)", ErrorKind.TYPE),          # нет такого метода
]


class TestMathCorrectness(unittest.TestCase):
    def test_values(self):
        for src, exp in _OK:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: ошибка %s" % (src, "" if r.ok else r.error.kind))
                self.assertTrue(_approx(r.value, exp), "%s: получили %r, ждали %r" % (src, r.value, exp))


class TestMathErrors(unittest.TestCase):
    def test_errors(self):
        for src, kind in _ERR:
            with self.subTest(src):
                r = run(src, B)
                self.assertFalse(r.ok, "%s: неожиданно ок (%r)" % (src, r.value if r.ok else None))
                self.assertEqual(r.error.kind, kind, "%s: вид %s, ждали %s" % (src, r.error.kind, kind))


class TestMathDecimal(unittest.TestCase):
    """Decimal-аргументы: проверки по предикатам Dec; floor/ceil/trunc — точно; sqrt коэрсит во float."""

    def test_decimal_predicates(self):
        cases = [
            ("math.isnan(x)", DEC("nan"), True), ("math.isnan(x)", DEC("1.5"), False),
            ("math.isinf(x)", DEC("Infinity"), True), ("math.isinf(x)", DEC("1.5"), False),
            ("math.isfinite(x)", DEC("1.5"), True), ("math.isfinite(x)", DEC("Infinity"), False),
            # огромный, но КОНЕЧНЫЙ Decimal: через float дал бы inf и соврал — проверяем, что не соврал
            ("math.isinf(x)", DEC("1E400"), False), ("math.isfinite(x)", DEC("1E400"), True),
        ]
        for src, x, exp in cases:
            with self.subTest("%s %s" % (src, x)):
                r = run(src, B, inputs={"x": x})
                self.assertTrue(r.ok, "%s(%s): %s" % (src, x, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)

    def test_decimal_rounding(self):
        cases = [
            ("math.floor(x)", DEC("2.7"), 2), ("math.floor(x)", DEC("-2.3"), -3),
            ("math.ceil(x)", DEC("2.1"), 3), ("math.ceil(x)", DEC("-2.7"), -2),
            ("math.trunc(x)", DEC("2.7"), 2), ("math.trunc(x)", DEC("-2.7"), -2),
            ("math.floor(x)", DEC("5.0"), 5), ("math.ceil(x)", DEC("5.0"), 5),  # целое
            ("math.floor(x)", DEC("-5.0"), -5), ("math.ceil(x)", DEC("-5.0"), -5),
        ]
        for src, x, exp in cases:
            with self.subTest("%s %s" % (src, x)):
                r = run(src, B, inputs={"x": x})
                self.assertTrue(r.ok, "%s(%s): %s" % (src, x, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp, "%s(%s) = %r, ждали %r" % (src, x, r.value, exp))

    def test_decimal_sqrt_coerces(self):
        r = run("math.sqrt(x)", B, inputs={"x": DEC("2.0")})
        self.assertTrue(r.ok)
        self.assertTrue(_approx(r.value, PY.sqrt(2.0)))


class TestMathDoS(unittest.TestCase):
    """Тяжёлые Кат.3 на огромных входах ВЫГОРАЮТ (ступенчатое списание), а не вешают систему и не строят
    гигантское число. Бюджет скромный — выгорание наступает по ходу цикла."""

    SMALL = 100000

    def test_factorial_huge_burns(self):
        r = run("math.factorial(1000000)", self.SMALL)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_comb_huge_burns(self):
        r = run("math.comb(1000000, 500000)", self.SMALL)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_perm_huge_burns(self):
        r = run("math.perm(1000000, 400000)", self.SMALL)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_isqrt_huge_burns(self):
        # огромное целое подаём входом (минуя дорогое создание в языке); заряд isqrt ∝ разрядности
        r = run("math.isqrt(n)", self.SMALL, inputs={"n": 10 ** 100000})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_factorial_moderate_ok(self):
        # умеренный факториал при большом бюджете считается верно (не ложное выгорание)
        r = run("math.factorial(500)", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, PY.factorial(500))


if __name__ == "__main__":
    unittest.main()
