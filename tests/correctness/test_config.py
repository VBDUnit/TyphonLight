# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность слоя 1: константы конфигурации и функция стресса за глубину depth_cost."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light import config
from typhon_light.config import (
    depth_cost, SEROTONIN_CAP, DEFAULT_SEROTONIN, DECIMAL_MAX_DIGITS,
    SEROTONIN_BITS, SEROTONIN_TRANSPORT_MAX, check_serotonin_transportable,
)


class TestConstants(unittest.TestCase):
    def test_serotonin_cap(self):
        self.assertEqual(SEROTONIN_CAP, 1_000_000_000)

    def test_default_below_cap(self):
        self.assertLess(DEFAULT_SEROTONIN, SEROTONIN_CAP)
        self.assertGreater(DEFAULT_SEROTONIN, 0)

    def test_decimal_max_digits(self):
        self.assertEqual(DECIMAL_MAX_DIGITS, 256)

    def test_base_fraction(self):
        # основание 6/5 = 1.2
        self.assertEqual(config.DEPTH_BASE_NUM, 6)
        self.assertEqual(config.DEPTH_BASE_DEN, 5)


class TestDepthCost(unittest.TestCase):
    def test_base_case(self):
        self.assertEqual(depth_cost(0), 1)

    def test_always_int_ge_one(self):
        for lvl in range(0, 60):
            c = depth_cost(lvl)
            self.assertIsInstance(c, int)
            self.assertGreaterEqual(c, 1)

    def test_monotonic_non_decreasing(self):
        prev = depth_cost(0)
        for lvl in range(1, 200):
            cur = depth_cost(lvl)
            self.assertGreaterEqual(cur, prev)
            prev = cur

    def test_matches_exact_ceil(self):
        # точное целочисленное ceil((6/5)^level)
        for lvl in range(0, 50):
            num = 6 ** lvl
            den = 5 ** lvl
            expected = -(-num // den)
            self.assertEqual(depth_cost(lvl), max(1, expected))

    def test_crosses_serotonin_around_115(self):
        self.assertLess(depth_cost(100), SEROTONIN_CAP)        # ещё по карману
        self.assertGreater(depth_cost(125), SEROTONIN_CAP)     # уже дороже любого серотонина

    def test_far_below_stack_wall(self):
        # серотонин в миллиард кончается на ~115 << стены стека Python (~1000)
        self.assertGreater(depth_cost(130), SEROTONIN_CAP)

    def test_huge_level_shortcut(self):
        self.assertEqual(depth_cost(config._MAX_LEVEL + 1), SEROTONIN_CAP + 1)
        self.assertEqual(depth_cost(10 ** 9), SEROTONIN_CAP + 1)

    def test_cache_consistent(self):
        self.assertEqual(depth_cost(40), depth_cost(40))

    def test_rejects_bad_level(self):
        for bad in (-1, True, False, 1.0, "5", None):
            with self.assertRaises(ValueError):
                depth_cost(bad)


class TestSerotoninTransport(unittest.TestCase):
    """Слой 8: серотонин обязан помещаться в 32-битный заголовок кадра."""

    def test_transport_max_is_32_bits(self):
        self.assertEqual(SEROTONIN_BITS, 32)
        self.assertEqual(SEROTONIN_TRANSPORT_MAX, (1 << 32) - 1)
        self.assertEqual(SEROTONIN_TRANSPORT_MAX, 4_294_967_295)

    def test_cap_fits_transport(self):
        # документированный потолок обязан влезать в 32-битный транспорт
        self.assertLessEqual(SEROTONIN_CAP, SEROTONIN_TRANSPORT_MAX)

    def test_check_accepts_in_range(self):
        for ok in (0, 1, DEFAULT_SEROTONIN, SEROTONIN_CAP, SEROTONIN_TRANSPORT_MAX):
            self.assertEqual(check_serotonin_transportable(ok), ok)

    def test_check_rejects_over_32_bits(self):
        for bad in (SEROTONIN_TRANSPORT_MAX + 1, 1 << 32, 1 << 64, 10 ** 100):
            with self.assertRaises(ValueError):
                check_serotonin_transportable(bad)

    def test_check_rejects_bad_type(self):
        for bad in (-1, True, False, 1.0, "1000", None):
            with self.assertRaises(ValueError):
                check_serotonin_transportable(bad)


if __name__ == "__main__":
    unittest.main()
