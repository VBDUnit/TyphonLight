# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректностные тесты для типа Dec (Decimal с нуля), ТЗ, п. 10.

ОРАКУЛ: нативный decimal.Decimal в контексте prec=256, ROUND_HALF_EVEN. Входы ≤ 256 значащих
цифр (по п. 11 ТЗ расхождение допустимо только за этим порогом — там мы округляем, а Python хранит
всё). Сверка по as_tuple()/строке.

ВАЖНО про NaN (осознанное расхождение с буквой ТЗ, п. 7.7, согласовано с архитектором):
ТЗ, п. 7.7 буквально пишет «сравнение с NaN — ложь», но реальный Python в дефолтном контексте
ТРАПИТ InvalidOperation. Поскольку оракул — этот самый Python, упорядоченное сравнение
(< <= > >=) с любым NaN и ==/!= с СИГНАЛЬНЫМ sNaN у нас тоже поднимают TyphonError(VALUE).
Равенство ==/!= с ТИХИМ NaN остаётся «молчаливым» (False/True), как у Python.
"""
import os
import sys
import random
import unittest
from decimal import Decimal as PyD, localcontext, ROUND_HALF_EVEN, InvalidOperation, DivisionByZero

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.config import DECIMAL_MAX_DIGITS as CAP
from typhon_light.values import DANGER_decimal as dv
from typhon_light.values.DANGER_decimal import Dec
from typhon_light.values.DANGER_parse_numbers import parse_decimal_text


# Операторы Dec списывают self._serotonin: тестовый Dec строится с тестовым серотонином,
# операторы берут его из объекта.


def F():
    return Serotonin(10 ** 15)


def D(s):
    """Значение Typhon: наш Dec из строки."""
    return parse_decimal_text(F(), str(s))


def oracle(s):
    """Нативный Decimal в контексте prec=CAP, HALF_EVEN."""
    with localcontext() as ctx:
        ctx.prec = CAP
        ctx.rounding = ROUND_HALF_EVEN
        return +PyD(str(s))    # унарный плюс применяет контекст (округление к prec)


def oadd(a, b):
    with localcontext() as ctx:
        ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
        return PyD(str(a)) + PyD(str(b))


def osub(a, b):
    with localcontext() as ctx:
        ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
        return PyD(str(a)) - PyD(str(b))


def omul(a, b):
    with localcontext() as ctx:
        ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
        return PyD(str(a)) * PyD(str(b))


def odiv(a, b):
    with localcontext() as ctx:
        ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
        return PyD(str(a)) / PyD(str(b))


# ───────────────────────── make_fin / округление к CAP ─────────────────────────

class TestMakeFinRounding(unittest.TestCase):
    def test_no_rounding_under_cap(self):
        d = dv.make_fin(F(), 0, (1, 2, 3), -1)
        self.assertEqual(d.as_tuple(), (0, (1, 2, 3), -1))

    def test_strip_leading_zeros(self):
        d = dv.make_fin(F(), 0, (0, 0, 5, 0), 0)
        self.assertEqual(d.as_tuple(), (0, (5, 0), 0))

    def test_zero(self):
        d = dv.make_fin(F(), 1, (0, 0, 0), 2)
        self.assertEqual(d.kind, "fin")
        self.assertTrue(d.is_zero())

    def test_half_even_to_cap_random(self):
        rnd = random.Random(20260611)
        for _ in range(300):
            n = rnd.randint(CAP + 1, CAP + 40)
            digits = [rnd.randint(0, 9) for _ in range(n)]
            if digits[0] == 0:
                digits[0] = rnd.randint(1, 9)
            exp = rnd.randint(-5, 5)
            got = dv.make_fin(F(), 0, tuple(digits), exp)
            s = "".join(str(x) for x in digits)
            expected = oracle(PyD((0, tuple(digits), exp)))
            self.assertEqual(got.as_tuple(), expected.as_tuple(),
                             "округление к CAP для %d цифр" % n)

    def test_carry_on_round_up(self):
        # 999…9 (CAP+1 девяток) → округление к CAP даёт 1000…0 с exp+1
        digits = tuple([9] * (CAP + 1))
        got = dv.make_fin(F(), 0, digits, 0)
        expected = oracle(PyD((0, digits, 0)))
        self.assertEqual(got.as_tuple(), expected.as_tuple())


# ───────────────────────── сложение / вычитание / умножение ─────────────────────────

class TestAddSubMul(unittest.TestCase):
    CASES = ["0", "1", "-1", "1.5", "-2.25", "0.001", "100", "1E+2", "1E-7",
             "123.456", "-0.0001234", "9.999", "2.50", "0.1", "0.2", "1000000",
             "-0", "12345.678", "0.000099995", "999999999999999999999"]

    def test_add(self):
        for a in self.CASES:
            for b in self.CASES:
                self.assertEqual(dv.add(D(a), D(b)).as_tuple(), oadd(a, b).as_tuple(),
                                 "%s + %s" % (a, b))

    def test_sub(self):
        for a in self.CASES:
            for b in self.CASES:
                self.assertEqual(dv.sub(D(a), D(b)).as_tuple(), osub(a, b).as_tuple(),
                                 "%s - %s" % (a, b))

    def test_mul(self):
        for a in self.CASES:
            for b in self.CASES:
                self.assertEqual(dv.mul(D(a), D(b)).as_tuple(), omul(a, b).as_tuple(),
                                 "%s * %s" % (a, b))

    def test_add_random(self):
        rnd = random.Random(42)
        for _ in range(500):
            a = "%d.%dE%d" % (rnd.randint(-10**8, 10**8), rnd.randint(0, 999999), rnd.randint(-10, 10))
            b = "%d.%dE%d" % (rnd.randint(-10**8, 10**8), rnd.randint(0, 999999), rnd.randint(-10, 10))
            self.assertEqual(dv.add(D(a), D(b)).as_tuple(), oadd(a, b).as_tuple(), "%s + %s" % (a, b))
            self.assertEqual(dv.mul(D(a), D(b)).as_tuple(), omul(a, b).as_tuple(), "%s * %s" % (a, b))

    def test_zero_sign_rules(self):
        # знак нуля при сложении/вычитании — как в Python (HALF_EVEN: −0 только в особых случаях)
        for a, b in [("1.5", "-1.5"), ("-1.5", "1.5"), ("0", "-0"), ("-0", "0"),
                     ("2.5", "-2.5"), ("0", "0"), ("-0", "-0")]:
            self.assertEqual(dv.add(D(a), D(b)).as_tuple(), oadd(a, b).as_tuple(), "%s + %s" % (a, b))
            self.assertEqual(dv.sub(D(a), D(b)).as_tuple(), osub(a, b).as_tuple(), "%s - %s" % (a, b))

    def test_far_exponents_sticky(self):
        # сильно разные порядки — выравнивание ограничено CAP+2, округление к чётному
        for a, b in [("1", "1E-300"), ("1E+300", "1"), ("1.000000000000000001", "1E-100"),
                     ("9.999999999", "1E-250")]:
            self.assertEqual(dv.add(D(a), D(b)).as_tuple(), oadd(a, b).as_tuple(), "%s + %s" % (a, b))


# ───────────────────────── деление ─────────────────────────

class TestTrueDiv(unittest.TestCase):
    def test_exact(self):
        for a, b in [("1", "4"), ("10", "4"), ("9", "3"), ("100", "8"), ("7.5", "2.5"),
                     ("-7", "2"), ("1", "8"), ("0", "5"), ("-0", "5")]:
            self.assertEqual(dv.truediv(D(a), D(b)).as_tuple(), odiv(a, b).as_tuple(),
                             "%s / %s" % (a, b))

    def test_repeating(self):
        for a, b in [("1", "3"), ("2", "7"), ("1", "7"), ("10", "3"), ("22", "7"),
                     ("-1", "3"), ("1", "11"), ("1", "13")]:
            self.assertEqual(dv.truediv(D(a), D(b)).as_tuple(), odiv(a, b).as_tuple(),
                             "%s / %s" % (a, b))

    def test_random(self):
        rnd = random.Random(7)
        for _ in range(400):
            a = rnd.randint(-10**6, 10**6)
            b = rnd.randint(-10**6, 10**6)
            if b == 0:
                continue
            self.assertEqual(dv.truediv(D(a), D(b)).as_tuple(), odiv(a, b).as_tuple(),
                             "%d / %d" % (a, b))

    def test_div_by_zero(self):
        with self.assertRaises(TyphonError) as c:
            dv.truediv(D("1"), D("0"))
        self.assertEqual(c.exception.kind, ErrorKind.ZERO_DIVISION)

    def test_zero_over_zero_is_error(self):
        with self.assertRaises(TyphonError) as c:
            dv.truediv(D("0"), D("0"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)   # 0/0 = NaN → ошибка


# ───────────────────────── floordiv / mod ─────────────────────────

class TestFloorMod(unittest.TestCase):
    """// и % усекают К НУЛЮ (как Decimal в Python: //=int(a/b) к нулю, % того же знака, что делимое)."""

    def _ofloor(self, a, b):
        with localcontext() as ctx:
            ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
            return PyD(str(a)) // PyD(str(b))

    def _omod(self, a, b):
        with localcontext() as ctx:
            ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
            return PyD(str(a)) % PyD(str(b))

    def test_floordiv(self):
        for a, b in [("7", "2"), ("-7", "2"), ("7", "-2"), ("-7", "-2"),
                     ("7.5", "2"), ("-7.5", "2"), ("10", "3"), ("-10", "3"),
                     ("100", "7"), ("1.5", "0.5"), ("0", "5")]:
            self.assertEqual(dv.floordiv(D(a), D(b)).as_tuple(), self._ofloor(a, b).as_tuple(),
                             "%s // %s" % (a, b))

    def test_mod(self):
        for a, b in [("7", "2"), ("-7", "2"), ("7", "-2"), ("-7", "-2"),
                     ("7.5", "2"), ("-7.5", "2"), ("10", "3"), ("-10", "3"),
                     ("100", "7"), ("1.5", "0.5"), ("0", "5")]:
            self.assertEqual(dv.mod(D(a), D(b)).as_tuple(), self._omod(a, b).as_tuple(),
                             "%s %% %s" % (a, b))

    def test_floordiv_by_zero(self):
        with self.assertRaises(TyphonError) as c:
            dv.floordiv(D("1"), D("0"))
        self.assertEqual(c.exception.kind, ErrorKind.ZERO_DIVISION)

    def test_mod_by_zero(self):
        with self.assertRaises(TyphonError) as c:
            dv.mod(D("1"), D("0"))
        self.assertEqual(c.exception.kind, ErrorKind.ZERO_DIVISION)


