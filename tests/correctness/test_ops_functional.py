# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Функциональная корректность слоя 2: операции дают ТОТ ЖЕ результат, что нативный Python,
на честных входах (обычные и краевые). Это «дифференциальная» проверка на уровне операций —
тот же дух, что и будущий сквозной тест против exec/eval, только без интерпретатора.

Намеренно НЕ сравниваем с Python там, где семантика Typhon осознанно иная:
  - `is`: у нас по типу+значению для скаляров (у Python — тождество объектов);
  - смешение float и Decimal у нас запрещено (у Python — TypeError, т.е. тоже ошибка).
"""

import os
import sys
import unittest
from decimal import Decimal as PyD            # нативный Decimal — ТОЛЬКО оракул
from typhon_light.values.DANGER_decimal import Dec

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_ops as ops
from tests.correctness._dicthelp import td
from typhon_light.values.DANGER_parse_numbers import parse_decimal_text as _parse_dec
def Decimal(s):                            # значение Typhon: наш Dec из строки
    return _parse_dec(Serotonin(10**12), str(s))


def F():
    return Serotonin(10 ** 8)


INTS = [0, 1, -1, 2, -2, 7, -7, 10, 255, -256, 1000, -1000, 123456789, -123456789,
        2 ** 64, -(2 ** 64), 2 ** 200]
FLOATS = [0.0, 1.0, -1.0, 0.5, -0.5, 3.14, -2.71, 100.25, 1e10, -1e-7]
STRINGS = ["", "a", "abc", "Привет", "  x  ", "ab", "ba", "aa", "z"]


class TestIntArithmetic(unittest.TestCase):
    def test_add_sub_mul(self):
        for a in INTS:
            for b in INTS:
                self.assertEqual(ops.add(F(), a, b), a + b)
                self.assertEqual(ops.sub(F(), a, b), a - b)
                self.assertEqual(ops.mul(F(), a, b), a * b)

    def test_div_floor_mod(self):
        for a in INTS:
            for b in INTS:
                if b == 0:
                    for op in (ops.truediv, ops.floordiv, ops.mod):
                        with self.assertRaises(TyphonError) as c:
                            op(F(), a, b)
                        self.assertEqual(c.exception.kind, ErrorKind.ZERO_DIVISION)
                else:
                    self.assertEqual(ops.floordiv(F(), a, b), a // b)
                    self.assertEqual(ops.mod(F(), a, b), a % b)

    def test_truediv_matches_python(self):
        # включая большие целые, где результат КОНЕЧЕН (раньше тут был nan)
        cases = [(7, 2), (1, 4), (-7, 2), (10, 5), (2 ** 2000, 2 ** 1999), (1, 3)]
        for a, b in cases:
            self.assertEqual(ops.truediv(F(), a, b), a / b)

    def test_truediv_overflow_clean_error(self):
        with self.assertRaises(TyphonError) as c:
            ops.truediv(F(), 2 ** 5000, 1)   # не помещается в float
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_power(self):
        for a in [0, 1, -1, 2, -2, 3, 10, 7]:
            for b in [0, 1, 2, 3, 4, 5]:
                self.assertEqual(ops.power(F(), a, b), a ** b)

    def test_power_negative_exponent_is_float(self):
        self.assertEqual(ops.power(F(), 2, -1), 2 ** -1)
        self.assertEqual(ops.power(F(), 4, -2), 4 ** -2)

    def test_unary(self):
        for a in INTS:
            self.assertEqual(ops.neg(F(), a), -a)
            self.assertEqual(ops.pos(F(), a), +a)
            self.assertEqual(ops.invert(F(), a), ~a)


class TestFloatArithmetic(unittest.TestCase):
    def test_add_sub_mul(self):
        for a in FLOATS:
            for b in FLOATS:
                self.assertEqual(ops.add(F(), a, b), a + b)
                self.assertEqual(ops.sub(F(), a, b), a - b)
                self.assertEqual(ops.mul(F(), a, b), a * b)

    def test_div_floor_mod(self):
        for a in FLOATS:
            for b in FLOATS:
                if b == 0.0:
                    with self.assertRaises(TyphonError):
                        ops.truediv(F(), a, b)
                else:
                    self.assertEqual(ops.truediv(F(), a, b), a / b)
                    self.assertEqual(ops.floordiv(F(), a, b), a // b)
                    self.assertEqual(ops.mod(F(), a, b), a % b)


class TestMixedAndCoercion(unittest.TestCase):
    def test_int_float_mix(self):
        for a in [0, 1, -3, 100]:
            for b in [0.5, -2.5, 1.0, 3.14]:
                self.assertEqual(ops.add(F(), a, b), a + b)
                self.assertEqual(ops.sub(F(), a, b), a - b)
                self.assertEqual(ops.mul(F(), a, b), a * b)

    def test_result_types(self):
        self.assertIsInstance(ops.add(F(), 1, 2), int)
        self.assertIsInstance(ops.add(F(), 1, 2.0), float)
        self.assertIsInstance(ops.truediv(F(), 6, 2), float)   # деление всегда дробное

    def test_int_decimal_mix(self):
        self.assertEqual(ops.add(F(), 1, Decimal("2.5")).as_tuple(), (1 + PyD("2.5")).as_tuple())
        self.assertIsInstance(ops.add(F(), 1, Decimal("2")), Dec)

    def test_float_decimal_forbidden(self):
        # у нас — TYPE-ошибка; у Python это тоже ошибка (TypeError) — поведение согласовано
        with self.assertRaises(TyphonError) as c:
            ops.add(F(), 1.5, Decimal("2"))
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_bool_acts_as_int(self):
        self.assertEqual(ops.add(F(), True, 1), 2)
        self.assertEqual(ops.add(F(), True, True), 2)
        self.assertEqual(ops.mul(F(), False, 5), 0)

    def test_decimal_exact_add_sub_mul(self):
        a, b = Decimal("1.50"), Decimal("2.25")        # значения Typhon (наш Dec)
        oa, ob = PyD("1.50"), PyD("2.25")              # оракул (нативный Decimal)
        self.assertEqual(ops.add(F(), a, b).as_tuple(), (oa + ob).as_tuple())
        self.assertEqual(ops.sub(F(), a, b).as_tuple(), (oa - ob).as_tuple())
        self.assertEqual(ops.mul(F(), a, b).as_tuple(), (oa * ob).as_tuple())

    def test_huge_int_float_mix_clean_error(self):
        # огромное целое + дробное не лезет в float -> чистая ошибка (не inf, не краш Python)
        for op in (ops.add, ops.sub, ops.mul):
            with self.assertRaises(TyphonError) as c:
                op(F(), 2 ** 5000, 1.5)
            self.assertEqual(c.exception.kind, ErrorKind.VALUE)


class TestBitwise(unittest.TestCase):
    def test_and_or_xor(self):
        for a in INTS:
            for b in INTS:
                self.assertEqual(ops.bit_and(F(), a, b), a & b)
                self.assertEqual(ops.bit_or(F(), a, b), a | b)
                self.assertEqual(ops.bit_xor(F(), a, b), a ^ b)

    def test_shifts(self):
        for a in [0, 1, -1, 5, -5, 255, 1024, -1024]:
            for sh in [0, 1, 3, 8, 31, 64]:
                self.assertEqual(ops.lshift(F(), a, sh), a << sh)
                self.assertEqual(ops.rshift(F(), a, sh), a >> sh)

    def test_negative_shift_rejected(self):
        with self.assertRaises(TyphonError) as c:
            ops.lshift(F(), 1, -1)
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)


class TestComparison(unittest.TestCase):
    def test_numbers(self):
        vals = [0, 1, -1, 2, 1.5, -1.5, 100, 2 ** 70]
        for a in vals:
            for b in vals:
                self.assertEqual(ops.lt(F(), a, b), a < b)
                self.assertEqual(ops.le(F(), a, b), a <= b)
                self.assertEqual(ops.gt(F(), a, b), a > b)
                self.assertEqual(ops.ge(F(), a, b), a >= b)

    def test_equality_semantics(self):
        # 1 == 1.0 -> True, True == 1 -> True (как Python)
        self.assertTrue(ops.equal(F(), 1, 1.0))
        self.assertTrue(ops.equal(F(), True, 1))
        self.assertFalse(ops.equal(F(), 1, 2))
        self.assertFalse(ops.equal(F(), 1, "1"))
        self.assertTrue(ops.not_equal(F(), 1, 2))

    def test_strings_lexicographic(self):
        for a in STRINGS:
            for b in STRINGS:
                self.assertEqual(ops.lt(F(), a, b), a < b)
                self.assertEqual(ops.equal(F(), a, b), a == b)

    def test_sequences(self):
        lists = [[], [1], [1, 2], [1, 2, 3], [1, 3], [2]]
        for a in lists:
            for b in lists:
                self.assertEqual(ops.lt(F(), a, b), a < b)
                self.assertEqual(ops.equal(F(), a, b), a == b)

    def test_list_vs_tuple_not_equal(self):
        self.assertFalse(ops.equal(F(), [1, 2], (1, 2)))   # как Python


class TestSequencesAndStrings(unittest.TestCase):
    def test_concat(self):
        self.assertEqual(ops.add(F(), "ab", "cd"), "abcd")
        self.assertEqual(ops.add(F(), [1, 2], [3]), [1, 2, 3])
        self.assertEqual(ops.add(F(), (1,), (2, 3)), (1, 2, 3))

    def test_repeat(self):
        self.assertEqual(ops.mul(F(), "ab", 3), "ab" * 3)
        self.assertEqual(ops.mul(F(), 3, "ab"), 3 * "ab")
        self.assertEqual(ops.mul(F(), [0], 4), [0] * 4)
        self.assertEqual(ops.mul(F(), [1, 2], 0), [])

    def test_indexing(self):
        seq = [10, 20, 30, 40]
        for i in range(-4, 4):
            self.assertEqual(ops.get_item(F(), seq, i), seq[i])
        self.assertEqual(ops.get_item(F(), "hello", -1), "o")

    def test_index_out_of_range(self):
        with self.assertRaises(TyphonError) as c:
            ops.get_item(F(), [1, 2], 5)
        self.assertEqual(c.exception.kind, ErrorKind.INDEX)

    def test_slicing(self):
        seq = [0, 1, 2, 3, 4, 5]
        cases = [(None, None, None), (1, 4, None), (None, None, 2),
                 (None, None, -1), (1, None, None), (None, 3, None), (-2, None, None)]
        for st, sp, stp in cases:
            self.assertEqual(ops.get_slice(F(), seq, st, sp, stp), seq[st:sp:stp])
        self.assertEqual(ops.get_slice(F(), "abcdef", 1, 5, 2), "abcdef"[1:5:2])

    def test_contains(self):
        self.assertTrue(ops.contains(F(), 2, [1, 2, 3]))
        self.assertFalse(ops.contains(F(), 9, [1, 2, 3]))
        self.assertTrue(ops.contains(F(), "ll", "hello"))
        self.assertTrue(ops.contains(F(), "k", td([("k", 1)])))

    def test_dict_get_item(self):
        d = td([("a", 1), ("b", 2)])
        self.assertEqual(ops.get_item(F(), d, "a"), 1)
        with self.assertRaises(TyphonError) as c:
            ops.get_item(F(), d, "нет")
        self.assertEqual(c.exception.kind, ErrorKind.KEY)


class TestIsSemantics(unittest.TestCase):
    """`is` у нас — по типу+значению для скаляров (НЕ сравниваем с Python `is`)."""

    def test_scalars_by_value(self):
        self.assertTrue(ops.is_(F(), 1000, 1000))
        self.assertTrue(ops.is_(F(), None, None))
        self.assertFalse(ops.is_(F(), 1, 1.0))     # разный тип
        self.assertFalse(ops.is_(F(), 1, 2))

    def test_containers_by_identity(self):
        a = [1, 2]
        self.assertTrue(ops.is_(F(), a, a))
        self.assertFalse(ops.is_(F(), [1, 2], [1, 2]))   # разные объекты


if __name__ == "__main__":
    unittest.main()
