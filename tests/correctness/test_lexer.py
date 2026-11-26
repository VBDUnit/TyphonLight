# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность лексера (слой 3): хорошие входы дают ожидаемые токены."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.tokens import Tok, KEYWORDS


def F():
    return Serotonin(10 ** 7)


def toks(src):
    return tokenize(F(), src)


def types(src):
    return [t.type for t in toks(src)]


def pairs(src):
    return [(t.type, t.value) for t in toks(src)]


class TestStructure(unittest.TestCase):
    def test_empty_source(self):
        self.assertEqual(types(""), [Tok.ENDMARKER])

    def test_only_comment(self):
        self.assertEqual(types("# просто коммент"), [Tok.ENDMARKER])

    def test_blank_lines_skipped(self):
        self.assertEqual(types("\n\n   \n\t\n"), [Tok.ENDMARKER])

    def test_trailing_newline_not_doubled(self):
        # исходник с переводом строки в конце не даёт двух NEWLINE подряд
        self.assertEqual(types("x = 1\n"),
                         [Tok.NAME, Tok.OP, Tok.NUMBER, Tok.NEWLINE, Tok.ENDMARKER])

    def test_newline_added_when_missing(self):
        self.assertEqual(types("x = 1"),
                         [Tok.NAME, Tok.OP, Tok.NUMBER, Tok.NEWLINE, Tok.ENDMARKER])


class TestNumbers(unittest.TestCase):
    def test_decimal_int(self):
        self.assertEqual(pairs("123")[0], (Tok.NUMBER, 123))

    def test_underscored_int(self):
        self.assertEqual(pairs("1_000_000")[0], (Tok.NUMBER, 1000000))

    def test_hex_oct_bin(self):
        self.assertEqual(pairs("0xFF")[0], (Tok.NUMBER, 255))
        self.assertEqual(pairs("0o17")[0], (Tok.NUMBER, 15))
        self.assertEqual(pairs("0b1010")[0], (Tok.NUMBER, 10))
        self.assertEqual(pairs("0xDE_AD")[0], (Tok.NUMBER, 0xDEAD))

    def test_floats(self):
        self.assertEqual(pairs("3.14")[0], (Tok.NUMBER, 3.14))
        self.assertEqual(pairs(".5")[0], (Tok.NUMBER, 0.5))
        self.assertEqual(pairs("10.")[0], (Tok.NUMBER, 10.0))
        self.assertEqual(pairs("1e10")[0], (Tok.NUMBER, 1e10))
        self.assertEqual(pairs("2.5e-3")[0], (Tok.NUMBER, 2.5e-3))

    def test_int_vs_float_type(self):
        self.assertIsInstance(toks("5")[0].value, int)
        self.assertIsInstance(toks("5.0")[0].value, float)


