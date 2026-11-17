# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Покрытие трёх синтаксических возможностей: логическое `and`, логическое `or`, присваивание по индексу.

Это настоящие проверки семантики (а не заглушки ради счётчика): `and`/`or` возвращают операнд, как в
Python (короткое замыкание), присваивание по индексу меняет список и словарь на месте. Запуск —
внутрипроцессным ядром, поэтому аудит покрытия видит каждый исходник."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run

B = 10 ** 6


def val(src):
    r = run(src, B)
    assert r.ok, "не ок: %r -> %s" % (src, None if r.ok else r.error.kind)
    return r.value


class TestLogicalAnd(unittest.TestCase):
    def test_and_semantics(self):
        cases = [
            ("True and True", True),
            ("True and False", False),
            ("False and True", False),
            ("1 and 2", 2),                       # возвращает второй операнд
            ("0 and 2", 0),                       # короткое замыкание на ложном
            ("(1 < 2) and (3 < 4)", True),
            ("(1 > 2) and (3 < 4)", False),
            ("True and True and False", False),
        ]
        for src, expected in cases:
            self.assertEqual(val(src), expected, src)


class TestLogicalOr(unittest.TestCase):
    def test_or_semantics(self):
        cases = [
            ("False or True", True),
            ("True or False", True),
            ("False or False", False),
            ("0 or 5", 5),                        # возвращает второй операнд
            ("7 or 0", 7),                        # короткое замыкание на истинном
            ("(1 > 2) or (3 < 4)", True),
            ("(1 > 2) or (3 > 4)", False),
            ("False or False or True", True),
        ]
        for src, expected in cases:
            self.assertEqual(val(src), expected, src)


class TestSubscriptAssign(unittest.TestCase):
    def test_subscript_assign_semantics(self):
        cases = [
            ("a = [1, 2, 3]\na[0] = 9\na", [9, 2, 3]),
            ("a = [1, 2, 3]\na[2] = 0\na", [1, 2, 0]),
            ("a = [0, 0]\na[1] = 7\na[1]", 7),
            ("a = [1, 2, 3]\na[0] = a[2]\na", [3, 2, 3]),
            ("a = [5]\na[0] = a[0] + 1\na[0]", 6),
            ("d = {}\nd['k'] = 5\nd['k']", 5),     # присваивание по ключу словаря
            ("d = {}\nd[1] = 'x'\nd[1]", "x"),
            ("d = {'a': 1}\nd['a'] = 2\nd['a']", 2),
        ]
        for src, expected in cases:
            self.assertEqual(val(src), expected, src)


if __name__ == "__main__":
    unittest.main()
