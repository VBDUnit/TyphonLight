# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Статические методы типов (Фаза 2): float.fromhex, dict.fromkeys — сверка с Python + ошибки + DoS.

dict.fromkeys сравниваем в самом языке (== над словарями — порядконезависимо)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9


class TestFloatFromhex(unittest.TestCase):
    def test_values(self):
        cases = [
            ("float.fromhex('0x1.8p3')", float.fromhex("0x1.8p3")),
            ("float.fromhex('ff')", float.fromhex("ff")),
            ("float.fromhex('0x10')", float.fromhex("0x10")),
            ("float.fromhex('-0x1.0p-1')", float.fromhex("-0x1.0p-1")),
        ]
        for src, exp in cases:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp)

    def test_roundtrip_with_hex_method(self):
        # x.hex() затем float.fromhex(...) должно вернуть x
        r = run("float.fromhex((2.5).hex())", B)
        self.assertTrue(r.ok, "" if r.ok else r.error.kind)
        self.assertEqual(r.value, 2.5)

    def test_errors(self):
        self.assertEqual(run("float.fromhex('zzz')", B).error.kind, ErrorKind.VALUE)
        self.assertEqual(run("float.fromhex(5)", B).error.kind, ErrorKind.TYPE)
        self.assertEqual(run("float.fromhex('1', '2')", B).error.kind, ErrorKind.TYPE)  # лишний аргумент


class TestDictFromkeys(unittest.TestCase):
    def test_values(self):
        # сравнение в языке: результат == ожидаемый словарь
        oks = [
            "dict.fromkeys(['a', 'b']) == {'a': None, 'b': None}",
            "dict.fromkeys(['a', 'b'], 0) == {'a': 0, 'b': 0}",
            "dict.fromkeys(['a', 'a', 'b']) == {'a': None, 'b': None}",   # дедуп
            "dict.fromkeys([]) == {}",
            "dict.fromkeys([1, 2, 3], 'x') == {1: 'x', 2: 'x', 3: 'x'}",
        ]
        for src in oks:
            with self.subTest(src):
                r = run(src, B)
                self.assertTrue(r.ok, "%s: %s" % (src, "" if r.ok else r.error.kind))
                self.assertIs(r.value, True, "%s -> %r" % (src, r.value))

    def test_unhashable_key_errors(self):
        # ключ-список → TYPE (как питоновская «unhashable type»; та же ошибка, что у литерала {[1]: 2}).
        # Единая точка валидации ключа во всём движке.
        r = run("dict.fromkeys([[1]])", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TYPE)


class TestStaticsDoS(unittest.TestCase):
    def test_fromkeys_huge_burns(self):
        # огромный итерируемый-вход → заряд ∝ числу ключей → выгорание (а не построение гигантского словаря)
        r = run("dict.fromkeys(n)", 100000, inputs={"n": list(range(10_000_000))})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
