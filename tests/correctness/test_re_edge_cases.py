# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Краевые тесты текущего состояния движка регекса: отматываемая рекурсия ((?R)/(?N)/(?&имя)) и юникод-классы (\\p{...}).
Проверяются: чистые ошибки компиляции, graceful BURNOUT на левой/пустой рекурсии (без зависа и
без RecursionError), работа умеренной легальной вложенности, отказ на неподдержанных \\p{...}.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_regex as R
from typhon_light.values.DANGER_regex import RE_MODULE as RE

BIG = 5 * 10 ** 6


def _compile(pat, serotonin=BIG):
    return R._re_compile(Serotonin(serotonin), RE, pat)


def span(pat, s, serotonin=BIG):
    tp = _compile(pat, serotonin)
    m = R._do_search(Serotonin(serotonin), tp.program, tp.source, s)
    return None if m is None else (m.caps[0], m.caps[1])


def groups(pat, s, serotonin=BIG):
    tp = _compile(pat, serotonin)
    m = R._do_search(Serotonin(serotonin), tp.program, tp.source, s)
    if m is None:
        return None
    ng = len(m.caps) // 2
    return tuple(s[m.caps[2 * i]:m.caps[2 * i + 1]] if m.caps[2 * i] is not None else None
                 for i in range(1, ng))


def ref_span(pat, s):
    m = pyre.search(pat, s)
    return None if m is None else (m.start(), m.end())


def ref_groups(pat, s):
    m = pyre.search(pat, s)
    return None if m is None else m.groups()


def assert_match(tc, pat, s):
    """Дифференциал по span И по захватам с эталоном regex."""
    tc.assertEqual(span(pat, s), ref_span(pat, s), "span %r %r" % (pat, s))
    tc.assertEqual(groups(pat, s), ref_groups(pat, s), "groups %r %r" % (pat, s))


# ───────────────────────── рекурсия: ошибки компиляции ─────────────────────────

class TestRecursionErrors(unittest.TestCase):
    def _syntax(self, pat):
        with self.assertRaises(TyphonError) as cm:
            _compile(pat)
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_unclosed_R(self):       self._syntax(r"(?R")
    def test_unclosed_amp(self):     self._syntax(r"(?&")
    def test_amp_empty(self):        self._syntax(r"(?&)")
    def test_unclosed_pgt(self):     self._syntax(r"(?P>")
    def test_pgt_empty(self):        self._syntax(r"(?P>)")
    def test_call_nonexistent_num(self): self._syntax(r"a(?5)")
    def test_call_nonexistent_num2(self): self._syntax(r"(?9)x")
    def test_call_unknown_name(self): self._syntax(r"(?&xyz)")
    def test_call_unknown_name2(self): self._syntax(r"(?P<n>a)(?&m)")
    def test_unclosed_zero(self):    self._syntax(r"(?0")


# ───────────── рекурсия: graceful серотонин (левая/пустая/глубокая) ─────────────

class TestRecursionSerotoninGraceful(unittest.TestCase):
    def _burnout(self, pat, s, serotonin=150000):
        with self.assertRaises(TyphonError) as cm:
            tp = _compile(pat, serotonin)
            R._do_match(Serotonin(serotonin), tp.program, tp.source, s)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_empty_recursion_star(self):     self._burnout(r"(?R)*", "x")
    def test_empty_recursion_opt(self):      self._burnout(r"(?R)?", "x")
    def test_left_recursion_group(self):     self._burnout(r"((?1)?)", "x")
    def test_left_recursion_alt(self):       self._burnout(r"(?:(?R)|x)", "x")
    def test_left_recursion_nested(self):    self._burnout(r"(()(?1))", "x")

    def test_no_python_recursion_error(self):
        # глубокая рекурсия должна выгорать по ТОПЛИВУ, а не по питон-стеку (RecursionError)
        tp = _compile(r"a(?R)?", 10 ** 6)
        try:
            R._do_match(Serotonin(10 ** 6), tp.program, tp.source, "a" * 5000)
        except TyphonError as e:
            self.assertEqual(e.kind, ErrorKind.BURNOUT)
        except RecursionError:
            self.fail("RecursionError — рекурсия ушла на питон-стек вместо кучи")

    def test_moderate_nesting_works(self):
        # реальная вложенность (десятки уровней) должна РАБОТАТЬ при достаточном серотонине
        for depth in [5, 20, 40]:
            s = "(" * depth + ")" * depth
            self.assertEqual(span(r"\((?:[^()]|(?R))*\)", s, 10 ** 8), (0, 2 * depth), "depth=%d" % depth)


# ───────────────────────── юникод \p{...}: краевые ─────────────────────────

class TestUnicodeEdge(unittest.TestCase):
    def test_prop_unsupported_refused(self):
        for pat in [r"\p{Greek}", r"\p{Latin}", r"\p{Alphabetic}", r"\p{IsGreek}", r"\p{Zz}", r"\p{"]:
            with self.assertRaises(TyphonError) as cm:
                _compile(pat)
            self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)


if __name__ == "__main__":
    unittest.main()
