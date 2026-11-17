# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Корректность именованных аргументов при вызове методов — это ЯЗЫКОВАЯ возможность (уровень
интерпретатора + общий связыватель аргументов), а не частность регексов. re здесь — лишь удобный
испытательный стенд (у его методов есть параметры с именами: count/maxsplit и пр.).

Три уровня проверки:
  1) связыватель `DANGER_argbind.bind` напрямую — все питоновские капризы связывания;
  2) язык-уровень через run() — именованные формы работают, нужные отказы случаются;
  3) дифференциал с настоящим Python re — именованные/позиционные/смешанные формы дают то же.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from typhon_light.values import DANGER_argbind as ab


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


# ─────────────────────────── связыватель напрямую ───────────────────────────

class TestBinder(unittest.TestCase):
    def b(self, spec, args, kwargs):
        return ab.bind(Serotonin(10 ** 7), "f", spec, args, kwargs)

    def err(self, spec, args, kwargs):
        with self.assertRaises(TyphonError) as cm:
            ab.bind(Serotonin(10 ** 7), "f", spec, args, kwargs)
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_positional_only(self):
        spec = [ab.req("a"), ab.opt("b", 9)]
        self.assertEqual(self.b(spec, [1], {}), (1,))          # хвостовой необязательный опущен
        self.assertEqual(self.b(spec, [1, 2], {}), (1, 2))

    def test_keyword_placement(self):
        spec = [ab.req("a"), ab.opt("b", 9)]
        self.assertEqual(self.b(spec, [1], {"b": 5}), (1, 5))
        self.assertEqual(self.b(spec, [], {"a": 1, "b": 2}), (1, 2))   # всё по имени

    def test_interior_gap_filled_with_default(self):
        spec = [ab.req("a"), ab.opt("b", 9), ab.opt("c", 0)]
        self.assertEqual(self.b(spec, [1], {"c": 7}), (1, 9, 7))       # b пропущен → его умолчание

    def test_unknown_name(self):
        self.err([ab.req("a")], [], {"z": 1})

    def test_collision_positional_and_keyword(self):
        self.err([ab.req("a")], [1], {"a": 2})

    def test_missing_required(self):
        self.err([ab.req("a"), ab.req("b")], [1], {})

    def test_too_many_positional(self):
        self.err([ab.req("a")], [1, 2], {})

    def test_positional_only_param_rejects_keyword(self):
        # параметр, помеченный «только позиционно», по имени недоступен → как несуществующий
        self.err([ab.req("a", kw_ok=False)], [], {"a": 1})

    def test_spec_none_rejects_kwargs(self):
        self.err(None, [1], {"x": 2})

    def test_spec_none_passes_positional(self):
        self.assertEqual(self.b(None, [1, 2, 3], {}), (1, 2, 3))


# ─────────────────────────── язык-уровень ───────────────────────────

class TestLanguage(unittest.TestCase):
    def _kind(self, src, kind):
        with self.assertRaises(TyphonError) as cm:
            run(src)
        self.assertEqual(cm.exception.kind, kind, "ожидался %s на %r" % (kind, src))

    def test_re_keywords_work(self):
        self.assertEqual(run(r'tre.sub("a", "b", "aaa", count=1)'), "baa")
        self.assertEqual(run(r'tre.split(",", "a,b,c", maxsplit=1)'), ["a", "b,c"])
        self.assertEqual(run(r'tre.subn("a", "b", "aaa", count=2)'), ("bba", 2))
        # параметры можно называть и переставлять
        self.assertEqual(run(r'tre.sub(repl="b", pattern="a", string="aaa")'), "bbb")
        self.assertEqual(run(r'bool(tre.search(pattern="x", string="axb"))'), True)

    def test_match_default_keyword(self):
        self.assertEqual(run(r'tre.search("(a)(b)?", "a").groups(default="-")'), ("a", "-"))

    def test_errors(self):
        self._kind(r'tre.sub("a", "b", "aaa", count=1, count=2)', ErrorKind.SYNTAX)  # дубль (парсер)
        self._kind(r'tre.sub("a", "b", "aaa", nope=1)', ErrorKind.TYPE)              # нет параметра
        self._kind(r'tre.sub("a", "b", "aaa", 1, count=2)', ErrorKind.TYPE)          # позиц.+по имени
        self._kind(r'tre.search("a", "a").group(default=1)', ErrorKind.TYPE)         # group без имён
        self._kind(r'tre.sub("a", "b")', ErrorKind.TYPE)                             # не хватает string

    def test_other_methods_still_reject_kwargs(self):
        # включение именованных для строк/списков/словарей — отдельный будущий шаг; сейчас отказ
        self._kind(r'"abc".upper(x=1)', ErrorKind.TYPE)
        self._kind(r'[1, 2].append(x=1)', ErrorKind.TYPE)
        # позиционные у них работают как прежде
        self.assertEqual(run(r'"a,b,c".split(",")'), ["a", "b", "c"])


# ─────────────────────── дифференциал с Python re ───────────────────────

class TestDifferential(unittest.TestCase):
    """Именованная/позиционная/смешанная формы должны давать то же, что Python re."""

    def test_sub_forms(self):
        self.assertEqual(run(r'tre.sub("a", "b", "aaaa", count=2)'), re.sub("a", "b", "aaaa", count=2))
        self.assertEqual(run(r'tre.sub("a", "b", "aaaa", 2)'), re.sub("a", "b", "aaaa", 2))
        self.assertEqual(run(r'tre.sub("a", "b", "aaaa")'), re.sub("a", "b", "aaaa"))

    def test_split_forms(self):
        self.assertEqual(run(r'tre.split(",", "a,b,c,d", maxsplit=2)'),
                         re.split(",", "a,b,c,d", maxsplit=2))
        self.assertEqual(run(r'tre.split(",", "a,b,c,d", 2)'), re.split(",", "a,b,c,d", 2))

    def test_subn_forms(self):
        self.assertEqual(run(r'tre.subn("x", "y", "xxx", count=1)'), re.subn("x", "y", "xxx", count=1))


if __name__ == "__main__":
    unittest.main()