# ───────────────────────── степень ─────────────────────────

class TestPower(unittest.TestCase):
    def _opow(self, a, n):
        with localcontext() as ctx:
            ctx.prec = CAP; ctx.rounding = ROUND_HALF_EVEN
            return PyD(str(a)) ** n

    def test_integer_exponent(self):
        for a in ["2", "1.5", "-2", "10", "0.5", "3"]:
            for n in [0, 1, 2, 3, 5, 10]:
                self.assertEqual(dv.power(D(a), n).as_tuple(), self._opow(a, n).as_tuple(),
                                 "%s ** %d" % (a, n))

    def test_negative_exponent(self):
        for a, n in [("2", -1), ("2", -3), ("10", -2), ("4", -1), ("0.5", -2)]:
            self.assertEqual(dv.power(D(a), n).as_tuple(), self._opow(a, n).as_tuple(),
                             "%s ** %d" % (a, n))

    def test_zero_pow_zero_is_invalid(self):
        # Как у Python: InvalidOperation. Прежде (ТЗ, п. 7.6) здесь была единица — тихо другой
        # результат, решением архитектора от 20.10 заменён на поведение Python.
        for показатель in (0, D("0"), D("-0")):
            with self.subTest(показатель=показатель):
                with self.assertRaises(TyphonError) as c:
                    dv.power(D("0"), показатель)
                self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_zero_pow_negative_is_infinity(self):
        # Как у Python: бесконечность, знак — по чётности показателя
        self.assertEqual(dv.power(D("0"), -1).as_tuple(), PyD("Infinity").as_tuple())
        self.assertEqual(dv.power(D("-0"), -1).as_tuple(), PyD("-Infinity").as_tuple())
        self.assertEqual(dv.power(D("-0"), -2).as_tuple(), PyD("Infinity").as_tuple())

    def test_dec_integer_exponent(self):
        self.assertEqual(dv.power(D("2"), D("10")).as_tuple(), self._opow("2", 10).as_tuple())

    def test_non_integer_exponent_rejected(self):
        # Приближённый ответ Python зависит от точности его контекста — у нас явный отказ
        with self.assertRaises(TyphonError) as c:
            dv.power(D("2"), D("0.5"))
        self.assertEqual(c.exception.kind, ErrorKind.PYTHON_MISMATCH)
        self.assertEqual(c.exception.mismatch, "decimal-fractional-power")


