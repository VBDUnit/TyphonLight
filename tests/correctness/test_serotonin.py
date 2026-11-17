# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности серотонина (слой 1). Только маленькие корректные входы.

Проверяем поведение счётчика и единого механизма списания, в т.ч. ключевое свойство
«при нехватке серотонина действие не выполняется» — на обычных операциях.
Проверки устойчивости на тяжёлых/патологических входах выполняет архитектор у себя.
"""

import time
import unittest
from math import isqrt

from typhon_light.serotonin import Serotonin, stress_then, stress_square
from typhon_light.errors import TyphonError, ErrorKind


class TestSerotoninCounter(unittest.TestCase):

    def test_initial_remaining(self):
        f = Serotonin(100)
        self.assertEqual(f.remaining, 100)

    def test_stress_reduces_exactly(self):
        f = Serotonin(100)
        f.stress(30)
        self.assertEqual(f.remaining, 70)
        f.stress(20)
        self.assertEqual(f.remaining, 50)

    def test_zero_cost_charges_one(self):
        """Ноль ДОПУСТИМ и стоит единицу — контракт изменён сознательно.

        Раньше `stress(0)` бросал ValueError. Это делало правило «складывать нельзя, каждый компонент отдельно» НЕВЫПОЛНИМЫМ:
        разбить `stress(1 + len(s))` на две строки было нельзя, потому что `stress(len(s))`
        падал бы на пустой строке. Отсюда и взялось `1 + ...` по всей библиотеке — это был
        единственный способ не упасть на нуле, оставаясь в одну строку.

        Теперь ступень лестницы, которой в данном случае просто нет, законна, а пол в
        единицу платится всё равно."""
        f = Serotonin(10)
        f.stress(0)
        self.assertEqual(f.remaining, 9, "ноль обязан стоить единицу, а не ничего")

    def test_negative_and_non_int_still_rejected(self):
        """Отрицательное и нецелое — по-прежнему ошибка библиотеки.

        Отказ от `bool` стал ВАЖНЕЕ, чем был: раньше `stress(len(s) > 100)` при ложном
        сравнении ловился порогом «не меньше 1». Теперь ноль законен, и такая опечатка —
        перепутали сравнение с величиной — прошла бы ТИХО, списав единицу вместо реальной
        величины. Ловит её только явная проверка типа."""
        for плохое in (-1, -100, 1.5, True, False, "5", None):
            f = Serotonin(10)
            with self.assertRaises(ValueError, msg="stress(%r) прошёл" % (плохое,)):
                f.stress(плохое)
            self.assertEqual(f.remaining, 10, "неудачная проверка тронула остаток")

    def test_magnitude_measures_value_of_any_sign(self):
        """`stress_magnitude` меряет ВЕЛИЧИНУ, а не цену, поэтому знак ей безразличен.

        Первая версия унаследовала от `stress` запрет отрицательных — и `abs(-5)` падал
        внутренней ошибкой, потому что законно просил померить свой операнд."""
        for знач in (-5, 5, 0):
            f = Serotonin(10 ** 9)
            было = f.remaining
            f.stress_magnitude(знач, 13)
            self.assertEqual(было - f.remaining, 1, "мелкая величина стоит единицу")
        f = Serotonin(10 ** 9)
        было = f.remaining
        f.stress_magnitude(-(2 ** 40), 13)
        # 2**40 занимает 41 бит, а не 40: у степени двойки разрядность на единицу больше
        # показателя. Первая версия теста считала иначе и падала — ошибка была в тесте.
        self.assertEqual(было - f.remaining, 41 - 13, "у отрицательного меряется модуль")
        for плохое in (1.5, True, "5", None):
            with self.assertRaises(ValueError, msg="stress_magnitude(%r) прошёл" % (плохое,)):
                Serotonin(10).stress_magnitude(плохое, 13)

    def test_remaining_positive_after_successful_stress(self):
        f = Serotonin(10)
        f.stress(9)          # остаток 1 — больше нуля, ок
        self.assertEqual(f.remaining, 1)
        self.assertGreater(f.remaining, 0)

    def test_stress_to_exactly_zero_raises(self):
        # Остаток «не больше нуля» -> мгновенно «серотонин исчерпан».
        # Значит списание, доводящее ровно до нуля, уже прерывает.
        f = Serotonin(10)
        with self.assertRaises(TyphonError) as ctx:
            f.stress(10)
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)

    def test_stress_over_serotonin_raises(self):
        f = Serotonin(5)
        with self.assertRaises(TyphonError) as ctx:
            f.stress(100)
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)

    def test_monotonic_never_increases(self):
        f = Serotonin(1000)
        prev = f.remaining
        for cost in (10, 5, 100, 3):
            f.stress(cost)
            self.assertLessEqual(f.remaining, prev)
            prev = f.remaining

    def test_negative_cost_is_internal_error(self):
        f = Serotonin(100)
        with self.assertRaises(ValueError):   # ошибка в самой библиотеке, не TyphonError
            f.stress(-1)

    def test_non_int_cost_rejected(self):
        f = Serotonin(100)
        with self.assertRaises(ValueError):
            f.stress(1.5)

    def test_bool_cost_rejected(self):
        f = Serotonin(100)
        with self.assertRaises(ValueError):
            f.stress(True)   # bool — подкласс int, но как стоимость бессмыслен

    def test_bad_serotonin_rejected(self):
        with self.assertRaises(ValueError):
            Serotonin(-5)
        with self.assertRaises(ValueError):
            Serotonin(2.0)
        with self.assertRaises(ValueError):
            Serotonin(True)


class TestStressThen(unittest.TestCase):

    def test_runs_action_and_returns_result(self):
        f = Serotonin(100)
        result = stress_then(f, 10, lambda a, b: a + b, 2, 3)
        self.assertEqual(result, 5)
        self.assertEqual(f.remaining, 90)

    def test_stresses_before_action(self):
        # К моменту выполнения действия серотонин уже списано.
        f = Serotonin(100)
        seen = {}

        def action():
            seen["remaining_inside"] = f.remaining
            return "ok"

        stress_then(f, 40, action)
        self.assertEqual(seen["remaining_inside"], 60)

    def test_action_not_run_when_out_of_serotonin(self):
        # КЛЮЧЕВОЕ свойство: не хватило серотонина -> действие НЕ выполняется.
        f = Serotonin(5)
        side_effect = {"ran": False}

        def action():
            side_effect["ran"] = True
            return "не должно случиться"

        with self.assertRaises(TyphonError) as ctx:
            stress_then(f, 100, action)
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)
        self.assertFalse(side_effect["ran"], "действие выполнилось, хотя серотонина не хватило")

    def test_action_not_run_when_stress_hits_zero(self):
        # И при доведении ровно до нуля действие тоже не выполняется.
        f = Serotonin(10)
        side_effect = {"ran": False}

        def action():
            side_effect["ran"] = True

        with self.assertRaises(TyphonError):
            stress_then(f, 10, action)
        self.assertFalse(side_effect["ran"])


class TestStressSquare(unittest.TestCase):
    """Стресс за работу масштаба x² с защитой от того, что САМ расчёт x*x станет дорогой работой
    (x может приехать бигнумом через границу входа). Гейт по аффордабельности, x*x вслепую не считаем."""

    def test_small_x_stresses_one_plus_square(self):
        f = Serotonin(10 ** 9)
        stress_square(f, 100)                       # 100 <= isqrt(10^9) ~ 31623
        self.assertEqual(f.remaining, 10 ** 9 - (1 + 100 * 100))

    def test_x_above_sqrt_dies(self):
        f = Serotonin(10 ** 6)                            # isqrt(10^6) = 1000
        with self.assertRaises(TyphonError) as ctx:
            stress_square(f, 2000)                   # 2000² = 4·10^6 > 10^6 -> не по карману
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)

    def test_x_at_sqrt_boundary_survives(self):
        f = Serotonin(10 ** 9)
        x = isqrt(10 ** 9)                           # ровно порог: x² <= серотонина
        stress_square(f, x)
        self.assertGreater(f.remaining, 0)

    def test_huge_bignum_x_dies_instantly_without_squaring(self):
        # x — бигнум в миллион бит. Если бы stress_square считал x*x — это умножение длинных чисел,
        # т.е. сам расчёт стресса стал бы DoS, и тест бы завис. Должен срубить по числу разрядов мгновенно.
        f = Serotonin(10 ** 9)
        x = 1 << 1_000_000
        t = time.time()
        with self.assertRaises(TyphonError) as ctx:
            stress_square(f, x)
        self.assertLess(time.time() - t, 0.2, "stress_square считал x*x вслепую")
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
