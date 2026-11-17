# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

r"""
Адресное покрытие НЕсинтаксических возможностей TyphonRegex (этап 4, regex-хвост).

Эти возможности не видны из самого паттерна (они про ВЫЗОВ API, рантайм-стресс или ОТКАЗ), поэтому
перечислены здесь явными списками по ≥10 кейсов каждая и собраны в реестр COVERS.

Проверяются здесь:
  • Стресс (3): катастрофический/рекурсивный/глубоко-вложенный паттерн при малом серотонине → BURNOUT
    (а не зависание/крах).
  • Отложенные/неподдержанные (5): наш движок отвергает с SYNTAX — намеренное расхождение с regex.

Списки API (13), отказов и рекурсии с откатом лежат в реестре как перечень кейсов; тестов над ними
в этом файле нет.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


from tests.correctness._rehelp import run_lang, syntax, serotonin_search_burnout, serotonin_compile_burnout
from tests.correctness._dicthelp import dnat_deep


def _norm(x):
    """Канонизировать к спискам/словарям/скалярам — снять неоднозначность кортеж↔список при сверке."""
    if isinstance(x, (tuple, list)):
        return [_norm(e) for e in x]
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    return x


def _lang(src):
    return _norm(dnat_deep(run_lang(src)))


# ─────────────────────────── API ───────────────────────────

SEARCH_CASES = [(r"b", "abc"), (r"\d+", "ab123cd"), (r"x", "yyy"), (r"\w+", "  word  "),
                (r"(a)(b)", "zab"), (r"a$", "ba"), (r"^a", "abc"), (r"\bcat\b", "a cat b"),
                (r"q", "abc"), (r"[0-9]{2}", "a12b")]
MATCH_CASES = [(r"a", "abc"), (r"\d+", "123ab"), (r"x", "abc"), (r"\w+", "word!"),
               (r"(a)(b)", "abc"), (r"abc", "abcdef"), (r"a*", "aaa"), (r"q", "abc"),
               (r"[a-z]+", "Hello"), (r".", "")]
FULLMATCH_CASES = [(r"abc", "abc"), (r"\d+", "123"), (r"\w+", "word"), (r"a*", "aaa"),
                   (r"abc", "abcd"), (r"(a)(b)", "ab"), (r"x", "y"), (r"[0-9]{3}", "12"),
                   (r".*", "anything"), (r"a|b", "a")]
FINDITER_CASES = [(r"\w", "abc"), (r"\d+", "1 22 333"), (r"a", "banana"), (r"x", "yyy"),
                  (r"(\d)(\d)", "12 34"), (r"\b\w+\b", "one two three"), (r"o", "foo boo"),
                  (r"[aeiou]", "hello world"), (r"ab", "ababab"), (r"\s+", "a  b   c")]
FINDALL_CASES = [(r"\w", "abc"), (r"\d+", "1 22 333"), (r"(\d)(\d)", "12 34"), (r"a", "banana"),
                 (r"[aeiou]", "hello"), (r"\b\w+\b", "one two"), (r"x", "yyy"),
                 (r"(\w)(\w)", "abcd"), (r"\d{2,3}", "1 22 333 4444"), (r"o+", "foo boo")]
SUB_CASES = [(r"a", "X", "banana", None), (r"\d+", "#", "a1b22c", None), (r"\s+", "_", "a b  c", None),
             (r"a", "X", "aaaa", 2), (r"(\w)(\w)", r"\2\1", "abcd", None), (r"o", "0", "foo boo", 1),
             (r"x", "Y", "abc", None), (r"\b", "|", "a b", None), (r"[aeiou]", "*", "hello", None),
             (r"(\d)", r"[\1]", "a1b2", None)]
SPLIT_CASES = [(r",", "a,b,c", None), (r"\s+", "a b  c", None), (r",", "a,b,c,d", 2),
               (r"\d", "a1b2c3", None), (r"x", "axbxc", None), (r"(\d)", "a1b2", None),
               (r";", "a;b;c", 1), (r"\W+", "a, b; c", None), (r"-", "1-2-3-4", None),
               (r"\|", "x|y|z", None)]
GROUPS_CASES = [(r"(a)(b)", "ab"), (r"(\d+)-(\d+)", "12-34"), (r"(\w)(\w)(\w)", "abc"),
                (r"(?P<x>a)(?P<y>b)", "ab"), (r"(a)?(b)", "b"), (r"((a)(b))", "ab"),
                (r"(\d)(\D)", "1x"), (r"(?P<n>\w+)", "word"), (r"(a)(b)(c)", "abc"),
                (r"(x)?(y)", "y")]
SPAN_CASES = [(r"(a)(b)", "zab"), (r"\d+", "ab123"), (r"(\w+)", "  word"), (r"x", "yyx"),
              (r"(a)(b)(c)", "abc"), (r"\b\w+", "a foo"), (r"(\d)(\d)", "x12"),
              (r"end", "the end"), (r"(ab)+", "ababab"), (r"[0-9]+", "aa99")]
LASTINDEX_CASES = [(r"(a)(b)", "ab"), (r"(a)(b)?", "a"), (r"(a)|(b)", "b"), (r"(\d+)", "12"),
                   (r"((a)(b))", "ab"), (r"(x)(y)(z)", "xyz"), (r"(a)?(b)", "b"),
                   (r"(\w)(\w)(\w)", "abc"), (r"(p)(q)?", "p"), (r"(a(b(c)))", "abc")]
LASTGROUP_CASES = [(r"(?P<x>a)", "a"), (r"(?P<a>x)(?P<b>y)", "xy"), (r"(?P<n>\d+)", "12"),
                   (r"(?P<f>a)(?P<g>b)?", "a"), (r"(?P<w>\w+)", "word"), (r"(?P<p>a)|(?P<q>b)", "b"),
                   (r"(\d)(?P<last>\w)", "1a"), (r"(?P<one>x)(?P<two>y)(?P<three>z)", "xyz"),
                   (r"(?P<only>foo)", "foo"), (r"(?P<a>.)(?P<b>.)", "ab")]
POS_ENDPOS_CASES = [(r"a", "xaxa", 1, None), (r"a", "aXa", 1, None), (r"a", "xaxa", 0, 2),
                    (r"a", "xxxa", 0, 2), (r"\d", "ab12", 2, None), (r"\w+", "  word", 2, None),
                    (r"x", "xxx", 1, 2), (r"b", "abcabc", 2, None), (r"\d+", "a1b2c3", 3, 5),
                    (r"end", "the end", 4, None)]
FLAGS_CASES = [(r"abc", "ABC", "I"), (r"[a-z]+", "HELLO", "I"), (r"^b", "a\nb", "M"),
               (r"a$", "a\nb", "M"), (r".", "\n", "S"), (r".+", "a\nb", "S"),
               (r"WORD", "word", "I"), (r"^x", "y\nx", "M"), (r"a.b", "a\nb", "S"),
               (r"ABC", "abc", "I")]


# ─────────────────────────── стресс ───────────────────────────

RUNAWAY = [(r"(a+)+$", "a" * 22 + "!"), (r"(a|a)*$", "a" * 22 + "!"), (r"(a*)*c", "a" * 22 + "!"),
           (r"(a+)+b", "a" * 22 + "c"), (r"(\d+)+$", "1" * 22 + "!"), (r"([a-z]+)+$", "a" * 22 + "!"),
           (r"(a?a?)+$", "a" * 22 + "!"), (r"(aa|a)+$", "a" * 22 + "!"), (r"(a+a+)+$", "a" * 22 + "!"),
           (r"(\w+)+!", "a" * 22 + "#")]
LEFT_REC = [r"(?R)", r"(a*(?R)?)", r"((?R)?)", r"(?R)?x", r"((?R)|a)", r"(x*(?R)*)",
            r"(a?(?R))", r"((?1)?)", r"(?:(?R))", r"((?0)?)"]
DEEP_NEST = [60, 70, 80, 100, 120, 150, 200, 300, 500, 800]


class TestSerotoninGuards(unittest.TestCase):
    """serotonin_runaway, serotonin_left_recursion, serotonin_deep_nesting — упор в серотонин, не зависание."""
    def test_runaway_backtracking(self):
        for pat, s in RUNAWAY:
            with self.subTest(pat=pat):
                serotonin_search_burnout(self, pat, s, 6000)

    def test_left_recursion_graceful(self):
        for pat in LEFT_REC:
            with self.subTest(pat=pat):
                serotonin_search_burnout(self, pat, "aaaa", 6000)

    def test_deep_nesting_compile(self):
        for d in DEEP_NEST:
            with self.subTest(depth=d):
                serotonin_compile_burnout(self, "(" * d + "a" + ")" * d, 50000)


# ─────────────────────── отказы (паритет с regex) ───────────────────────

REJECT_LETTERS = [r"\c", r"\e", r"\i", r"\j", r"\k", r"\l", r"\o", r"\q", r"\y", r"\C", r"\H", r"\V"]
REJECT_HEXBRACE = [r"\x{41}", r"\x{}", r"\o{101}", r"\o{}", r"\cA", r"\cB", r"\c1",
                   r"a\x{1}", r"[\x{41}]", r"\o{7}"]
REJECT_DOTNET_QUOTE = [r"(?'n'a)", r"(?'name'\w)", r"(?'x'\d+)", r"(?'q')", r"(?'a'b)(?'c'd)",
                       r"x(?'y'z)", r"(?'g'(a|b))", r"(?'n'a)+", r"(?'p'.)", r"(?'w'\w)"]
REJECT_DOTNET_BAL = [r"(?<-n>a)", r"(?<-open>)", r"(?<x-y>a)", r"(?<-a>b)+", r"(?<-n>\w)",
                     r"x(?<-y>z)", r"(?<-q>.)", r"(?<-a>)(?<-b>)", r"(?<-n>[a-z])", r"(?<-m>\d)"]
REJECT_K = [r"(?<n>a)\k<n>", r"(?P<x>\d)\k<x>", r"\k<name>", r"\k'n'", r"\k{n}",
            r"(?<a>.)\k<a>+", r"x\k<y>", r"(?<w>\w)\k<w>", r"\k<1>", r"a\k<b>"]


# ─────────────── отложенные/неподдержанные (наш отказ; regex принимает) ───────────────

DEFER_X = [r"\X", r"\X+", r"a\X", r"\X{2}", r"\X*", r"(\X)", r"\X\X", r"x\Xy", r"\X?", r"[a]\X"]
DEFER_G = [r"\g<1>", r"\g{1}", r"\g<name>", r"(a)\g<1>", r"\g0", r"\g<0>", r"x\g<1>",
           r"\g{name}", r"(\w)\g<1>", r"\g<-1>"]
DEFER_BARE_N = [r"\N", r"a\N", r"\Nb", r"\N+", r"(\N)", r"\N\N", r"x\Ny", r"\N*", r"[\N]", r"\N?"]
UNICODE_PROP_UNSUP = [r"\p{Greek}", r"\p{Latin}", r"\p{Alphabetic}", r"\p{Han}", r"\p{Script=Greek}",
                      r"\p{IsGreek}", r"\p{InBasicLatin}", r"\p{Cyrillic}", r"\P{Greek}", r"\p{Hiragana}"]
FLAG_L = [r"(?L)a", r"(?L:a)", r"(?L)\w", r"(?L)\d+", r"(?L)[a-z]", r"a(?L:b)",
          r"(?L)^x", r"(?L).", r"(?L)\b", r"(?L:\w+)"]


class TestDeferredRefusals(unittest.TestCase):
    """FIXED: наш движок отвергает (regex принимает) — намеренное расхождение. Истина — наш отказ."""
    def test_grapheme_X(self):
        for p in DEFER_X:
            with self.subTest(pat=p):
                syntax(self, p)

    def test_g_reference(self):
        for p in DEFER_G:
            with self.subTest(pat=p):
                syntax(self, p)

    def test_bare_N(self):
        for p in DEFER_BARE_N:
            with self.subTest(pat=p):
                syntax(self, p)

    def test_unicode_script_block(self):
        for p in UNICODE_PROP_UNSUP:
            with self.subTest(pat=p):
                syntax(self, p)

    def test_locale_flag(self):
        for p in FLAG_L:
            with self.subTest(pat=p):
                syntax(self, p)


# ─────────────────────── рекурсия с откатом ───────────────────────

BACKTRACK_CASES = [
    (r"^((.)(?1)\2|.?)$", "abcba"), (r"^((.)(?1)\2|.?)$", "abca"), (r"^((.)(?1)\2|.)$", "aba"),
    (r"\((?:[^()]|(?R))*\)", "(a(b)c)"), (r"\((?:[^()]|(?R))*\)", "((()))"),
    (r"\((?:[^()]|(?R))*\)", "(a)"), (r"^(a(?1)?b)$", "aabb"), (r"^(a(?1)?b)$", "ab"),
    (r"^(x(?1)?y)$", "xxyy"), (r"^(\((?1)*\))$", "(())"),
]


# Реестр покрытия НЕсинтаксических возможностей: возможность → список кейсов.
# Длина каждого списка — нижняя граница покрытия этой возможности.
COVERS = {
    "api_search": SEARCH_CASES, "api_match": MATCH_CASES, "api_fullmatch": FULLMATCH_CASES,
    "api_finditer": FINDITER_CASES, "api_findall": FINDALL_CASES, "api_sub": SUB_CASES,
    "api_split": SPLIT_CASES, "api_groups": GROUPS_CASES, "api_span": SPAN_CASES,
    "api_lastindex": LASTINDEX_CASES, "api_lastgroup": LASTGROUP_CASES,
    "api_pos_endpos": POS_ENDPOS_CASES, "api_flags_arg": FLAGS_CASES,
    "serotonin_runaway": RUNAWAY, "serotonin_left_recursion": LEFT_REC, "serotonin_deep_nesting": DEEP_NEST,
    "esc_rejected_letters": REJECT_LETTERS, "esc_hexbrace_rejected": REJECT_HEXBRACE,
    "group_dotnet_quote": REJECT_DOTNET_QUOTE, "group_dotnet_balance": REJECT_DOTNET_BAL,
    "backref_k_rejected": REJECT_K,
    "esc_deferred_X": DEFER_X, "esc_deferred_g": DEFER_G, "esc_deferred_bareN": DEFER_BARE_N,
    "unicode_prop_unsupported": UNICODE_PROP_UNSUP, "flag_L_rejected": FLAG_L,
    "recursion_backtrack": BACKTRACK_CASES,
}


if __name__ == "__main__":
    unittest.main()
