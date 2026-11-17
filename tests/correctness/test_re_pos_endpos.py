# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Этап 4: m[n] (группа квадратной скобкой), m.expand(шаблон), и окно поиска pos/endpos у Pattern-методов.
Ключевая тонкость pos/endpos — якоря: ^ срабатывает на РЕАЛЬНОМ начале строки (0), а не на pos;
$/\\b/потребление ограничены endpos. Невалидное окно pos>endpos → нет совпадения (единообразно).
Также проверяем исправленный пред-существующий баг: \\b и \\B на пустой строке — оба ложны.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.evaluator import run_source
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestGetItemAndExpand(unittest.TestCase):
    def test_getitem_numbered(self):
        self.assertEqual(run(r'tre.search("(a)(b)", "ab")[0]'), "ab")
        self.assertEqual(run(r'tre.search("(a)(b)", "ab")[2]'), "b")

    def test_getitem_named(self):
        self.assertEqual(run(r'tre.search("(?P<x>\\d+)", "42")["x"]'), "42")

    def test_getitem_differential(self):
        self.assertEqual(run(r'tre.search("(\\d+)-(\\d+)", "12-345")[1]'),
                         re.search(r"(\d+)-(\d+)", "12-345")[1])

    def test_expand(self):
        self.assertEqual(run(r'tre.search("(\\d+)x(\\d+)", "1x2").expand("\\2-\\1")'), "2-1")
        self.assertEqual(run(r'tre.search("(\\d+)x(\\d+)", "1x2").expand("\\2-\\1")'),
                         re.search(r"(\d+)x(\d+)", "1x2").expand(r"\2-\1"))


class TestPosEndpos(unittest.TestCase):
    def test_pos_start(self):
        # поиск 'a' с pos=2 в "xaxa" → найдёт 'a' на индексе 3
        self.assertEqual(run(r'tre.compile("a").search("xaxa", 2).start()'), 3)

    def test_caret_at_real_start_not_pos(self):
        # ^ матчит реальное начало (0), а не pos → с pos>0 не совпадёт
        self.assertEqual(run(r'bool(tre.compile("^a").search("aaa", 1))'), False)
        self.assertEqual(run(r'bool(tre.compile("^a").search("aaa", 0))'), True)

    def test_endpos_limits_consumption(self):
        # endpos ограничивает: 'c' за endpos не найти
        self.assertEqual(run(r'bool(tre.compile("c").search("abc", 0, 2))'), False)
        self.assertEqual(run(r'bool(tre.compile("c").search("abc", 0, 3))'), True)

    def test_dollar_at_endpos(self):
        # $ срабатывает на endpos (конец окна)
        self.assertEqual(run(r'bool(tre.compile("b$").search("abc", 0, 2))'), True)
        self.assertEqual(run(r'bool(tre.compile("b$").search("abc", 0, 3))'), False)

    def test_match_anchored_at_pos(self):
        self.assertEqual(run(r'bool(tre.compile("a").match("xa", 1))'), True)
        self.assertEqual(run(r'bool(tre.compile("a").match("xa", 0))'), False)

    def test_members_pos_endpos(self):
        self.assertEqual(run('m = tre.compile("a").search("xxax", 1, 4)\n[m.pos, m.endpos]'), [1, 4])

    def test_members_default_window(self):
        # без окна: pos=0, endpos=len
        self.assertEqual(run('m = tre.search("a", "xxa")\n[m.pos, m.endpos]'), [0, 3])

    def test_findall_window(self):
        self.assertEqual(run(r'tre.compile("\\w").findall("a b c", 0, 3)'),
                         re.compile(r"\w").findall("a b c", 0, 3))

    def test_finditer_window(self):
        src = ('res = []\nfor m in tre.compile("\\w").finditer("a b c", 0, 3):\n'
               '    res.append(m.start())\nres')
        self.assertEqual(run(src), [m.start() for m in re.compile(r"\w").finditer("a b c", 0, 3)])

    def test_pos_gt_endpos_no_match(self):
        # невалидное окно pos>endpos → нет совпадения (единообразно)
        self.assertEqual(run(r'bool(tre.compile("a*").search("aaa", 3, 1))'), False)
        self.assertEqual(run(r'bool(tre.compile("a*").match("aaa", 3, 1))'), False)


class TestWordBoundaryEmptyFix(unittest.TestCase):
    def test_boundary_empty_string(self):
        # пред-существующий баг: \B на "" давал совпадение; теперь оба (\b и \B) ложны — как в re
        self.assertEqual(run(r'bool(tre.search("\\b", ""))'), False)
        self.assertEqual(run(r'bool(tre.search("\\B", ""))'), False)
        self.assertEqual(bool(re.search(r"\b", "")), False)
        self.assertEqual(bool(re.search(r"\B", "")), False)

    def test_boundary_endpos_zero(self):
        # endpos=0 → логический конец совпал с началом → границы нет
        self.assertEqual(run(r'bool(tre.compile("\\B").search("abc", 0, 0))'), False)


class TestPosEndposDifferential(unittest.TestCase):
    """Сжатый дифференциал с настоящим re по валидным окнам (pos<=endpos)."""
    def _ok(self, m):
        return None if m is None else (m.caps[0], m.caps[1]) if hasattr(m, "caps") else (m.start(), m.end())

    def test_against_python(self):
        F = lambda: Serotonin(10 ** 7)
        pats = ["^a", "a$", r"\b\w+\b", r"\d+", r"\B", "a*", "(a)(b)?", r"\w$"]
        strs = ["abcabc", "a a a", "12a34", "", "  x  ", "x"]
        windows = [(0, None), (1, None), (0, 3), (2, 5), (1, 4), (2, 2), (0, 0), (0, 1), (1, 6)]
        for pat in pats:
            pp = re.compile(pat)
            tp = R._re_compile(F(), RE, pat)
            for s in strs:
                for (pos, ep) in windows:
                    n = len(s)
                    pp2 = max(0, min(pos, n)); ep2 = n if ep is None else max(0, min(ep, n))
                    if pp2 > ep2:
                        continue                                   # невалидное окно — осознанная дивергенция
                    args = (s, pos) if ep is None else (s, pos, ep)
                    for meth in ("search", "match", "fullmatch"):
                        ours = self._ok(getattr(R, "_p_" + meth)(F(), tp, *args))
                        theirs = self._ok(getattr(pp, meth)(*args))
                        self.assertEqual(ours, theirs,
                                         "%s %r %r %s" % (meth, pat, s, (pos, ep)))


if __name__ == "__main__":
    unittest.main()
