# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Защита Decimal от НЕОПЛАЧЕННОЙ материализации 10**показатель.

Показатель Dec не ограничен по величине. Значит каждое место, материализующее 10**(нечто-с-
показателем), должно либо решать задачу ПО ПОРЯДКУ без материализации (дандеры сравнения — там
серотонина нет вовсе), либо списывать стресс ПОЭТАПНО до материализации (операции с серотонином).

БЕЗОПАСНОСТЬ ТЕСТОВ. Берём УМЕРЕННЫЙ «большой» показатель 10_000: даже если защита где-то
прохудилась и материализация всё же случится, 10**10000 — это ~10001 цифра (микросекунды,
килобайты), песочница цела. Настоящий атакующий показатель (миллионы) СОЗНАТЕЛЬНО не гоняем —
проверяем ту же ветку кода на безопасной величине. Маленький серотонин заставляет поэтапный заряд
сработать ДО материализации.
"""
import math
import time
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_decimal as dv
from typhon_light.values import DANGER_ops as ops
from typhon_light.values.DANGER_render import format_value


# Операторы Dec списывают self._serotonin: операнды строятся с тестовым серотонином, операторы
# берут его из объекта.

BIG = 10_000            # умеренный «большой» показатель — безопасен даже при сбое защиты
HUGE_SEROTONIN = 10 ** 9
TINY_SEROTONIN = 1000      # меньше 10_000² → поэтапный заряд обязан срубить операцию


def mk(sign, digits, exp):
    return dv.make_fin(Serotonin(HUGE_SEROTONIN), sign, digits, exp)


class TestComparisonGate(unittest.TestCase):
    """Сравнение Dec с int/float при далёком порядке решается по порядку, без материализации
    (дандеры серотонина не имеют). Проверяем КОРРЕКТНОСТЬ этого решения на безопасной величине."""

    def test_huge_pos_vs_small_int(self):
        d = mk(0, (1,), BIG)                 # 1E+10000
        self.assertFalse(d == 5)
        self.assertTrue(d > 5)
        self.assertTrue(d >= 5)
        self.assertFalse(d < 5)
        self.assertTrue(d != 5)

    def test_neg_huge_vs_int(self):
        d = mk(1, (1,), BIG)                 # -1E+10000
        self.assertTrue(d < 5)
        self.assertTrue(d < -5)
        self.assertFalse(d > 5)

    def test_tiny_vs_int(self):
        d = mk(0, (1,), -BIG)                # 1E-10000 (крошечное положительное)
        self.assertTrue(d < 5)
        self.assertTrue(d > 0)
        self.assertFalse(d == 0)
        self.assertFalse(d == 5)

    def test_huge_vs_float(self):
        self.assertTrue(mk(0, (1,), BIG) > 1.5)        # 1E+10000 вне диапазона double
        self.assertFalse(mk(0, (1,), BIG) == 1.5)
        self.assertTrue(mk(0, (1,), BIG) != 1.5)
        self.assertTrue(mk(1, (1,), BIG) < 1.5)        # -1E+10000 < 1.5

    def test_tiny_vs_float(self):
        d = mk(0, (1,), -BIG)                # 1E-10000 под диапазоном double
        self.assertTrue(d < 1.5)
        self.assertTrue(d > 0.0)
        self.assertFalse(d == 1.5)

    def test_normal_compare_unchanged(self):
        # обычные значения — поведение прежнее
        self.assertTrue(mk(0, (1, 5), -1) == 1.5)      # 1.5 == 1.5
        self.assertTrue(mk(0, (2, 5), -1) > 2)         # 2.5 > 2
        self.assertTrue(mk(0, (7,), 0) == 7)
        self.assertTrue(mk(0, (1, 2, 3), 0) < 200)     # 123 < 200


class TestSerotoninOpsTrip(unittest.TestCase):
    """Операции с серотонином, материализующие выравнивание по показателю, при маленьком серотонине
    обязаны срубить BURNOUT ДО материализации (поэтапный заряд)."""

    def _assert_oof(self, fn, *args):
        # серотонин теперь в операнде: перенацеливаем _serotonin всех Dec-аргументов на крошечный серотонин,
        # затем зовём операцию БЕЗ серотонина — она обязана срубить BURNOUT ДО материализации.
        tiny = Serotonin(TINY_SEROTONIN)
        for x in args:
            if isinstance(x, dv.Dec):
                x._serotonin = tiny
        with self.assertRaises(TyphonError) as cm:
            fn(*args)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_floordiv_huge_gap(self):
        self._assert_oof(dv.floordiv, mk(0, (1,), BIG), mk(0, (1,), 0))

    def test_mod_huge_gap(self):
        self._assert_oof(dv.mod, mk(0, (1,), BIG), mk(0, (1,), 0))

    def test_to_int_huge(self):
        self._assert_oof(dv.to_int, mk(0, (1,), BIG))

    def test_power_dec_exponent_huge(self):
        # основание 2, показатель-Dec = 1E+10000 (целочисленный, огромный) → извлечение материализует
        self._assert_oof(dv.power, mk(0, (2,), 0), mk(0, (1,), BIG))

    def test_format_f_huge(self):
        # f с фикс-точностью пересчитывает к показателю -precision → сдвиг ~показатель.
        # format_value (render) серотонин берёт параметром и строит рабочий Dec на нём → даём крошечный.
        with self.assertRaises(TyphonError) as cm:
            format_value(Serotonin(TINY_SEROTONIN), mk(0, (1,), BIG), ".2f")
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestSerotoninOpsAffordable(unittest.TestCase):
    """Те же операции при достаточном серотонине и УМЕРЕННОМ показателе доводятся до конца — заряд
    не мешает нормальной работе."""

    def test_floordiv_ok(self):
        r = dv.floordiv(mk(0, (7,), 0), mk(0, (2,), 0))   # 7 // 2 = 3
        self.assertEqual(r.as_tuple(), (0, (3,), 0))

    def test_mod_ok(self):
        r = dv.mod(mk(0, (7,), 0), mk(0, (2,), 0))        # 7 % 2 = 1
        self.assertEqual(r.as_tuple(), (0, (1,), 0))

    def test_to_int_ok(self):
        self.assertEqual(dv.to_int(mk(0, (1, 2, 3), -1)), 12)  # 12.3 → 12


class TestToFloatGate(unittest.TestCase):
    """to_float отсекает по порядку: вне диапазона double → ±inf/±0.0 без материализации."""

    def test_huge_to_inf(self):
        self.assertEqual(dv.to_float(mk(0, (1,), BIG)), math.inf)
        self.assertEqual(dv.to_float(mk(1, (1,), BIG)), -math.inf)

    def test_tiny_to_zero(self):
        self.assertEqual(dv.to_float(mk(0, (1,), -BIG)), 0.0)

    def test_normal_to_float(self):
        self.assertEqual(dv.to_float(mk(0, (1, 5), -1)), 1.5)
        self.assertEqual(dv.to_float(mk(0, (2,), 0)), 2.0)


class TestGroupDExpStress(unittest.TestCase):
    """Группа D: арифметика над показателем (неограниченное целое) оплачивается по его размеру.
    Изолируем через mul двух Dec с ОДИНАКОВЫМИ коэффициентами (коэффициентный заряд одинаков),
    но разными по величине показателями — большой показатель должен стоить заметно дороже.
    Безопасно: показатели умеренные, ничего не материализуется (mul лишь складывает показатели)."""

    def _serotonin_used(self, exp_a, exp_b):
        # операнды строим на ОДНОМ измеряемом серотонине; мерим только само умножение (после построения)
        f = Serotonin(HUGE_SEROTONIN)
        a = dv.make_fin(f, 0, (1,), exp_a)
        b = dv.make_fin(f, 0, (1,), exp_b)
        before = f.remaining
        a * b
        return before - f.remaining

    def test_big_exp_costs_more(self):
        small = self._serotonin_used(2, 2)                       # показатели крошечные
        big = self._serotonin_used(1_000_000, 1_000_000)         # показатели большие
        self.assertGreater(big, small)

    def test_result_still_correct(self):
        r = dv.mul(mk(0, (1,), 1_000_000), mk(0, (1,), 1_000_000))
        self.assertEqual(r.as_tuple(), (0, (1,), 2_000_000))   # 1E1000000 · 1E1000000 = 1E2000000


class TestStressComputationGate(unittest.TestCase):
    """Сам расчёт стресса X*X не должен становиться дорогой работой, когда X — бигнум (через границу
    входа квадратичный инвариант парсера не действует). Три сайта (decimal floordiv/mod, lshift,
    power) гейтят X² по аффордабельности и умирают МГНОВЕННО, не вычисляя X*X. Если бы вычисляли —
    это умножение длинных чисел, и тесты бы зависли. Бигнум-операнд строим прямым конструктором
    (дёшево); операцию зовём на реальном серотонине."""

    HUGE_EXP = 1 << 1_000_000        # показатель/операнд в 10^6 бит — X*X был бы возведением такого в квадрат

    def _dies_instantly(self, thunk):
        t = time.time()
        with self.assertRaises(TyphonError) as ctx:
            thunk()
        self.assertLess(time.time() - t, 0.3, "сайт вычислял X*X — это и есть дыра")
        self.assertEqual(ctx.exception.kind, ErrorKind.BURNOUT)

    def test_decimal_floordiv_huge_exponent(self):
        f = Serotonin(HUGE_SEROTONIN)
        d = dv.Dec(f, "fin", 0, (1,), self.HUGE_EXP)     # 1E(2^10^6): показатель-бигнум
        one = dv.make_fin(f, 0, (1,), 0)
        self._dies_instantly(lambda: d // one)           # выравнивание -> _stress_magnitude(gap²)

    def test_decimal_mod_huge_exponent(self):
        f = Serotonin(HUGE_SEROTONIN)
        d = dv.Dec(f, "fin", 0, (1,), self.HUGE_EXP)
        one = dv.make_fin(f, 0, (1,), 0)
        self._dies_instantly(lambda: d % one)

    def test_lshift_huge_shift(self):
        f = Serotonin(HUGE_SEROTONIN)
        self._dies_instantly(lambda: ops.lshift(f, 1, self.HUGE_EXP))   # result_bits² гейтится

    def test_power_huge_exponent(self):
        f = Serotonin(HUGE_SEROTONIN)
        self._dies_instantly(lambda: ops.power(f, 2, self.HUGE_EXP))    # est_bits² гейтится


if __name__ == "__main__":
    unittest.main()
