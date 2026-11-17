# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
m.lastindex — номер ПОСЛЕДНЕЙ ЗАКРЫТОЙ захватывающей группы (не наибольший номер!), m.lastgroup — её
имя или None. Реализовано движковой пометкой SETLAST (откатываемой при бэктрекинге). Сверка с Python re,
включая каверзные вложенные группы: ((a)(b)) → lastindex 1, а (a)(b) → 2.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.evaluator import run_source


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestLastIndexGroup(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(run(r'tre.search("(a)(b)", "ab").lastindex'), 2)
        self.assertEqual(run(r'tre.search("(a)b", "ab").lastindex'), 1)

    def test_nested_outer_closes_last(self):
        # ((a)(b)): внешняя группа 1 закрывается ПОСЛЕ вложенных → lastindex 1 (как в Python)
        self.assertEqual(run(r'tre.search("((a)(b))", "ab").lastindex'), 1)
        self.assertEqual(run(r'tre.search("((ab))", "ab").lastindex'), 1)

    def test_no_group_matched(self):
        self.assertEqual(run(r'tre.search("abc", "abc").lastindex'), None)

    def test_optional_group_skipped(self):
        # (a)(b)? на "a": вторая не участвовала → последняя закрытая = 1
        self.assertEqual(run(r'tre.search("(a)(b)?", "a").lastindex'), 1)

    def test_alternation(self):
        self.assertEqual(run(r'tre.search("(a)|(b)", "b").lastindex'), 2)

    def test_lastgroup_named(self):
        self.assertEqual(run(r'tre.search("(?P<x>a)(?P<y>b)", "ab").lastgroup'), "y")

    def test_lastgroup_unnamed_is_none(self):
        self.assertEqual(run(r'tre.search("(?P<x>a)(b)", "ab").lastgroup'), None)

    def test_lastgroup_none_when_no_group(self):
        self.assertEqual(run(r'tre.search("abc", "abc").lastgroup'), None)

    def test_backtracking_restores_lastindex(self):
        # при откате lastindex должен откатываться вместе с захватами
        self.assertEqual(run(r'tre.search("(a)(b)c", "ababc").lastindex'),
                         re.search(r"(a)(b)c", "ababc").lastindex)


class TestLastIndexDifferential(unittest.TestCase):
    def test_against_python(self):
        F = lambda: Serotonin(10 ** 7)
        from typhon_light.values import DANGER_regex as R
        from typhon_light.values.DANGER_regex import RE_MODULE as RE
        pats = ["(a)b", "((a)(b))", "(a)(b)", "(a)|(b)", "(a)(b)?", "(a)?(b)",
                "(a)(b)(c)", "((a)b)c", "(a(b(c)))", "(a|b)+", "(?P<x>a)(?P<y>b)",
                "(?=(a))a", "(a)(?=(b))b", "((a)|(b))+", "(\\d)(\\d)?"]
        strs = ["ab", "abc", "a", "b", "aa", "abab", "12", "1", "c", "", "abcabc"]
        for pat in pats:
            pp = re.compile(pat)
            tp = R._re_compile(F(), RE, pat)
            for s in strs:
                ours = R._do_search(F(), tp.program, tp.source, s)
                theirs = pp.search(s)
                if theirs is None:
                    self.assertIsNone(ours, (pat, s))
                    continue
                self.assertIsNotNone(ours, (pat, s))
                self.assertEqual(ours.lastindex, theirs.lastindex, "lastindex %r %r" % (pat, s))
                self.assertEqual(R._m_member_lastgroup(F(), ours), theirs.lastgroup,
                                 "lastgroup %r %r" % (pat, s))


if __name__ == "__main__":
    unittest.main()
