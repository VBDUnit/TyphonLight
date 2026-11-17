# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Этап 3: tre.finditer теперь ЛЕНИВЫЙ односторонний поток находок (как zip), а не готовый список.
Проверяем: обход циклом в языке, материализацию через list(), дифференциал с Python по позициям/группам,
поэлементный стресс (большой поток при малом серотонине умирает), отсутствие длины/индекса напрямую.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestFinditerLazy(unittest.TestCase):
    def test_for_loop_counts(self):
        src = 'n = 0\nfor m in tre.finditer("\\w", "abc"):\n    n = n + 1\nn'
        self.assertEqual(run(src), 3)

    def test_for_loop_collect_groups(self):
        src = 'res = []\nfor m in tre.finditer("\\w", "abc"):\n    res.append(m.group(0))\nres'
        self.assertEqual(run(src), ["a", "b", "c"])

    def test_list_materialize_and_index(self):
        src = 'ms = list(tre.finditer("\\w", "abc"))\nms[1].group(0)'
        self.assertEqual(run(src), "b")

    def test_differential_positions_and_groups(self):
        cases = [(r"\w", "abc"), ("a*", "baaab"), (r"(\d)(\d)", "12 34 56"),
                 ("x", "yyy"), (r"\b\w+\b", "one two three")]
        for pat, s in cases:
            src = ('res = []\nfor m in tre.finditer(%r, %r):\n'
                   '    res.append([m.start(), m.end(), m.group(0)])\nres' % (pat, s))
            ours = run(src)
            theirs = [[m.start(), m.end(), m.group(0)] for m in re.finditer(pat, s)]
            self.assertEqual(ours, theirs, "finditer %r %r" % (pat, s))

    def test_no_length_directly(self):
        # как у питон-итератора: длины напрямую нет (материализуй через list())
        with self.assertRaises(TyphonError):
            run(r'len(tre.finditer("a", "aaa"))')

    def test_serotonin_stressed_per_element(self):
        big = "a" * 200
        # маленький серотонин: поток списывает за каждый элемент → не дотянет до конца
        with self.assertRaises(TyphonError) as cm:
            run('list(tre.finditer("a", "%s"))' % big, serotonin=300)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)
        # большой серотонин: все 200 находок собираются
        self.assertEqual(run('len(list(tre.finditer("a", "%s")))' % big), 200)

    def test_flags_work_on_finditer(self):
        # рантайм-флаги действуют и на ленивый поток
        src = 'res = []\nfor m in tre.finditer("a", "aAaA", flags=tre.I):\n    res.append(m.group(0))\nres'
        self.assertEqual(run(src), ["a", "A", "a", "A"])

    def test_pattern_finditer_also_lazy(self):
        src = 'p = tre.compile("\\d")\nn = 0\nfor m in p.finditer("a1b2c3"):\n    n = n + 1\nn'
        self.assertEqual(run(src), 3)


if __name__ == "__main__":
    unittest.main()
