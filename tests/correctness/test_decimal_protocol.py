# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Протокол операторов кастомного типа Decimal.

Серотонин у Dec живёт в self._serotonin (даётся при создании). Поэтому питоновские операторы Dec —
НАСТОЯЩИЕ: ==, !=, <, …, hash, арифметика работают откуда угодно и сами списывают self._serotonin.
Никаких ловушек/спецтеста. Проверяем: операторы работают и оплачиваются; sNaN в равенстве и любой
NaN в упорядочивании сигналят; внутренний помощник __safe__cmp3__ (его зовёт слой операций) даёт
верный -1/0/1.
"""
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_decimal as dv

BIG = 10 ** 9


def mk(sign, digits, exp):
    return dv.make_fin(Serotonin(BIG), sign, digits, exp)


def snan():
    return dv.make_nan(Serotonin(BIG), 0, signaling=True)


class TestOperatorsWork(unittest.TestCase):
    """Питоновские операторы Dec работают напрямую (серотонин берут из объекта)."""

    def test_eq(self):
        self.assertTrue(mk(0, (5,), 0) == 5)
        self.assertTrue(mk(0, (5,), 0) == mk(0, (5,), 0))
        self.assertFalse(mk(0, (5,), 0) == 8)
        self.assertTrue(mk(0, (1, 5), -1) == 1.5)
        self.assertFalse(mk(0, (7,), 0) == "семь")          # Dec ≠ строка

    def test_ne(self):
        self.assertTrue(mk(0, (5,), 0) != 8)
        self.assertFalse(mk(0, (5,), 0) != 5)

    def test_order(self):
        self.assertTrue(mk(0, (2,), 0) < 5)
        self.assertTrue(mk(0, (5,), 0) > mk(0, (1,), 0))
        self.assertTrue(mk(0, (3,), 0) >= mk(0, (3,), 0))
        self.assertTrue(mk(0, (3,), 0) <= 3)

    def test_hash_is_int(self):
        self.assertIsInstance(hash(mk(0, (5,), 0)), int)

    def test_snan_eq_signals(self):
        # сигнальный NaN в сравнении на равенство сигналит → TyphonError(VALUE)
        with self.assertRaises(TyphonError) as c:
            snan() == 1
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)

    def test_order_with_nan_raises(self):
        # упорядоченное сравнение с NaN → TyphonError(VALUE), как в Python-оракуле
        with self.assertRaises(TyphonError) as c:
            dv.make_nan(Serotonin(BIG)) < mk(0, (1,), 0)
        self.assertEqual(c.exception.kind, ErrorKind.VALUE)


class TestStressAndCmp3(unittest.TestCase):
    def test_stress_happens(self):
        a = mk(0, (7,), 0)
        f = a._serotonin
        before = f.remaining
        a == 7
        self.assertLess(f.remaining, before)                # стресс списался с self._serotonin

    def test_cmp3(self):
        # __safe__cmp3__ (его зовёт слой операций) — без серотонина, берёт из Dec-операнда
        self.assertEqual(dv.__safe__cmp3__(mk(0, (2,), 0), mk(0, (3,), 0)), -1)
        self.assertEqual(dv.__safe__cmp3__(mk(0, (3,), 0), mk(0, (3,), 0)), 0)
        self.assertEqual(dv.__safe__cmp3__(mk(0, (5,), 0), mk(0, (3,), 0)), 1)
        self.assertEqual(dv.__safe__cmp3__(5, mk(0, (3,), 0)), 1)    # int слева


class TestEqualViaOpsBoundary(unittest.TestCase):
    def test_equal_via_ops(self):
        # интеграция: ops.equal (путь языкового ==) для Dec зовёт настоящий оператор a == b
        from typhon_light.values import DANGER_ops as ops
        self.assertTrue(ops.equal(Serotonin(BIG), mk(0, (7,), 0), mk(0, (7,), 0)))
        self.assertFalse(ops.equal(Serotonin(BIG), mk(0, (7,), 0), mk(0, (8,), 0)))
        self.assertTrue(ops.equal(Serotonin(BIG), mk(0, (7,), 0), 7))     # Dec == int


if __name__ == "__main__":
    unittest.main()
