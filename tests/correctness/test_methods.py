# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности методов («точка», слой 2). Безобидные входы, сверка с Python."""

import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_ops as ops
from tests.correctness._dicthelp import td, dnat


def F(serotonin=10 ** 9):
    return Serotonin(serotonin)


def call(value, name, *args):
    """Разрешить метод через границу и вызвать с новым серотонином."""
    m = ops.resolve_method(F(), value, name)
    return m(F(), list(args), {})


class TestStringMethods(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(call("Abc", "upper"), "ABC")
        self.assertEqual(call("Abc", "lower"), "abc")
        self.assertEqual(call("  x  ", "strip"), "x")
        self.assertEqual(call("a,b,c", "split", ","), ["a", "b", "c"])
        self.assertEqual(call("a b c", "split"), ["a", "b", "c"])
        self.assertEqual(call(",", "join", ["a", "b"]), "a,b")
        self.assertEqual(call("aXbXc", "replace", "X", "-"), "a-b-c")
        self.assertEqual(call("abcabc", "find", "c"), 2)
        self.assertEqual(call("abcabc", "count", "bc"), 2)
        self.assertTrue(call("hello", "startswith", "he"))
        self.assertTrue(call("hello", "endswith", "lo"))
        self.assertTrue(call("123", "isdigit"))
        self.assertFalse(call("12a", "isdigit"))

    def test_join_rejects_non_string(self):
        with self.assertRaises(TyphonError):
            call(",", "join", ["a", 1])

    def test_split_empty_sep(self):
        with self.assertRaises(TyphonError):
            call("ab", "split", "")


class TestListMethods(unittest.TestCase):
    def test_mutating(self):
        lst = [1, 2, 3]
        self.assertIsNone(call(lst, "append", 4))
        self.assertEqual(lst, [1, 2, 3, 4])
        self.assertEqual(call(lst, "pop"), 4)
        self.assertEqual(lst, [1, 2, 3])
        call(lst, "insert", 0, 9)
        self.assertEqual(lst, [9, 1, 2, 3])
        call(lst, "reverse")
        self.assertEqual(lst, [3, 2, 1, 9])
        call(lst, "extend", [7, 8])
        self.assertEqual(lst, [3, 2, 1, 9, 7, 8])

    def test_search(self):
        lst = [10, 20, 30, 20]
        self.assertEqual(call(lst, "index", 20), 1)
        self.assertEqual(call(lst, "count", 20), 2)
        call(lst, "remove", 20)
        self.assertEqual(lst, [10, 30, 20])
        with self.assertRaises(TyphonError):
            call(lst, "index", 999)

    def test_sort(self):
        lst = [3, 1, 2, 10, 5]
        call(lst, "sort")
        self.assertEqual(lst, [1, 2, 3, 5, 10])
        slst = ["banana", "apple", "cherry"]
        call(slst, "sort")
        self.assertEqual(slst, ["apple", "banana", "cherry"])

    def test_pop_empty(self):
        with self.assertRaises(TyphonError) as c:
            call([], "pop")
        self.assertEqual(c.exception.kind, ErrorKind.INDEX)


class TestDictMethods(unittest.TestCase):
    def test_views_as_lists(self):
        d = td([("a", 1), ("b", 2)])
        self.assertEqual(call(d, "keys"), ["a", "b"])
        self.assertEqual(call(d, "values"), [1, 2])
        self.assertEqual(call(d, "items"), [("a", 1), ("b", 2)])

    def test_get_pop_update(self):
        d = td([("a", 1)])
        self.assertEqual(call(d, "get", "a"), 1)
        self.assertIsNone(call(d, "get", "z"))
        self.assertEqual(call(d, "get", "z", 42), 42)
        call(d, "update", td([("b", 2)]))
        self.assertEqual(dnat(d), {"a": 1, "b": 2})
        self.assertEqual(call(d, "pop", "a"), 1)
        self.assertEqual(dnat(d), {"b": 2})
        with self.assertRaises(TyphonError) as c:
            call(d, "pop", "нет")
        self.assertEqual(c.exception.kind, ErrorKind.KEY)

    def test_setdefault(self):
        d = td([("a", 1)])
        self.assertEqual(call(d, "setdefault", "a", 9), 1)
        self.assertEqual(call(d, "setdefault", "b", 9), 9)
        self.assertEqual(dnat(d), {"a": 1, "b": 9})


class TestTupleMethods(unittest.TestCase):
    def test_count_index(self):
        t = (1, 2, 2, 3)
        self.assertEqual(call(t, "count", 2), 2)
        self.assertEqual(call(t, "index", 3), 3)
        # у кортежа нет мутирующих методов
        with self.assertRaises(TyphonError):
            ops.resolve_method(F(), t, "append")


if __name__ == "__main__":
    unittest.main()