class TestStrings(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(pairs('"hello"')[0], (Tok.STRING, "hello"))
        self.assertEqual(pairs("'world'")[0], (Tok.STRING, "world"))

    def test_escapes(self):
        self.assertEqual(toks(r'"a\nb\tc"')[0].value, "a\nb\tc")
        self.assertEqual(toks(r'"\\"')[0].value, "\\")
        self.assertEqual(toks(r'"\x41\x42"')[0].value, "AB")
        self.assertEqual(toks(r'"\u0042"')[0].value, "B")

    def test_raw_keeps_backslash(self):
        self.assertEqual(toks(r'r"\d+"')[0].value, "\\d+")

    def test_triple(self):
        self.assertEqual(toks("'''line1\nline2'''")[0].value, "line1\nline2")

    def test_quote_inside_other_quote(self):
        self.assertEqual(toks('"it\'s"')[0].value, "it's")


class TestFStrings(unittest.TestCase):
    def test_fstring_raw_template(self):
        t = toks('f"hi {name}"')[0]
        self.assertEqual(t.type, Tok.FSTRING)
        self.assertEqual(t.value, (False, "hi {name}"))

    def test_fstring_nested_quotes(self):
        t = toks("f\"{d['k'] + 1}\"")[0]
        self.assertEqual(t.type, Tok.FSTRING)
        self.assertEqual(t.value, (False, "{d['k'] + 1}"))

    def test_fstring_brace_escape(self):
        t = toks('f"{{not expr}}"')[0]
        self.assertEqual(t.value, (False, "{{not expr}}"))

    def test_raw_fstring_prefix_order(self):
        self.assertEqual(toks('rf"x"')[0].type, Tok.FSTRING)
        self.assertEqual(toks('rf"x"')[0].value, (True, "x"))
        self.assertEqual(toks('fr"x"')[0].type, Tok.FSTRING)
        self.assertEqual(toks('fr"x"')[0].value, (True, "x"))


class TestOperators(unittest.TestCase):
    def test_longest_match(self):
        self.assertEqual([t.value for t in toks("** // << >> <= >= == != :=") if t.type == Tok.OP],
                         ["**", "//", "<<", ">>", "<=", ">=", "==", "!=", ":="])

    def test_augmented(self):
        self.assertEqual([t.value for t in toks("+= -= **= //=") if t.type == Tok.OP],
                         ["+=", "-=", "**=", "//="])

    def test_single_dot_is_op(self):
        # одиночная точка (не число) — это операция доступа
        self.assertEqual(pairs("a.b")[:3], [(Tok.NAME, "a"), (Tok.OP, "."), (Tok.NAME, "b")])


class TestNamesKeywords(unittest.TestCase):
    def test_name(self):
        self.assertEqual(pairs("foo_bar1")[0], (Tok.NAME, "foo_bar1"))

    def test_keywords_are_names(self):
        for kw in ("if", "while", "for", "in", "and", "or", "not", "is", "None", "True", "False"):
            t = toks(kw)[0]
            self.assertEqual(t.type, Tok.NAME)
            self.assertIn(t.value, KEYWORDS)

    def test_prefix_letters_are_name_when_no_quote(self):
        self.assertEqual(pairs("rf")[0], (Tok.NAME, "rf"))
        self.assertEqual(pairs("r")[0], (Tok.NAME, "r"))


class TestIndentation(unittest.TestCase):
    def test_simple_block(self):
        self.assertEqual(types("if x:\n    y\n"),
                         [Tok.NAME, Tok.NAME, Tok.OP, Tok.NEWLINE,
                          Tok.INDENT, Tok.NAME, Tok.NEWLINE,
                          Tok.DEDENT, Tok.ENDMARKER])

    def test_nested_blocks(self):
        src = "if a:\n    if b:\n        c\n"
        ts = types(src)
        self.assertEqual(ts.count(Tok.INDENT), 2)
        self.assertEqual(ts.count(Tok.DEDENT), 2)

    def test_dedent_to_base_at_eof(self):
        src = "if a:\n    b\n    c\nd"
        ts = types(src)
        self.assertEqual(ts.count(Tok.INDENT), 1)
        self.assertEqual(ts.count(Tok.DEDENT), 1)

    def test_tabs_allowed(self):
        # отступ табами допустим (главное — не мешать с пробелами)
        self.assertEqual(types("if x:\n\ty\n").count(Tok.INDENT), 1)

    def test_comment_line_no_indent_token(self):
        src = "if x:\n    # коммент\n    y\n"
        self.assertEqual(types(src).count(Tok.INDENT), 1)


class TestContinuation(unittest.TestCase):
    def test_bracket_continuation(self):
        # внутри скобок перевод строки не даёт NEWLINE
        ts = types("f(1,\n  2,\n  3)")
        self.assertEqual(ts.count(Tok.NEWLINE), 1)   # только в самом конце

    def test_backslash_continuation(self):
        ts = types("x = 1 + \\\n    2")
        self.assertEqual(ts.count(Tok.NEWLINE), 1)
        self.assertEqual([t.value for t in toks("x = 1 + \\\n    2") if t.type == Tok.NUMBER],
                         [1, 2])


class TestSerotonin(unittest.TestCase):
    def test_consumes_serotonin(self):
        f = Serotonin(10 ** 6)
        before = f.remaining
        tokenize(f, "x = 1 + 2 * 3")
        self.assertLess(f.remaining, before)

    def test_longer_source_costs_more(self):
        f1, f2 = Serotonin(10 ** 6), Serotonin(10 ** 6)
        tokenize(f1, "x=1")
        tokenize(f2, "x = 1 + 2 + 3 + 4 + 5 + 6 + 7 + 8")
        self.assertGreater(f1.remaining, f2.remaining)


class TestLexErrors(unittest.TestCase):
    def _syntax(self, src):
        with self.assertRaises(TyphonError) as c:
            tokenize(F(), src)
        self.assertEqual(c.exception.kind, ErrorKind.SYNTAX)

    def test_unterminated_string(self):
        self._syntax('"no end')

    def test_unterminated_triple(self):
        self._syntax('"""no end')

    def test_newline_in_single_string(self):
        self._syntax('"line\nbreak"')

    def test_unmatched_open_bracket(self):
        self._syntax("foo(1, 2")

    def test_unmatched_close_bracket(self):
        self._syntax("1 + 2)")

    def test_mismatched_brackets(self):
        self._syntax("[1, 2)")

    def test_bad_number_underscore(self):
        self._syntax("1__0")

    def test_lone_close_brace_in_fstring(self):
        self._syntax('f"a } b"')

    def test_bad_indent(self):
        # отступ на уровень, которого нет в стеке
        self._syntax("if a:\n        b\n    c\n")

    def test_position_on_error(self):
        try:
            tokenize(F(), 'x = "unterminated')
        except TyphonError as e:
            self.assertIsNotNone(e.position)
            self.assertEqual(e.position.line, 1)


class TestNumbersEdge(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(pairs("0")[0], (Tok.NUMBER, 0))

    def test_uppercase_base(self):
        self.assertEqual(pairs("0XFF")[0], (Tok.NUMBER, 255))
        self.assertEqual(pairs("0O17")[0], (Tok.NUMBER, 15))
        self.assertEqual(pairs("0B101")[0], (Tok.NUMBER, 5))

    def test_uppercase_exponent(self):
        self.assertEqual(pairs("1E3")[0], (Tok.NUMBER, 1000.0))

    def test_float_underscores(self):
        self.assertEqual(pairs("1_000.000_5")[0], (Tok.NUMBER, 1000.0005))

    def test_dot_dot_splits(self):
        self.assertEqual(pairs("1.2.3"), [(Tok.NUMBER, 1.2), (Tok.NUMBER, 0.3),
                                          (Tok.NEWLINE, None), (Tok.ENDMARKER, None)])

    def test_big_int_value(self):
        self.assertEqual(toks("9" * 50)[0].value, int("9" * 50))


class TestNumberErrors(unittest.TestCase):
    def _bad(self, src):
        with self.assertRaises(TyphonError) as c:
            tokenize(F(), src)
        self.assertEqual(c.exception.kind, ErrorKind.SYNTAX)

    def test_exp_no_digits(self):
        self._bad("1e")

    def test_exp_sign_no_digits(self):
        self._bad("1e+")

    def test_base_no_digits(self):
        self._bad("0x")

    def test_trailing_underscore(self):
        self._bad("1_")

    def test_underscore_after_base(self):
        self._bad("0x_1")

    def test_underscore_before_dot(self):
        self._bad("1_.5")


class TestStringsEdge(unittest.TestCase):
    def test_empty_string(self):
        self.assertEqual(toks('""')[0].value, "")

    def test_empty_triple(self):
        self.assertEqual(toks("''''''")[0].value, "")

    def test_triple_with_inner_quotes(self):
        self.assertEqual(toks('"""say "hi" ok"""')[0].value, 'say "hi" ok')

    def test_hash_not_comment_inside_string(self):
        self.assertEqual(toks('"a # b"')[0].value, "a # b")

    def test_unknown_escape_kept(self):
        self.assertEqual(toks(r'"\q"')[0].value, "\\q")

    def test_null_escape(self):
        self.assertEqual(toks(r'"\0"')[0].value, "\x00")

    def test_adjacent_strings_are_two_tokens(self):
        self.assertEqual([t.type for t in toks('"a" "b"') if t.type == Tok.STRING],
                         [Tok.STRING, Tok.STRING])

    def test_raw_cannot_end_on_backslash(self):
        with self.assertRaises(TyphonError) as c:
            tokenize(F(), 'r"\\"')        # r"\"  — сырая строка не может кончаться на \
        self.assertEqual(c.exception.kind, ErrorKind.SYNTAX)

    def test_crlf_inside_triple_normalized(self):
        self.assertEqual(toks('"""a\r\nb"""')[0].value, "a\nb")


class TestFStringsEdge(unittest.TestCase):
    def test_empty_fstring(self):
        t = toks('f""')[0]
        self.assertEqual((t.type, t.value), (Tok.FSTRING, (False, "")))

    def test_format_spec_captured(self):
        self.assertEqual(toks('f"{x:.2f}"')[0].value, (False, "{x:.2f}"))

    def test_conversion_captured(self):
        self.assertEqual(toks('f"{x!r}"')[0].value, (False, "{x!r}"))

    def test_triple_fstring(self):
        t = toks('f"""{x}"""')[0]
        self.assertEqual((t.type, t.value), (Tok.FSTRING, (False, "{x}")))

    def test_nested_dict_braces(self):
        self.assertEqual(toks('f"{ {1: 2} }"')[0].value, (False, "{ {1: 2} }"))

    def test_only_escaped_braces(self):
        self.assertEqual(toks('f"{{}}"')[0].value, (False, "{{}}"))


class TestOperatorsEdge(unittest.TestCase):
    def test_triple_equals(self):
        self.assertEqual([t.value for t in toks("===") if t.type == Tok.OP], ["==", "="])

    def test_bang_alone_is_error(self):
        with self.assertRaises(TyphonError):
            tokenize(F(), "a ! b")

    def test_at_operators(self):
        self.assertEqual([t.value for t in toks("@ @=") if t.type == Tok.OP], ["@", "@="])

    def test_semicolon(self):
        self.assertEqual(pairs("a;b")[:3], [(Tok.NAME, "a"), (Tok.OP, ";"), (Tok.NAME, "b")])

    def test_double_dot(self):
        self.assertEqual([t.value for t in toks("..") if t.type == Tok.OP], [".", "."])

    def test_all_augmented(self):
        src = "+= -= *= /= %= &= |= ^= **= //= >>= <<="
        self.assertEqual([t.value for t in toks(src) if t.type == Tok.OP],
                         ["+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "**=", "//=", ">>=", "<<="])


class TestIndentEdge(unittest.TestCase):
    def test_multi_level_dedent_at_once(self):
        src = "if a:\n    if b:\n        c\nd\n"
        ts = types(src)
        # перед 'd' должно стоять два DEDENT подряд
        i = ts.index(Tok.NAME, ts.index(Tok.INDENT))  # просто убеждаемся, что разобралось
        self.assertEqual(ts.count(Tok.DEDENT), 2)

    def test_mixed_tabs_then_spaces_error(self):
        with self.assertRaises(TyphonError) as c:
            tokenize(F(), "if a:\n    b\n\tc\n")
        self.assertEqual(c.exception.kind, ErrorKind.SYNTAX)

    def test_blank_line_in_block_ok(self):
        src = "if a:\n    b\n\n    c\n"
        self.assertEqual(types(src).count(Tok.INDENT), 1)
        self.assertEqual(types(src).count(Tok.DEDENT), 1)


class TestContinuationEdge(unittest.TestCase):
    def test_trailing_backslash_eof_error(self):
        with self.assertRaises(TyphonError):
            tokenize(F(), "x = 1 + \\")

    def test_implicit_continuation_with_comment(self):
        ts = types("f(1,  # коммент\n  2)")
        self.assertEqual(ts.count(Tok.NEWLINE), 1)

    def test_crlf_lines(self):
        ts = types("x=1\r\ny=2\r\n")
        self.assertEqual(ts.count(Tok.NEWLINE), 2)
        self.assertEqual([t.value for t in toks("x=1\r\ny=2\r\n") if t.type == Tok.NUMBER], [1, 2])


class TestUnicodeNames(unittest.TestCase):
    def test_cyrillic_identifier(self):
        self.assertEqual(pairs("привет = 1")[:3],
                         [(Tok.NAME, "привет"), (Tok.OP, "="), (Tok.NUMBER, 1)])


class TestPositions(unittest.TestCase):
    def test_line_and_column(self):
        ts = toks("a\nb\n  c")
        c = [t for t in ts if t.type == Tok.NAME and t.value == "c"][0]
        self.assertEqual((c.position.line, c.position.column), (3, 3))


if __name__ == "__main__":
    unittest.main()