# ───────────────────────── спец-значения ─────────────────────────

class TestSpecials(unittest.TestCase):
    def test_inf_arithmetic(self):
        self.assertEqual(dv.add(D("Infinity"), D("1")).as_tuple(), PyD("Infinity").as_tuple())
        self.assertEqual(dv.add(D("-Infinity"), D("1")).as_tuple(), PyD("-Infinity").as_tuple())
        self.assertEqual(dv.mul(D("Infinity"), D("2")).as_tuple(), PyD("Infinity").as_tuple())
        self.assertEqual(dv.mul(D("Infinity"), D("-2")).as_tuple(), PyD("-Infinity").as_tuple())

    def test_inf_minus_inf_is_error(self):
        with self.assertRaises(TyphonError) as c:
            dv.sub(D("Infinity"), D("Infinity"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_inf_times_zero_is_error(self):
        with self.assertRaises(TyphonError) as c:
            dv.mul(D("Infinity"), D("0"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_inf_over_inf_is_error(self):
        with self.assertRaises(TyphonError) as c:
            dv.truediv(D("Infinity"), D("Infinity"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_nan_propagates(self):
        self.assertTrue(dv.add(D("NaN"), D("1")).is_nan())
        self.assertTrue(dv.mul(D("5"), D("NaN")).is_nan())

    def test_snan_signals_in_arithmetic(self):
        with self.assertRaises(TyphonError) as c:
            dv.add(D("sNaN"), D("1"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)


# ───────────────────────── сравнения (см. шапку о семантике NaN) ─────────────────────────

class TestComparisons(unittest.TestCase):
    def test_ordering_matches_oracle(self):
        vals = ["-2", "-1.5", "-0", "0", "0.5", "1", "1.5", "2", "1E+2", "1E-7"]
        for a in vals:
            for b in vals:
                got = dv.compare(D(a), D(b))
                exp = (PyD(a) > PyD(b)) - (PyD(a) < PyD(b))
                self.assertEqual(got, exp, "compare(%s, %s)" % (a, b))

    def test_equality_quiet_nan(self):
        # тихий NaN: ==/!= молча (False/True), без ошибки — как Python
        self.assertFalse(D("NaN") == D("1"))
        self.assertFalse(D("NaN") == D("NaN"))
        self.assertTrue(D("NaN") != D("1"))

    def test_ordered_nan_raises(self):
        # упорядоченное сравнение с NaN → ошибка (трап Python; расхождение с буквой ТЗ, п. 7.7)
        with self.assertRaises(TyphonError) as c:
            dv.compare(D("NaN"), D("1"))
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_equal_int_float(self):
        # 1 == 1.0 == Dec(1) и хэши совпадают (важно для словарей/множеств)
        self.assertTrue(D("1") == 1)
        self.assertTrue(D("1.0") == 1)
        self.assertTrue(D("1.5") == 1.5)
        self.assertEqual(hash(D("1")), hash(1))
        self.assertEqual(hash(D("1.5")), hash(1.5))

    def test_hash_huge_exp_no_materialize(self):
        # хэш огромного числа не должен материализовать все цифры (защита от DoS)
        h = hash(D("1E+1000000"))
        self.assertEqual(h, hash(PyD("1E+1000000")))


# ───────────────────────── преобразования ─────────────────────────

class TestConversions(unittest.TestCase):
    def test_from_int(self):
        for n in [0, 1, -1, 42, -255, 10 ** 50, -(10 ** 80), 123456789]:
            self.assertEqual(dv.from_int(F(), n).as_tuple(), oracle(PyD(n)).as_tuple(), "int %d" % n)

    def test_from_int_big_stresses_quadratically(self):
        # огромное целое съедает серотонин на смене основания (квадратичный заряд) — не зависает
        serotonin = Serotonin(1000)
        with self.assertRaises(TyphonError) as c:
            dv.from_int(serotonin, 7 ** 5000)
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)

    def test_from_float_exact(self):
        # float → Dec ТОЧНО (как Decimal(float)), не по строке
        for x in [0.5, 0.25, 1.5, -2.75, 0.1, 100.0, -0.0]:
            self.assertEqual(dv.from_float(F(), x).as_tuple(), PyD(x).as_tuple(), "float %r" % x)

    def test_from_float_special(self):
        # бесконечности со знаком, NaN — без знака (как Decimal(float('-nan')) в Python)
        for x in [float("inf"), float("-inf"), float("nan"), -float("nan")]:
            self.assertEqual(dv.from_float(F(), x).as_tuple(), PyD(x).as_tuple(), "float %r" % x)

    def test_to_int_truncates(self):
        for s, n in [("7.9", 7), ("-7.9", -7), ("2.5", 2), ("-2.5", -2),
                     ("100", 100), ("0", 0), ("1E+3", 1000), ("0.999", 0)]:
            self.assertEqual(dv.to_int(D(s)), n, "to_int(%s)" % s)

    def test_to_int_nan_inf_error(self):
        for s in ["NaN", "Infinity", "-Infinity"]:
            with self.assertRaises(TyphonError) as c:
                dv.to_int(D(s))
            self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_to_float(self):
        for s in ["1.5", "-2.25", "0", "100", "0.1"]:
            self.assertEqual(dv.to_float(D(s)), float(PyD(s)), "to_float(%s)" % s)

    def test_to_bool(self):
        self.assertFalse(dv.to_bool(D("0")))
        self.assertFalse(dv.to_bool(D("-0")))
        self.assertTrue(dv.to_bool(D("0.0001")))
        self.assertTrue(dv.to_bool(D("Infinity")))
        self.assertTrue(dv.to_bool(D("NaN")))

    def test_roundtrip_str(self):
        from typhon_light.values.DANGER_render import decimal_to_text
        for s in ["1.5", "0.001", "1E-7", "1E+3", "-0", "123.456", "100", "9.999"]:
            d = D(s)
            self.assertEqual(decimal_to_text(F(), d), str(PyD(s)), "roundtrip %s" % s)


# ───────────────────────── серотонин ─────────────────────────

class TestSerotonin(unittest.TestCase):
    def test_every_op_stresses_at_least_one(self):
        # ИНВАРИАНТ ТЗ: каждая операция списывает ≥ 1. Серотонин берётся из операнда — строим операнды,
        # перенацеливаем их серотонин на измеряемый серотонин, мерим ТОЛЬКО операцию.
        def check(name):
            f = Serotonin(10 ** 9)
            a, b = D("1"), D("2"); a._serotonin = f; b._serotonin = f
            before = f.remaining
            if name == "add": a + b
            elif name == "sub": a - b
            elif name == "mul": a * b
            elif name == "truediv": a / b
            elif name == "neg": -a
            elif name == "compare": dv.compare(a, b)
            elif name == "from_int": dv.from_int(f, 5)
            self.assertLess(f.remaining, before, "операция %s не списала серотонин" % name)
        for name in ("add", "sub", "mul", "truediv", "neg", "compare", "from_int"):
            check(name)

    def test_huge_multiplication_dies(self):
        # перемножение двух CAP-значных чисел стоит ~CAP² — большой серотонин горит
        big = "9" * 250
        a, b = D(big), D(big)            # построены на большом серотонине
        tiny = Serotonin(100)
        a._serotonin = tiny; b._serotonin = tiny   # умножение (~CAP²) мерим на крошечном серотонине → горит
        with self.assertRaises(TyphonError) as c:
            a * b
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
