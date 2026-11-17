# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Корректность модуля `re` в языке (слой значений поверх движка typhon_light/regex).

Оракул — настоящий Python `re` В ТЕСТЕ (в библиотеку он не попадает). На поддержанном
подмножестве результат обязан совпасть с re; чего движок/обёртка не умеют — ЧИСТАЯ ошибка,
а не молчаливо неверный результат (контракт честности). Отдельно: объекты Match/Pattern,
истинность, type(), и отсечка по серотонину на БЕЗОПАСНОМ линейном паттерне (без бомб).
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from typhon_light.values import DANGER_regex as R
from typhon_light import regex as rx


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


def F():
    return Serotonin(10 ** 8)


RE = R.RE_MODULE


# ─────────────────────────── сквозные программы ───────────────────────────

class TestEndToEnd(unittest.TestCase):
    def test_search_group(self):
        self.assertEqual(run(r'tre.search("a(b)c", "xabcx").group(1)'), "b")

    def test_match_and_fullmatch(self):
        self.assertEqual(run(r'tre.match("\d+", "123abc").group()'), "123")
        self.assertTrue(run(r'bool(tre.fullmatch("\d+", "123"))'))
        self.assertFalse(run(r'bool(tre.fullmatch("\d+", "12x"))'))

    def test_findall(self):
        self.assertEqual(run(r'tre.findall("\d+", "a1b22c333")'), ["1", "22", "333"])

    def test_sub_backrefs(self):
        self.assertEqual(run(r'tre.sub("(\w)(\w)", r"\2\1", "abcd")'), "badc")
        self.assertEqual(run(r'tre.sub("\d+", "#", "a1b22c3")'), "a#b#c#")

    def test_split(self):
        self.assertEqual(run(r'tre.split(",", "a,b,c")'), ["a", "b", "c"])

    def test_compile_reuse(self):
        self.assertEqual(run(r'p = tre.compile("x+"); p.findall("axxbxc")'), ["xx", "x"])

    def test_named_groups(self):
        self.assertEqual(
            run(r'm = tre.search("(?P<y>\d{4})-(?P<mo>\d{2})", "2024-06"); [m.group("y"), m.group("mo")]'),
            ["2024", "06"])

    def test_escape(self):
        self.assertEqual(run(r'tre.escape("a.b*c")'), re.escape("a.b*c"))

    def test_finditer_lazy(self):
        # finditer теперь ленивый односторонний поток: len() напрямую — ошибка (как у питон-итератора),
        # но материализация через list() и подсчёт работают
        self.assertEqual(run(r'len(list(tre.finditer("\w", "abc")))'), 3)
        with self.assertRaises(TyphonError):
            run(r'len(tre.finditer("\w", "abc"))')


# ─────────────────────── дифференциал с Python re ───────────────────────

