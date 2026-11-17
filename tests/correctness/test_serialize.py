# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты слоя 8: упаковка/распаковка значений в байты (DANGER_serialize).

Проверяем: «упаковал → распаковал → то же самое» на все типы; сохранение топологии (общие ссылки и
циклы); трату серотонина и выгорание; отказ на недопустимом типе; и жёсткую защиту распаковщика от
битых/враждебных байтов (чистый отказ, без падения и зависания)."""

import decimal
import math
import struct
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_serialize as S

BIG = 100_000_000


def roundtrip(value, budget=BIG):
    """Упаковать и распаковать на щедром серотонине, вернуть результат."""
    data = S.pack(Serotonin(budget), value)
    return S.unpack(Serotonin(budget), data)


class TestRoundTripScalars(unittest.TestCase):
    def test_none(self):
        self.assertIsNone(roundtrip(None))

    def test_bool(self):
        self.assertIs(roundtrip(True), True)
        self.assertIs(roundtrip(False), False)

    def test_int_small(self):
        for n in (0, 1, -1, 42, -42, 255, 256, -256):
            self.assertEqual(roundtrip(n), n)

    def test_int_huge(self):
        for n in (10 ** 100, -(10 ** 100), 1 << 500, -(1 << 500)):
            self.assertEqual(roundtrip(n), n)

    def test_float(self):
        for x in (0.0, -0.0, 1.5, -3.25, 1e300, -1e-300):
            self.assertEqual(roundtrip(x), x)

    def test_float_special(self):
        self.assertEqual(roundtrip(float("inf")), float("inf"))
        self.assertEqual(roundtrip(float("-inf")), float("-inf"))
        self.assertTrue(math.isnan(roundtrip(float("nan"))))

    def test_str(self):
        for s in ("", "abc", "привет", "日本語", "x" * 1000, "\x00\n\t"):
            self.assertEqual(roundtrip(s), s)

    def test_bytes(self):
        for b in (b"", b"abc", b"\x00\xff\x10", bytes(range(256)), b"x" * 1000):
            got = roundtrip(b)
            self.assertEqual(got, b)
            self.assertIs(type(got), bytes)

    def test_decimal_finite(self):
        for d in ("0", "1", "-1", "1.23", "-0.001", "123456789.987654321", "1E+30", "1E-30"):
            self.assertEqual(roundtrip(decimal.Decimal(d)), decimal.Decimal(d))

    def test_decimal_special(self):
        self.assertEqual(roundtrip(decimal.Decimal("Infinity")), decimal.Decimal("Infinity"))
        self.assertEqual(roundtrip(decimal.Decimal("-Infinity")), decimal.Decimal("-Infinity"))
        self.assertTrue(roundtrip(decimal.Decimal("NaN")).is_nan())
        self.assertTrue(roundtrip(decimal.Decimal("sNaN")).is_snan())


class TestRoundTripContainers(unittest.TestCase):
    def test_list(self):
        self.assertEqual(roundtrip([1, 2, 3]), [1, 2, 3])
        self.assertEqual(roundtrip([]), [])

    def test_tuple(self):
        self.assertEqual(roundtrip((1, "a", None)), (1, "a", None))
        self.assertEqual(roundtrip(()), ())

    def test_dict(self):
        d = {"a": 1, 2: "b", (3, 4): [5, 6]}
        self.assertEqual(roundtrip(d), d)
        self.assertEqual(roundtrip({}), {})

    def test_nested(self):
        v = {"list": [1, [2, [3, {}]]], "tuple": (1, (2, (3,))), "mix": [{"k": (1, 2)}]}
        self.assertEqual(roundtrip(v), v)

    def test_types_preserved(self):
        out = roundtrip([(1, 2), [3, 4]])
        self.assertIsInstance(out[0], tuple)
        self.assertIsInstance(out[1], list)

    def test_set(self):
        for v in (set(), {1, 2, 3}, {"a", "b"}, {(1, 2), (3, 4)}, {1, "a", (2, 3), 4.5}):
            got = roundtrip(v)
            self.assertEqual(got, v)
            self.assertIs(type(got), set)
        nested = {"k": {1, 2, 3}, "n": [{4, 5}], "t": ({6, 7},)}   # множества внутри структур
        self.assertEqual(roundtrip(nested), nested)


class TestTopology(unittest.TestCase):
    def test_shared_object_stays_shared(self):
        inner = [1, 2]
        v = [inner, inner]               # один и тот же объект из двух мест
        out = roundtrip(v)
        self.assertEqual(out, [[1, 2], [1, 2]])
        self.assertIs(out[0], out[1])    # после распаковки — снова один объект

    def test_shared_dict(self):
        shared = {"x": 1}
        out = roundtrip({"a": shared, "b": shared})
        self.assertIs(out["a"], out["b"])

    def test_shared_tuple(self):
        t = (1, 2, 3)
        out = roundtrip([t, t])
        self.assertIs(out[0], out[1])

    def test_shared_set(self):
        shared = {7, 8}
        out = roundtrip([shared, shared])           # один объект-множество из двух мест
        self.assertIs(out[0], out[1])               # после распаковки — снова один объект

    def test_cycle_list_in_itself(self):
        v = []
        v.append(v)                      # список лежит сам в себе
        out = roundtrip(v)
        self.assertEqual(len(out), 1)
        self.assertIs(out[0], out)       # цикл сохранён

    def test_cycle_through_dict(self):
        d = {}
        d["self"] = d
        out = roundtrip(d)
        self.assertIs(out["self"], out)

    def test_mutual_cycle(self):
        a = []
        b = [a]
        a.append(b)                      # a→b→a
        out = roundtrip(a)
        self.assertIs(out[0][0], out)


class TestSerotonin(unittest.TestCase):
    def test_pack_spends(self):
        s = Serotonin(BIG)
        S.pack(s, [1, 2, 3, "hello"])
        self.assertLess(s.remaining, BIG)

    def test_unpack_spends(self):
        data = S.pack(Serotonin(BIG), [1, 2, 3, "hello"])
        s = Serotonin(BIG)
        S.unpack(s, data)
        self.assertLess(s.remaining, BIG)

    def test_pack_burnout_on_big(self):
        with self.assertRaises(TyphonError) as cm:
            S.pack(Serotonin(10), "x" * 100000)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_unpack_burnout_on_big(self):
        data = S.pack(Serotonin(BIG), list(range(5000)))
        with self.assertRaises(TyphonError) as cm:
            S.unpack(Serotonin(10), data)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


def _pat(n):
    """Детерминированный непростой бинарь длины ровно n: покрывает все 256 значений, воспроизводим."""
    return bytes((i * 73 + 19) & 0xFF for i in range(n))


# длины с подвохом: степени двойки ±1, простые, длинные хвосты — ровные числа маскируют ошибки границ
_TRICKY_SIZES = [1, 3, 7, 13, 17, 31, 63, 65, 127, 128, 129, 200, 255, 257,
                 500, 511, 513, 1000, 1023, 1025, 2000, 2048, 3000, 4097, 5000]


class TestRoundTripBytesSizes(unittest.TestCase):
    """Байты через упаковку: нестандартные длины, много разноразмерных записей, КБ-объёмы."""

    def test_nonround_single_sizes(self):
        for n in _TRICKY_SIZES:
            b = _pat(n)
            got = roundtrip(b)
            self.assertEqual(got, b, "длина %d" % n)
            self.assertIs(type(got), bytes)
            self.assertEqual(len(got), n)

    def test_many_records_of_different_sizes(self):
        # один пакет — много байт-записей разной длины подряд (список)
        mixed = [_pat(n) for n in _TRICKY_SIZES]
        self.assertEqual(roundtrip(mixed), mixed)

    def test_nested_bytes_keys_and_values(self):
        # байты разного размера и в ключах, и в значениях, вперемешку с другими типами
        d = {_pat(7): _pat(1000), _pat(255): [_pat(3), _pat(4097)], "m": (_pat(513),)}
        self.assertEqual(roundtrip(d), d)

    def test_multi_kilobyte_payloads(self):
        for n in (2048, 3000, 5000):
            b = _pat(n)
            self.assertEqual(roundtrip(b), b, "%d Б" % n)

    def test_length_gating_burns(self):
        big = _pat(5000)
        with self.assertRaises(TyphonError) as cm:          # скудного счётчика не хватит на 5000 байт
            S.pack(Serotonin(1000), big)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)
        self.assertEqual(roundtrip(big, budget=10 ** 6), big)  # достаточного — хватает


class TestPackRejects(unittest.TestCase):
    def test_rejects_frozenset(self):
        with self.assertRaises(TyphonError) as cm:
            S.pack(Serotonin(BIG), frozenset([1, 2, 3]))
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_rejects_bytearray(self):
        with self.assertRaises(TyphonError) as cm:
            S.pack(Serotonin(BIG), bytearray(b"raw"))
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_rejects_object(self):
        with self.assertRaises(TyphonError) as cm:
            S.pack(Serotonin(BIG), object())
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


def _u32(n):
    return struct.pack(">I", n)


class TestUnpackHardening(unittest.TestCase):
    """Битые/враждебные байты → чистый PROTOCOL_VIOLATION, без падения и зависания."""

    def _expect_violation(self, data):
        with self.assertRaises(TyphonError) as cm:
            S.unpack(Serotonin(BIG), data)
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_not_bytes(self):
        self._expect_violation("строка, а не байты")

    def test_empty(self):
        self._expect_violation(b"")

    def test_truncated_header(self):
        self._expect_violation(b"\x00\x01")

    def test_bad_magic_start(self):
        self._expect_violation(_u32(0xDEADBEEF) + _u32(1) + bytes([S._T_NONE]) + _u32(0) + _u32(S.MAGIC_END))

    def test_zero_count(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(0))

    def test_count_too_big(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(1_000_000) + bytes([S._T_NONE]))

    def test_unknown_tag(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(1) + bytes([99]) + _u32(0) + _u32(S.MAGIC_END))

    def test_str_lying_length(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(1) + bytes([S._T_STR]) + _u32(1000) + b"hi")

    def test_int_lying_length(self):
        self._expect_violation(
            _u32(S.MAGIC_START) + _u32(1) + bytes([S._T_INT]) + bytes([0]) + _u32(1000) + b"x")

    def test_list_children_lying(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(1) + bytes([S._T_LIST]) + _u32(1000))

    def test_index_out_of_range(self):
        # одна запись — список с ребёнком №5, но запись всего одна
        data = (_u32(S.MAGIC_START) + _u32(1) + bytes([S._T_LIST]) + _u32(1) + _u32(5)
                + _u32(0) + _u32(S.MAGIC_END))
        self._expect_violation(data)

    def test_broken_tuple_cycle(self):
        # два кортежа, ссылающихся друг на друга — собрать невозможно
        data = (_u32(S.MAGIC_START) + _u32(2)
                + bytes([S._T_TUPLE]) + _u32(1) + _u32(1)
                + bytes([S._T_TUPLE]) + _u32(1) + _u32(0)
                + _u32(0) + _u32(S.MAGIC_END))
        self._expect_violation(data)

    def test_no_magic_end(self):
        self._expect_violation(_u32(S.MAGIC_START) + _u32(1) + bytes([S._T_NONE]) + _u32(0) + _u32(0xBADBAD))

    def test_trailing_bytes(self):
        valid = _u32(S.MAGIC_START) + _u32(1) + bytes([S._T_NONE]) + _u32(0) + _u32(S.MAGIC_END)
        self._expect_violation(valid + b"\x00")

    def test_root_out_of_range(self):
        self._expect_violation(
            _u32(S.MAGIC_START) + _u32(1) + bytes([S._T_NONE]) + _u32(7) + _u32(S.MAGIC_END))

    def test_manual_valid_stream_ok(self):
        # контроль: вручную собранный валидный поток действительно распаковывается
        valid = _u32(S.MAGIC_START) + _u32(1) + bytes([S._T_NONE]) + _u32(0) + _u32(S.MAGIC_END)
        self.assertIsNone(S.unpack(Serotonin(BIG), valid))


if __name__ == "__main__":
    unittest.main()
