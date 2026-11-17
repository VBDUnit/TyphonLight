# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты хост-поверхности `tre` — защищённого регекса через песочницу.

Здесь проверяется ОБЁРТКА (а не движок — его корректность против Python покрыта внутриязыковыми тестами):
схема имён (привычное имя — значение, _extended — RunResult, _async — асинхронно), материализация
finditer в список снимков, бросок TyphonError у базовых форм против RunResult у _extended, выгорание,
флаг DANGER_run_in_current_process, синонимы _extended_async / _async_extended."""

import asyncio
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import typhon_light
from typhon_light import tre, RunResult, TyphonError, ErrorKind
from typhon_light.api import _shutdown


class _Base(unittest.TestCase):
    def tearDown(self):
        _shutdown()


class TestValueForm(_Base):
    def test_search_snapshot(self):
        m = tre.search(r"(\d+)", "abc123")
        self.assertEqual(m["match"], "123")
        self.assertEqual(m["groups"], ["123"])

    def test_no_match_is_none(self):
        self.assertIsNone(tre.search("z", "abc"))

    def test_match_and_fullmatch(self):
        self.assertEqual(tre.match(r"\d+", "12ab")["match"], "12")
        self.assertIsNone(tre.match(r"\d+", "ab12"))            # match только с начала
        self.assertEqual(tre.fullmatch(r"\d+", "123")["match"], "123")
        self.assertIsNone(tre.fullmatch(r"\d+", "12a"))

    def test_findall_sub_subn_split_escape(self):
        self.assertEqual(tre.findall(r"\d", "a1b2"), ["1", "2"])
        self.assertEqual(tre.sub(r"\d", "X", "a1b2"), "aXbX")
        self.assertEqual(tre.subn(r"\d", "X", "a1b2"), ("aXbX", 2))
        self.assertEqual(tre.split(r",", "a,b,c"), ["a", "b", "c"])
        self.assertEqual(tre.escape("a.b*c"), r"a\.b\*c")

    def test_optional_count_and_maxsplit(self):
        self.assertEqual(tre.sub(r"\d", "X", "a1b2c3", 2), "aXbXc3")       # count=2
        self.assertEqual(tre.split(r",", "a,b,c,d", 2), ["a", "b", "c,d"]) # maxsplit=2


class TestFinditerMaterialized(_Base):
    def test_returns_list_of_snapshots(self):
        items = tre.finditer(r"\d", "a1b2c3")
        self.assertIsInstance(items, list)                     # ленивый поток материализован
        self.assertEqual(len(items), 3)
        self.assertEqual([it["match"] for it in items], ["1", "2", "3"])


class TestExtendedForm(_Base):
    def test_extended_is_runresult(self):
        r = tre.search_extended(r"\d+", "abc123")
        self.assertIsInstance(r, RunResult)
        self.assertTrue(r.ok)
        self.assertEqual(r.value["match"], "123")

    def test_extended_does_not_raise_on_error(self):
        r = tre.search_extended(r"(", "x")                     # незакрытая группа
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.SYNTAX)


class TestRaisingForm(_Base):
    def test_base_raises_on_bad_pattern(self):
        with self.assertRaises(TyphonError) as cm:
            tre.search(r"(", "x")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_base_raises_on_burnout(self):
        with self.assertRaises(TyphonError) as cm:
            tre.findall(r"a", "a" * 100000, serotonin=50)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestAsyncForms(_Base):
    def test_async_value(self):
        m = asyncio.run(tre.search_async(r"\d+", "x42"))
        self.assertEqual(m["match"], "42")

    def test_async_extended_both_orders(self):
        a = asyncio.run(tre.search_extended_async(r"\d+", "x42"))
        b = asyncio.run(tre.search_async_extended(r"\d+", "x42"))
        self.assertIsInstance(a, RunResult)
        self.assertIsInstance(b, RunResult)
        self.assertTrue(a.ok and b.ok)
        self.assertEqual(a.value["match"], b.value["match"])

    def test_async_base_raises(self):
        with self.assertRaises(TyphonError):
            asyncio.run(tre.search_async(r"(", "x"))


class TestDangerFlag(_Base):
    def test_current_process(self):
        m = tre.search(r"\d+", "x9", DANGER_run_in_current_process=True)
        self.assertEqual(m["match"], "9")

    def test_current_process_extended(self):
        r = tre.findall_extended(r"\d", "a1b2", DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, ["1", "2"])


class TestNamingScheme(_Base):
    def test_synonym_identity(self):
        # оба порядка слов — один и тот же объект-функция
        self.assertIs(tre.search_async_extended, tre.search_extended_async)

    def test_all_names_present(self):
        for fn in ["search", "match", "fullmatch", "findall", "finditer",
                   "sub", "subn", "split", "escape"]:
            for suffix in ["", "_extended", "_async", "_extended_async", "_async_extended"]:
                self.assertTrue(hasattr(tre, fn + suffix), fn + suffix)

    def test_missing_required_arg_is_type_error(self):
        with self.assertRaises(TypeError):
            tre.search(r"\d+")                                 # нет text


if __name__ == "__main__":
    unittest.main()