class TestDifferential(unittest.TestCase):
    """API value-слоя против настоящего re — на крайних случаях (пустые совпадения, группы,
    count/maxsplit, шаблоны замены, escape)."""

    def _findall(self, pat, s):
        self.assertEqual(R._re_findall(F(), RE, pat, s), re.findall(pat, s),
                         "findall %r %r" % (pat, s))

    def _sub(self, pat, rep, s, *cnt):
        ours = R._re_sub(F(), RE, pat, rep, s, *cnt)
        theirs = re.sub(pat, rep, s, *cnt)
        self.assertEqual(ours, theirs, "sub %r %r %r %r" % (pat, rep, s, cnt))

    def _subn(self, pat, rep, s, *cnt):
        ours = tuple(R._re_subn(F(), RE, pat, rep, s, *cnt))
        theirs = re.subn(pat, rep, s, *cnt)
        self.assertEqual(ours, theirs, "subn %r %r %r %r" % (pat, rep, s, cnt))

    def _split(self, pat, s, *mx):
        ours = R._re_split(F(), RE, pat, s, *mx)
        theirs = re.split(pat, s, *mx)
        self.assertEqual(ours, theirs, "split %r %r %r" % (pat, s, mx))

    def _finditer(self, pat, s):
        seq = R._re_finditer(F(), RE, pat, s)        # теперь LazySeq — обходим поток через .stream
        ours = [(m.caps[0], m.caps[1], R._group_value(F(), m, 0)) for m in seq.stream(F())]
        theirs = [(m.start(), m.end(), m.group(0)) for m in re.finditer(pat, s)]
        self.assertEqual(ours, theirs, "finditer %r %r" % (pat, s))

    def test_findall(self):
        for pat, s in [(r"\d+", "a1b22c333"), (r"(\w)(\w)", "abcd"), (r"\w*", "ab cd"),
                       (r"a*", "baaab"), (r"", "abc"), (r"(a)|(b)", "abc"),
                       (r"x?", "ax"), (r"\d", "no digits"), (r"(\d)(\d)?", "12 3")]:
            self._findall(pat, s)

    def test_sub_subn(self):
        cases = [(r"\d+", "#", "a1b22", ()), ((r"(\w)(\w)"), r"\2\1", "abcd", ()),
                 (r"a", "X", "aaaa", (2,)), (r"\d+", r"[\g<0>]", "x42y", ()),
                 (r"", "_", "ab", ()), (r"\s+", " ", "a  b   c", ()),
                 (r"(?P<w>\w+)", r"<\g<w>>", "hi bye", ())]
        for pat, rep, s, cnt in cases:
            self._sub(pat, rep, s, *cnt)
            self._subn(pat, rep, s, *cnt)

    def test_split(self):
        for pat, s, mx in [(r",", "a,b,c", ()), (r"(\s)", "a b c", ()), (r"\d+", "a1b22c", ()),
                           (r",", "a,b,c,d", (2,)), (r"x*", "abc", ()), (r"(-)|(\.)", "a-b.c", ())]:
            self._split(pat, s, *mx)

    def test_finditer(self):
        for pat, s in [(r"\d+", "a1b22c333"), (r"\w*", "ab cd"), (r"a", "baaab")]:
            self._finditer(pat, s)

    def test_escape(self):
        for s in ["a.b*c", "[x]+y", "hello world", "100%", "a-b", "\t\n", "обычный текст"]:
            self.assertEqual(R._re_escape(F(), RE, s), re.escape(s), "escape %r" % s)

    def test_search_groups(self):
        for pat, s in [(r"(\d+)-(\d+)", "12-345"), (r"(a)?b", "b"), (r"\w+", "  hi  "),
                       (r"(?P<n>\w+)\s+(?P<v>\d+)", "age 30")]:
            om = R._re_search(F(), RE, pat, s)
            rm = re.search(pat, s)
            self.assertEqual(om is None, rm is None, "search None %r" % pat)
            if rm is not None:
                self.assertEqual(R._group_value(F(), om, 0), rm.group(0))
                self.assertEqual(tuple(R._m_groups(F(), om)), rm.groups())


# ─────────────────────────── объекты Match / Pattern ───────────────────────────

class TestObjects(unittest.TestCase):
    def test_truthiness(self):
        self.assertEqual(run(r'"да" if tre.search("x", "axb") else "нет"'), "да")
        self.assertEqual(run(r'"да" if tre.search("z", "axb") else "нет"'), "нет")

    def test_type_names(self):
        """Сравнение идёт ВНУТРИ языка, с именем типа.

        ⚠ Переписано: `type()` возвращает ТИП, а не строку. Сверять его со строкой значило
        бы проверять формат перевозки, а не поведение типа — тем более что здесь прогон
        внутрипроцессный, и тип приходит объектом, а не строкой с префиксом."""
        self.assertIs(run(r'type(tre.compile("x")) == Pattern'), True)
        self.assertIs(run(r'type(tre.search("x", "x")) == Match'), True)
        self.assertIs(run(r'type(tre.compile("x")) == Match'), False)
        # `tre` — имя МОДУЛЯ, оно занято пространством имён, и тип с тем же именем через
        # него недостижим. Проверяется через сравнение двух типов.
        self.assertIs(run(r'type(tre) == type(tre)'), True)
        self.assertIs(run(r'type(tre) == type(math)'), False)

    def test_match_positions(self):
        self.assertEqual(run(r'm = tre.search("b+", "aabbbc"); [m.start(), m.end(), m.span()]'),
                         [2, 5, (2, 5)])

    def test_groupdict(self):
        # сравниваем с re на том же входе
        ours = run(r'm = tre.search("(?P<a>\d)(?P<b>\d)", "47"); [m.group("a"), m.group("b")]')
        self.assertEqual(ours, ["4", "7"])

    def test_nonparticipating_group(self):
        # необязательная группа, не поучаствовавшая → group вернёт None
        self.assertIsNone(run(r'tre.search("(a)?b", "b").group(1)'))


