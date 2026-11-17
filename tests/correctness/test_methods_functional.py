# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Функциональная корректность методов (слой 2): каждый метод из белого списка даёт ТОТ ЖЕ
результат (и то же изменение контейнера), что одноимённый метод Python, на честных входах.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError
from typhon_light.values import DANGER_ops as ops
from tests.correctness._dicthelp import td, dnat


def F():
    return Serotonin(10 ** 8)


def call(value, name, *args):
    m = ops.resolve_method(F(), value, name)
    return m(F(), list(args), {})


class TestStringMethods(unittest.TestCase):
    def _same(self, s, name, *args):
        self.assertEqual(call(s, name, *args), getattr(s, name)(*args))

    def test_case(self):
        for s in ["Hello", "ПРИВЕТ мир", "", "123abcDEF"]:
            self._same(s, "upper")
            self._same(s, "lower")

    def test_strip(self):
        for s in ["  hi  ", "\t x \n", "xxhixx", "no"]:
            self._same(s, "strip")
            self._same(s, "lstrip")
            self._same(s, "rstrip")
        self._same("xxhixx", "strip", "x")

    def test_split(self):
        self._same("a b c", "split")
        self._same("a,b,c", "split", ",")
        self._same("  a  b  ", "split")
        self._same("a--b--c", "split", "--")

    def test_join(self):
        self._same(",", "join", ["a", "b", "c"])
        self._same("", "join", ["x", "y"])
        self._same("-", "join", [])

    def test_replace(self):
        self._same("aaa", "replace", "a", "b")
        self._same("hello world", "replace", "o", "0")
        self._same("abc", "replace", "x", "y")

    def test_predicates(self):
        for s in ["abc", "123", "a1b2", "   ", "", "Привет"]:
            self._same(s, "isdigit")
            self._same(s, "isalpha")
            self._same(s, "isspace")

    def test_search(self):
        self._same("hello", "startswith", "he")
        self._same("hello", "endswith", "lo")
        self._same("hello", "find", "l")
        self._same("hello", "find", "z")     # -1
        self._same("banana", "count", "a")


class TestListMethods(unittest.TestCase):
    def _same_mutation(self, base, name, *args):
        typ = list(base)
        py = list(base)
        tr = call(typ, name, *args)
        pr = getattr(py, name)(*args)
        self.assertEqual(typ, py, "контейнер изменён иначе")
        self.assertEqual(tr, pr, "возврат иной")

    def test_append_insert_extend(self):
        self._same_mutation([1, 2, 3], "append", 4)
        self._same_mutation([1, 2, 3], "insert", 1, 99)
        self._same_mutation([1, 2], "extend", [3, 4, 5])

    def test_pop(self):
        self._same_mutation([1, 2, 3], "pop")
        self._same_mutation([1, 2, 3], "pop", 0)
        self._same_mutation([1, 2, 3], "pop", -2)

    def test_index_count(self):
        self._same_mutation([1, 2, 2, 3], "index", 2)
        self._same_mutation([1, 2, 2, 3], "count", 2)

    def test_remove_reverse(self):
        self._same_mutation([1, 2, 3, 2], "remove", 2)
        self._same_mutation([1, 2, 3], "reverse")

    def test_sort(self):
        self._same_mutation([3, 1, 2], "sort")
        self._same_mutation(["b", "a", "c"], "sort")
        self._same_mutation([1.5, -2.0, 0.0], "sort")

    def test_clear_copy(self):
        self._same_mutation([1, 2, 3], "clear")
        self._same_mutation([1, 2, 3], "copy")


class TestTupleMethods(unittest.TestCase):
    def test_count_index(self):
        t = (1, 2, 2, 3)
        self.assertEqual(call(t, "count", 2), t.count(2))
        self.assertEqual(call(t, "index", 3), t.index(3))


class TestDictMethods(unittest.TestCase):
    def test_views_as_lists(self):
        d = {"a": 1, "b": 2, "c": 3}
        self.assertEqual(call(td(d.items()), "keys"), list(d.keys()))
        self.assertEqual(call(td(d.items()), "values"), list(d.values()))
        self.assertEqual(call(td(d.items()), "items"), list(d.items()))

    def test_get(self):
        d = {"a": 1}
        self.assertEqual(call(td(d.items()), "get", "a"), d.get("a"))
        self.assertEqual(call(td(d.items()), "get", "z"), d.get("z"))
        self.assertEqual(call(td(d.items()), "get", "z", 0), d.get("z", 0))

    def test_pop(self):
        typ = td([("a", 1), ("b", 2)])
        py = {"a": 1, "b": 2}
        self.assertEqual(call(typ, "pop", "a"), py.pop("a"))
        self.assertEqual(dnat(typ), py)
        self.assertEqual(call(typ, "pop", "z", 99), py.pop("z", 99))

    def test_update_setdefault(self):
        typ = td([("a", 1)])
        py = {"a": 1}
        call(typ, "update", td([("b", 2)]))
        py.update({"b": 2})
        self.assertEqual(dnat(typ), py)
        self.assertEqual(call(typ, "setdefault", "c", 3), py.setdefault("c", 3))
        self.assertEqual(dnat(typ), py)

    def test_clear_copy(self):
        self.assertEqual(dnat(call(td([("a", 1)]), "copy", )), {"a": 1})
        d = td([("a", 1)])
        call(d, "clear")
        self.assertEqual(dnat(d), {})


if __name__ == "__main__":
    unittest.main()
