# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности модуля операций (слой 2). Маленькие корректные входы: сверяем
семантику с Python там, где она должна совпадать, и проверяем правильные виды ошибок.
Проверки устойчивости на тяжёлых/патологических входах выполняет архитектор у себя."""

import random
import unittest
from decimal import Decimal as PyD            # нативный Decimal — ТОЛЬКО как оракул
from typhon_light.values.DANGER_decimal import Dec

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_ops as ops
from tests.correctness._dicthelp import td, dget
from typhon_light.config import depth_cost
from typhon_light.values.DANGER_parse_numbers import parse_decimal_text as _parse_dec
def Decimal(s):                            # значение Typhon: наш Dec из строки
    return _parse_dec(Serotonin(10**12), str(s))


def F(serotonin=10 ** 9):
    return Serotonin(serotonin)


class TestTypesAndTruth(unittest.TestCase):
    def test_type_names(self):
        # Имена — ПИТОНОВСКИЕ: они уходят в тексты ошибок, видимые агенту, и русское имя
        # типа («целое») мгновенно выдавало, что это не Python.
        self.assertEqual(ops.type_name(1), "int")
        self.assertEqual(ops.type_name(True), "bool")
        self.assertEqual(ops.type_name(1.5), "float")
        self.assertEqual(ops.type_name(Decimal("1")), "Decimal")
        self.assertEqual(ops.type_name("x"), "str")
        self.assertEqual(ops.type_name([1]), "list")
        self.assertEqual(ops.type_name((1,)), "tuple")
        self.assertEqual(ops.type_name(td([(1, 2)])), "dict")
        self.assertEqual(ops.type_name(None), "NoneType")

    def test_truthiness(self):
        for v in (0, 0.0, Decimal("0"), "", [], td(), (), None, False):
            self.assertFalse(ops.truthiness(F(), v), repr(v))
        for v in (1, -1, 0.1, Decimal("0.1"), "a", [0], td([(0, 0)]), (0,), True):
            self.assertTrue(ops.truthiness(F(), v), repr(v))

    def test_truthiness_stresses(self):
        f = F()
        before = f.remaining
        ops.truthiness(f, [1, 2, 3])
        self.assertLess(f.remaining, before)


class TestArithmetic(unittest.TestCase):
    def test_int_arithmetic_matches_python(self):
        rnd = random.Random(1)
        for _ in range(300):
            a = rnd.randint(-10000, 10000)
            b = rnd.randint(-10000, 10000)
            self.assertEqual(ops.add(F(), a, b), a + b)
            self.assertEqual(ops.sub(F(), a, b), a - b)
            self.assertEqual(ops.mul(F(), a, b), a * b)
            if b != 0:
                self.assertEqual(ops.floordiv(F(), a, b), a // b)
                self.assertEqual(ops.mod(F(), a, b), a % b)

    def test_power_small(self):
        self.assertEqual(ops.power(F(), 2, 10), 1024)
        self.assertEqual(ops.power(F(), 3, 4), 81)
        self.assertEqual(ops.power(F(), 5, 0), 1)
        self.assertEqual(ops.power(F(), 1, 999999), 1)   # база 1 — дёшево и верно

    def test_truediv_is_float(self):
        r = ops.truediv(F(), 5, 2)
        self.assertIsInstance(r, float)
        self.assertEqual(r, 2.5)

    def test_division_by_zero(self):
        for fn in (ops.truediv, ops.floordiv, ops.mod):
            with self.assertRaises(TyphonError) as c:
                fn(F(), 1, 0)
            self.assertEqual(c.exception.kind, ErrorKind.ZERO_DIVISION)

    def test_coercion(self):
        self.assertIsInstance(ops.add(F(), 1, 2.0), float)
        self.assertEqual(ops.add(F(), 1, 2.0), 3.0)
        r = ops.add(F(), 1, Decimal("2"))
        self.assertIsInstance(r, Dec)
        self.assertEqual(r.as_tuple(), Decimal("3").as_tuple())   # Dec — через as_tuple, не ==

    def test_float_decimal_mix_forbidden(self):
        with self.assertRaises(TyphonError) as c:
            ops.add(F(), 1.0, Decimal("2"))
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_bool_acts_as_int(self):
        self.assertEqual(ops.add(F(), True, 1), 2)
        self.assertEqual(ops.add(F(), True, True), 2)

    def test_bitwise(self):
        self.assertEqual(ops.bit_and(F(), 0b1100, 0b1010), 0b1000)
        self.assertEqual(ops.bit_or(F(), 0b1100, 0b1010), 0b1110)
        self.assertEqual(ops.bit_xor(F(), 0b1100, 0b1010), 0b0110)
        self.assertEqual(ops.lshift(F(), 1, 4), 16)
        self.assertEqual(ops.rshift(F(), 16, 2), 4)
        with self.assertRaises(TyphonError):
            ops.bit_and(F(), 1.5, 1)   # не целое

    def test_type_error_on_bad_add(self):
        with self.assertRaises(TyphonError) as c:
            ops.add(F(), 1, "x")
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)


class TestStrings(unittest.TestCase):
    def test_concat_and_repeat(self):
        self.assertEqual(ops.add(F(), "ab", "cd"), "abcd")
        self.assertEqual(ops.mul(F(), "ab", 3), "ababab")
        self.assertEqual(ops.mul(F(), 3, "ab"), "ababab")
        self.assertEqual(ops.mul(F(), "ab", 0), "")

    def test_compare(self):
        self.assertTrue(ops.lt(F(), "abc", "abd"))
        self.assertTrue(ops.equal(F(), "abc", "abc"))
        self.assertFalse(ops.equal(F(), "abc", "abd"))


class TestContainers(unittest.TestCase):
    def test_make_and_concat(self):
        a = ops.make_list(F(), [1, 2])
        b = ops.make_list(F(), [3])
        self.assertEqual(ops.add(F(), a, b), [1, 2, 3])
        self.assertEqual(ops.mul(F(), a, 2), [1, 2, 1, 2])

    def test_dict_key_validation(self):
        with self.assertRaises(TyphonError) as c:
            ops.make_dict(F(), [([1, 2], "v")])   # список как ключ
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)
        # кортеж из скаляров — допустимый ключ
        d = ops.make_dict(F(), [((1, 2), "v")])
        self.assertEqual(dget(d, (1, 2)), "v")

    def test_deep_equal(self):
        a = ops.make_list(F(), [1, [2, 3], td([("k", 4)])])
        b = ops.make_list(F(), [1, [2, 3], td([("k", 4)])])
        self.assertTrue(ops.equal(F(), a, b))
        c = ops.make_list(F(), [1, [2, 9], td([("k", 4)])])
        self.assertFalse(ops.equal(F(), a, c))

    def test_lexicographic(self):
        self.assertTrue(ops.lt(F(), [1, 2], [1, 3]))
        self.assertTrue(ops.lt(F(), [1, 2], [1, 2, 0]))
        self.assertTrue(ops.gt(F(), (2,), (1, 9)))

    def test_contains(self):
        self.assertTrue(ops.contains(F(), 2, [1, 2, 3]))
        self.assertFalse(ops.contains(F(), 9, [1, 2, 3]))
        self.assertTrue(ops.contains(F(), "bc", "abcd"))
        self.assertTrue(ops.contains(F(), "k", td([("k", 1)])))

    def test_indexing(self):
        lst = [10, 20, 30]
        self.assertEqual(ops.get_item(F(), lst, 0), 10)
        self.assertEqual(ops.get_item(F(), lst, -1), 30)
        with self.assertRaises(TyphonError) as c:
            ops.get_item(F(), lst, 5)
        self.assertEqual(c.exception.kind, ErrorKind.INDEX)
        d = td([("a", 1)])
        self.assertEqual(ops.get_item(F(), d, "a"), 1)
        with self.assertRaises(TyphonError) as c:
            ops.get_item(F(), d, "z")
        self.assertEqual(c.exception.kind, ErrorKind.KEY)

    def test_set_item_and_immutability(self):
        lst = [1, 2, 3]
        ops.set_item(F(), lst, 1, 99)
        self.assertEqual(lst, [1, 99, 3])
        with self.assertRaises(TyphonError) as c:
            ops.set_item(F(), (1, 2), 0, 9)   # кортеж неизменяем
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_slice(self):
        self.assertEqual(ops.get_slice(F(), [0, 1, 2, 3, 4], 1, 4, 1), [1, 2, 3])
        self.assertEqual(ops.get_slice(F(), "abcdef", None, None, 2), "ace")
        with self.assertRaises(TyphonError) as c:
            ops.get_slice(F(), [1, 2], 0, 2, 0)   # шаг 0
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)


class TestIs(unittest.TestCase):
    def test_scalars_by_type_and_value(self):
        self.assertTrue(ops.is_(F(), 1, 1))
        self.assertFalse(ops.is_(F(), 1, 1.0))   # разный тип
        self.assertTrue(ops.is_(F(), None, None))
        self.assertTrue(ops.is_(F(), "a", "a"))

    def test_containers_by_identity(self):
        a = [1, 2]
        self.assertTrue(ops.is_(F(), a, a))
        self.assertFalse(ops.is_(F(), [1, 2], [1, 2]))   # разные объекты


class TestMethodResolution(unittest.TestCase):
    def test_underscore_banned(self):
        with self.assertRaises(TyphonError) as c:
            ops.resolve_method(F(), "x", "__class__")
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_unknown_method(self):
        with self.assertRaises(TyphonError) as c:
            ops.resolve_method(F(), "x", "нетакого")
        self.assertEqual(c.exception.kind, ErrorKind.TYPE)

    def test_valid_method_callable(self):
        m = ops.resolve_method(F(), "Abc", "upper")
        self.assertEqual(m(F(), [], {}), "ABC")

    def test_resolve_stresses_serotonin(self):
        # Сама диспетчеризация «точки» — операция, должна списывать стресс (>=1).
        f = F()
        before = f.remaining
        ops.resolve_method(f, "Abc", "upper")
        self.assertLess(f.remaining, before)

    def test_resolve_out_of_serotonin(self):
        # Серотонина не хватает даже на разрешение метода -> «серотонин исчерпан» до диспетчеризации.
        with self.assertRaises(TyphonError) as c:
            ops.resolve_method(Serotonin(1), "Abc", "upper")
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)


class TestSerotoninMechanism(unittest.TestCase):
    def test_ops_consume_serotonin(self):
        f = F()
        before = f.remaining
        ops.add(f, 100, 200)
        self.assertLess(f.remaining, before)

    def test_small_serotonin_runs_out(self):
        # Обычная операция (создание списка), но серотонина заведомо мало -> «серотонин исчерпан».
        f = Serotonin(3)
        with self.assertRaises(TyphonError) as c:
            ops.make_list(f, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)


class TestDepthCost(unittest.TestCase):
    def test_monotonic_and_base(self):
        self.assertEqual(depth_cost(0), 1)
        prev = depth_cost(0)
        for lvl in range(1, 60):
            cur = depth_cost(lvl)
            self.assertGreaterEqual(cur, prev)   # не убывает
            self.assertGreaterEqual(cur, 1)
            prev = cur

    def test_exceeds_serotonin_around_113(self):
        from typhon_light.config import SEROTONIN_CAP
        self.assertLess(depth_cost(110), SEROTONIN_CAP * 4)
        self.assertGreater(depth_cost(130), SEROTONIN_CAP)   # глубоко -> дороже любого серотонина


class TestScalarCompareCost(unittest.TestCase):
    """Сравнение больших скаляров платит по размеру (а не фиксированную 1)."""

    def test_big_string_equality_costs_by_length(self):
        big1 = "a" * 100000
        big2 = "a" * 100000
        with self.assertRaises(TyphonError) as c:
            ops.equal(Serotonin(1000), big1, big2)   # стресс ~длине -> мало серотонина -> исчерпан
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)
        # маленькие строки тем же серотонином сравниваются спокойно
        self.assertTrue(ops.equal(Serotonin(1000), "ab", "ab"))

    def test_big_int_is_costs_by_size(self):
        big1 = 1 << 50000   # ~50000-битное целое
        big2 = 1 << 50000
        with self.assertRaises(TyphonError) as c:
            ops.is_(Serotonin(100), big1, big2)
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)

    def test_big_int_compare_costs_by_size(self):
        big1 = 1 << 50000
        big2 = (1 << 50000) + 1
        with self.assertRaises(TyphonError) as c:
            ops.lt(Serotonin(100), big1, big2)
        self.assertEqual(c.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