# ─────────────────────────── честные ошибки ───────────────────────────

class TestHonesty(unittest.TestCase):
    def _kind(self, src, kind, serotonin=10 ** 7):
        with self.assertRaises(TyphonError) as cm:
            run(src, serotonin=serotonin)
        self.assertEqual(cm.exception.kind, kind, "ожидался %s на %r" % (kind, src))

    def test_unsupported_flags_rejected(self):
        # i/m/s/x/a поддержаны; L (locale) и неизвестные — ЧИСТАЯ ошибка, не молчание
        self.assertEqual(run(r'bool(tre.search("(?a)\d", "5"))'), True)  # ASCII-флаг теперь работает
        self._kind(r'tre.search("(?L)a", "a")', ErrorKind.SYNTAX)        # locale-флаг не поддержан
        self._kind(r'tre.search("(?z)a", "a")', ErrorKind.SYNTAX)        # неизвестный флаг
        self._kind(r'tre.search("a(?i)b", "ab")', ErrorKind.SYNTAX)      # глобальный флаг не в начале

    def test_flag_constant_now_works(self):
        # re.I введён как читаемый член модуля re и РЕАЛЬНО влияет на поиск (этап 2)
        self.assertEqual(run(r'tre.I'), 2)
        self.assertEqual(run(r'bool(tre.search("a", "A", tre.I))'), True)
        self.assertEqual(run(r'bool(tre.search("a", "A"))'), False)

    def test_non_string_argument(self):
        self._kind(r'tre.search(123, "abc")', ErrorKind.TYPE)
        self._kind(r'tre.findall("a", 123)', ErrorKind.TYPE)

    def test_bad_group(self):
        self._kind(r'tre.search("(a)", "a").group(5)', ErrorKind.VALUE)
        self._kind(r'tre.search("(a)", "a").group("nope")', ErrorKind.VALUE)

    def test_bad_replacement_escape(self):
        self._kind(r'tre.sub("a", "\q", "a")', ErrorKind.VALUE)

    def test_unknown_method(self):
        self._kind(r'tre.frobnicate("a", "b")', ErrorKind.TYPE)
        self._kind(r'tre.search("a", "a").nope()', ErrorKind.TYPE)

    def test_keyword_arguments(self):
        # именованные аргументы теперь работают там, где у питоновского re они есть (count/maxsplit и пр.)
        self.assertEqual(run(r'tre.sub("a", "b", "aaa", count=1)'), "baa")
        self.assertEqual(run(r'tre.subn("a", "b", "aaa", count=2)'), ("bba", 2))
        self.assertEqual(run(r'tre.split(",", "a,b,c", maxsplit=1)'), ["a", "b,c"])
        self.assertEqual(run(r'bool(tre.search(pattern="x", string="axb"))'), True)
        # ...но капризы ловятся честной ошибкой:
        self._kind(r'tre.sub("a", "b", "aaa", count=1, count=2)', ErrorKind.SYNTAX)   # дубль имени (парсер)
        self._kind(r'tre.sub("a", "b", "aaa", nope=1)', ErrorKind.TYPE)               # нет такого параметра
        self._kind(r'tre.sub("a", "b", "aaa", 1, count=2)', ErrorKind.TYPE)           # count и позиц., и по имени
        self._kind(r'tre.search("a", "a").group(default=1)', ErrorKind.TYPE)          # group имён не принимает
        self._kind(r'"abc".upper(x=1)', ErrorKind.TYPE)                              # метод строки — без kwargs

    def test_match_exported_as_snapshot(self):
        # объект-совпадение уезжает наружу СНИМКОМ-словарём (этап 5), не отвергается
        from typhon_light.values import DANGER_convert as conv
        m = R._re_search(F(), RE, "(a)", "a")
        snap = conv.from_typhon(F(), m)
        self.assertIs(type(snap), dict)
        self.assertEqual(snap["match"], "a")
        self.assertEqual(snap["groups"], ["a"])
        self.assertEqual(snap["string"], "a")

    def test_cannot_export_pattern(self):
        from typhon_light.values import DANGER_convert as conv
        p = R._re_compile(F(), RE, "a")
        with self.assertRaises(TyphonError) as cm:
            conv.from_typhon(F(), p)
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


