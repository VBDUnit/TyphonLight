# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Протокол операторов кастомного типа «словарь» (TyphonDict).

Серотонин у словаря живёт в self._serotonin (даётся при создании через new). Поэтому питоновские операторы
(`==`, `!=`, `[]`, `[]=`, `in`, `len`, итерация, `bool`) — НАСТОЯЩИЕ: сами списывают self._serotonin,
работают откуда угодно, всегда оплачены. Словарь нехэшируем (как в Python). Проверяем: операторы и
безопасный API работают и оплачиваются; поиск ключа сперва по тождеству (достаёт ключ-NaN), потом по
равенству; стресс за сравнение ключей.
"""
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_dictionary as ddict
from typhon_light.values import DANGER_decimal as dv

BIG = 10 ** 9


def F():
    return Serotonin(BIG)


def mk(pairs):
    """Собрать словарь с тестовым серотонином."""
    return ddict.new(F(), list(pairs))


class TestOperatorsWork(unittest.TestCase):
    """Питоновские операторы словаря работают напрямую (серотонин берут из объекта)."""

    def test_getitem_setitem(self):
        d = mk([("a", 1), ("b", 2)])
        self.assertEqual(d["a"], 1)
        d["c"] = 3
        self.assertEqual(d["c"], 3)

    def test_contains(self):
        d = mk([("a", 1)])
        self.assertTrue("a" in d)
        self.assertFalse("z" in d)

    def test_len_bool_iter(self):
        d = mk([("a", 1), ("b", 2)])
        self.assertEqual(len(d), 2)
        self.assertTrue(bool(d))
        self.assertFalse(bool(mk([])))
        self.assertEqual(list(iter(d)), ["a", "b"])

    def test_eq_ne(self):
        a = mk([("a", 1), ("b", 2)])
        b = mk([("b", 2), ("a", 1)])              # тот же набор, другой порядок
        self.assertTrue(a == b)
        self.assertFalse(a != b)
        self.assertTrue(a != mk([("a", 1)]))      # разная длина
        self.assertFalse(a == 5)                  # не словарь

    def test_getitem_missing_raises_key(self):
        d = mk([("a", 1)])
        with self.assertRaises(TyphonError) as c:
            d["z"]
        self.assertEqual(c.exception.kind, ErrorKind.KEY)

    def test_unhashable(self):
        # словарь изменяем → нехэшируем (как в Python): hash() даёт TypeError
        with self.assertRaises(TypeError):
            hash(mk([("a", 1)]))

    def test_operator_stresses(self):
        d = mk([("a", 1)])
        f = d._serotonin
        before = f.remaining
        "a" in d
        self.assertLess(f.remaining, before)      # оператор списал self._serotonin


class TestSafeOps(unittest.TestCase):
    """Безопасный API словаря (его зовёт интерпретатор) — без параметра серотонина, берёт из объекта."""

    def test_set_get_length(self):
        d = ddict.new(F())
        d["a"] = 1                                # через оператор
        ddict.__safe__set__(d, "b", 2)            # через безопасный API
        self.assertEqual(ddict.length(d), 2)
        self.assertEqual(ddict.__safe__get__(d, "a"), 1)
        self.assertEqual(ddict.__safe__get__(d, "b"), 2)

    def test_overwrite_keeps_order_and_length(self):
        d = ddict.new(F())
        ddict.__safe__set__(d, "a", 1)
        ddict.__safe__set__(d, "b", 2)
        ddict.__safe__set__(d, "a", 99)           # перезапись существующего ключа
        self.assertEqual(ddict.length(d), 2)      # длина не выросла
        self.assertEqual(ddict.iter_keys(d), ["a", "b"])   # порядок вставки сохранён
        self.assertEqual(ddict.__safe__get__(d, "a"), 99)

    def test_contains_and_lookup(self):
        d = mk([("a", 1)])
        self.assertTrue(ddict.__safe__contains__(d, "a"))
        self.assertFalse(ddict.__safe__contains__(d, "z"))
        self.assertEqual(ddict.lookup(d, "a"), (True, 1))
        self.assertEqual(ddict.lookup(d, "z"), (False, None))

    def test_pop(self):
        d = mk([("a", 1), ("b", 2)])
        self.assertEqual(ddict.pop(d, "a"), (True, 1))
        self.assertEqual(ddict.length(d), 1)
        self.assertEqual(ddict.pop(d, "z"), (False, None))

    def test_iter_views(self):
        d = mk([("a", 1), ("b", 2)])
        self.assertEqual(ddict.iter_keys(d), ["a", "b"])
        self.assertEqual(ddict.iter_values(d), [1, 2])
        self.assertEqual(ddict.iter_pairs(d), [("a", 1), ("b", 2)])

    def test_clear(self):
        d = mk([("a", 1), ("b", 2)])
        ddict.clear(d)
        self.assertEqual(ddict.length(d), 0)

    def test_eq_order_independent(self):
        a = mk([("a", 1), ("b", 2)])
        b = mk([("b", 2), ("a", 1)])              # тот же набор, другой порядок
        self.assertTrue(ddict.__safe__eq__(a, b))
        self.assertFalse(ddict.__safe__eq__(a, mk([("a", 1), ("b", 3)])))
        self.assertFalse(ddict.__safe__eq__(a, mk([("a", 1)])))   # разная длина
        self.assertFalse(ddict.__safe__eq__(a, 5))                # не словарь

    def test_int_and_float_keys_collide(self):
        # 1 == 1.0 по значению — это один ключ (числовое равенство по семантике Python)
        d = ddict.new(F())
        ddict.__safe__set__(d, 1, "int")
        ddict.__safe__set__(d, 1.0, "float")
        self.assertEqual(ddict.length(d), 1)
        self.assertEqual(ddict.__safe__get__(d, 1), "float")

    def test_decimal_key_by_value(self):
        # Decimal-ключ достаётся ПО ЗНАЧЕНИЮ (без хэширования) — другой объект Dec того же значения
        # находит ту же пару
        d = ddict.new(F())
        ddict.__safe__set__(d, dv.make_fin(F(), 0, (7,), 0), "семь")
        self.assertEqual(ddict.length(d), 1)
        self.assertEqual(ddict.__safe__get__(d, dv.make_fin(F(), 0, (7,), 0)), "семь")
        self.assertTrue(ddict.__safe__contains__(d, dv.make_fin(F(), 0, (7,), 0)))

    def test_nan_key_reachable_by_identity(self):
        # NaN != NaN по значению, но тот ЖЕ объект-ключ достаётся тождеством
        nan = dv.make_nan(F())
        d = ddict.new(F())
        ddict.__safe__set__(d, nan, "x")
        self.assertTrue(ddict.__safe__contains__(d, nan))         # тот же объект — найден
        self.assertEqual(ddict.__safe__get__(d, nan), "x")
        other_nan = dv.make_nan(F())
        self.assertFalse(ddict.__safe__contains__(d, other_nan))  # другой NaN — не равен

    def test_key_comparison_stresses(self):
        d = mk([("aaa", 1), ("bbb", 2), ("ccc", 3)])
        f = d._serotonin
        before = f.remaining
        ddict.__safe__contains__(d, "zzz")        # перебор всех ключей со сравнением
        self.assertLess(f.remaining, before)      # стресс за сравнения списался


if __name__ == "__main__":
    unittest.main()
