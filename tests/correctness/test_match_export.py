# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Этап 5: выдача Match наружу (convert.from_typhon) словарём-снимком {match, groups, groupdict, spans,
string} — полная копия нативными данными, без ссылок на наш Match. Pattern наружу НЕ отдаём. Обратно
как Match не ввозится (снаружи это просто словарь).
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError
from typhon_light.values import DANGER_convert as convert
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE

F = lambda: Serotonin(10 ** 7)


def export(pat, s):
    m = R._re_search(F(), RE, pat, s)
    return convert.from_typhon(F(), m)


class TestMatchExport(unittest.TestCase):
    def test_snapshot_shape(self):
        snap = export(r"(\d+)-(\d+)", "12-345")
        self.assertEqual(snap["match"], "12-345")
        self.assertEqual(snap["groups"], ["12", "345"])
        self.assertEqual(snap["groupdict"], {})
        self.assertEqual(snap["spans"], [(0, 6), (0, 2), (3, 6)])
        self.assertEqual(snap["string"], "12-345")

    def test_named_groups(self):
        snap = export(r"(?P<a>\d+)x(?P<b>\d+)", "1x2")
        self.assertEqual(snap["groupdict"], {"a": "1", "b": "2"})

    def test_non_participating_group(self):
        snap = export(r"(a)(b)?", "a")
        self.assertEqual(snap["groups"], ["a", None])
        self.assertEqual(snap["spans"], [(0, 1), (0, 1), (-1, -1)])

    def test_values_are_native(self):
        snap = export(r"(\d+)", "42")
        self.assertIs(type(snap), dict)
        self.assertIs(type(snap["groups"]), list)
        self.assertIs(type(snap["groupdict"]), dict)
        self.assertIs(type(snap["spans"]), list)
        self.assertIs(type(snap["spans"][0]), tuple)
        self.assertIs(type(snap["match"]), str)
        # никаких наших объектов наружу
        self.assertNotIsInstance(snap["match"], R.Match)

    def test_severed_no_live_reference(self):
        m = R._re_search(F(), RE, r"(\d+)", "42")
        snap = convert.from_typhon(F(), m)
        snap["groups"].append("injected")          # мутируем снимок
        snap["match"] = "tampered"
        # исходный Match не задет (снимок — копия)
        self.assertEqual(R._group_value(F(), m, 0), "42")
        self.assertEqual(R._group_value(F(), m, 1), "42")

    def test_match_inside_container(self):
        m = R._re_search(F(), RE, r"\d+", "7")
        out = convert.from_typhon(F(), [m, m])     # список с двумя ссылками на один Match
        self.assertIs(type(out), list)
        self.assertIs(type(out[0]), dict)
        self.assertEqual(out[0]["match"], "7")
        self.assertIs(out[0], out[1])              # тождество сохранено: один Match → один словарь

    def test_pattern_not_exported(self):
        p = R._re_compile(F(), RE, r"\d+")
        with self.assertRaises(TyphonError):
            convert.from_typhon(F(), p)            # Pattern наружу не отдаём

    def test_module_not_exported(self):
        with self.assertRaises(TyphonError):
            convert.from_typhon(F(), RE)           # сам модуль re наружу тоже нельзя


class TestExportDifferential(unittest.TestCase):
    """Снимок совпадает с настоящим re по всем полям."""
    def test_against_python(self):
        cases = [(r"(\d+)-(\d+)", "12-345"), (r"(?P<y>\w+)", "hello"),
                 (r"(a)(b)?(c)", "ac"), (r"\w+", "word"), (r"(.)(.)?", "z")]
        for pat, s in cases:
            snap = export(pat, s)
            pm = re.search(pat, s)
            ng = pm.re.groups
            self.assertEqual(snap["match"], pm.group(0), pat)
            self.assertEqual(snap["groups"], list(pm.groups()), pat)
            self.assertEqual(snap["groupdict"], pm.groupdict(), pat)
            self.assertEqual(snap["spans"], [pm.span(k) for k in range(ng + 1)], pat)
            self.assertEqual(snap["string"], s, pat)


if __name__ == "__main__":
    unittest.main()