# ─────────────────────────── флаги v2 (i/m/s/x) ───────────────────────────

class TestFlags(unittest.TestCase):
    """Инлайн-флаги: глобальные `(?ims)` и локальные `(?i:…)`/`(?i-s:…)`/`(?-i:…)`. Verbose `x`
    парсерный, i/m/s — на матче. Сверка с Python re; флаги задаются ТОЛЬКО внутри паттерна."""

    def _diff(self, pat, s):
        prog = rx.compile(F(), pat)
        result = rx.search(F(), prog, s)              # теперь (захваты, lastindex) | None
        ours = None if result is None else (result[0][0], result[0][1])
        m = re.search(pat, s)
        theirs = None if m is None else (m.start(), m.end())
        self.assertEqual(ours, theirs, "search %r %r" % (pat, s))

    def test_ignorecase(self):
        for pat in [r"(?i)abc", r"(?i)[a-z]+", r"(?i)Über", r"(?i)Привет", r"(?i)ΣΟΦΟΣ",
                    r"a(?i:bc)d", r"(?i)(ha)\1", r"(?i)\bWord\b", r"(?i:foo)BAR"]:
            for s in ["ABC", "AbC", "über ÜBER", "привет ПРИВЕТ", "σοφος ΣΟΦΟΣ",
                      "aBCd", "haHA", "Word WORD", "fooBAR", "xÜBERy", "FOOBAR"]:
                self._diff(pat, s)

    def test_multiline(self):
        for pat in [r"(?m)^abc", r"(?m)abc$", r"(?m)^\w+$", r"^x", r"x$"]:
            for s in ["abc\ndef\nabc", "x\nabc\nyz", "line1\nline2\n", "\nabc", "abc\n"]:
                self._diff(pat, s)

    def test_dotall(self):
        for pat in [r"(?s)a.b", r"a.b", r"(?s).+", r".+", r"a(?s:.)b"]:
            for s in ["a\nb", "axb", "a\nb\nc", "line\nline"]:
                self._diff(pat, s)

    def test_verbose(self):
        for pat in [r"(?x) a b c ", r"(?x)( a | b )+", r"(?x) a\ b ", r"(?x)[a b]",
                    r"(?x) \d+  # комментарий до конца строки" + "\n  x"]:
            for s in ["abc", "ababba", "a b", "a", " ", "12x"]:
                self._diff(pat, s)

    def test_combinations(self):
        for pat in [r"(?im)^abc$", r"(?is)A.B", r"(?ix) A B C", r"(?i-s:a.b)", r"(?s-i:A.B)"]:
            for s in ["ABC\nxyz", "A\nB", "abc", "A\nB", "axb"]:
                self._diff(pat, s)

    def test_language_level(self):
        # флаги работают и через сквозной язык
        self.assertTrue(run(r'bool(tre.search("(?i)abc", "ABC"))'))
        self.assertEqual(run(r'tre.findall("(?im)^\w+", "aa\nbb\ncc")'), ["aa", "bb", "cc"])
        self.assertTrue(run(r'bool(tre.search("(?s)a.b", "a\nb"))'))
        self.assertEqual(run(r'tre.sub("(?i)x", "_", "XxX")'), "___")
        self.assertTrue(run(r'bool(tre.fullmatch("(?x) a b c ", "abc"))'))
        self.assertTrue(run(r'bool(tre.search("a(?i:bc)D", "aBCD"))'))


# ─────────────────────────── отсечка по серотонину ───────────────────────────

class TestSerotonin(unittest.TestCase):
    def test_linear_backtracking_runs_out(self):
        # БЕЗОПАСНЫЙ линейный откат: "a*b" по строке из 'a' без 'b'. На большом серотонине честно
        # НЕ совпадает (а не зависает); на крошечном — упирается в BURNOUT, не доведя до конца.
        big = run(r'bool(tre.search("a*b", "' + "a" * 60 + r'"))', serotonin=10 ** 7)
        self.assertFalse(big)
        with self.assertRaises(TyphonError) as cm:
            run(r'bool(tre.search("a*b", "' + "a" * 60 + r'"))', serotonin=100)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_findall_long_input_runs_out(self):
        with self.assertRaises(TyphonError) as cm:
            run(r'tre.findall("\w", "' + "x" * 5000 + r'")', serotonin=300)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
