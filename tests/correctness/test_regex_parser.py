# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты парсера регекс-паттерна (слой 7, фаза A).

Проверяем разбор паттерн → AST (через компактный to_tuple), синтаксические ошибки и серотонин стадии 1
(посимвольно + depth_cost за вложенность = кап вложенности и защита рекурсии). Паттерны нейтральные:
никаких ReDoS/катастрофических конструкций — парсинг безопасен, но мы их и не пишем принципиально.
"""

import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.regex import parse

B = 10 ** 7


def tp(pattern, serotonin=B):
    return parse(Serotonin(serotonin), pattern).to_tuple()


class TestParseBasic(unittest.TestCase):
    def test_single_literal(self):
        self.assertEqual(tp("a"), ("lit", "a"))

    def test_concat(self):
        self.assertEqual(tp("abc"), ("concat", (("lit", "a"), ("lit", "b"), ("lit", "c"))))

    def test_dot(self):
        self.assertEqual(tp("."), ("any",))

    def test_alternation(self):
        self.assertEqual(tp("a|b|c"), ("alt", (("lit", "a"), ("lit", "b"), ("lit", "c"))))

    def test_empty_branch(self):
        self.assertEqual(tp("a|"), ("alt", (("lit", "a"), ("empty",))))

    def test_anchors(self):
        self.assertEqual(tp("^a$"),
                         ("concat", (("anchor", "line_start"), ("lit", "a"), ("anchor", "line_end"))))

    def test_word_boundary(self):
        self.assertEqual(tp(r"\bx\b"),
                         ("concat", (("anchor", "word_boundary"), ("lit", "x"),
                                     ("anchor", "word_boundary"))))

    def test_string_anchors(self):
        self.assertEqual(tp(r"\Ax\Z"),
                         ("concat", (("anchor", "string_start"), ("lit", "x"),
                                     ("anchor", "string_end"))))


class TestParseQuantifiers(unittest.TestCase):
    def test_star_plus_opt(self):
        self.assertEqual(tp("a*"), ("repeat", ("lit", "a"), 0, None, "greedy"))
        self.assertEqual(tp("a+"), ("repeat", ("lit", "a"), 1, None, "greedy"))
        self.assertEqual(tp("a?"), ("repeat", ("lit", "a"), 0, 1, "greedy"))

    def test_lazy(self):
        self.assertEqual(tp("a*?"), ("repeat", ("lit", "a"), 0, None, "lazy"))
        self.assertEqual(tp("a+?"), ("repeat", ("lit", "a"), 1, None, "lazy"))
        self.assertEqual(tp("a??"), ("repeat", ("lit", "a"), 0, 1, "lazy"))

    def test_possessive(self):
        self.assertEqual(tp("a*+"), ("repeat", ("lit", "a"), 0, None, "possessive"))
        self.assertEqual(tp("a++"), ("repeat", ("lit", "a"), 1, None, "possessive"))
        self.assertEqual(tp("a?+"), ("repeat", ("lit", "a"), 0, 1, "possessive"))
        self.assertEqual(tp("a{2,3}+"), ("repeat", ("lit", "a"), 2, 3, "possessive"))

    def test_braces(self):
        self.assertEqual(tp("a{3}"), ("repeat", ("lit", "a"), 3, 3, "greedy"))
        self.assertEqual(tp("a{2,5}"), ("repeat", ("lit", "a"), 2, 5, "greedy"))
        self.assertEqual(tp("a{2,}"), ("repeat", ("lit", "a"), 2, None, "greedy"))
        self.assertEqual(tp("a{,5}"), ("repeat", ("lit", "a"), 0, 5, "greedy"))
        self.assertEqual(tp("a{2,5}?"), ("repeat", ("lit", "a"), 2, 5, "lazy"))

    def test_brace_as_literal_when_not_quantifier(self):
        # '{' не образует квантор → обычный литерал
        self.assertEqual(tp("a{b"), ("concat", (("lit", "a"), ("lit", "{"), ("lit", "b"))))
        self.assertEqual(tp("{}"), ("concat", (("lit", "{"), ("lit", "}"))))


class TestParseGroups(unittest.TestCase):
    def test_capturing(self):
        self.assertEqual(tp("(ab)"),
                         ("group", True, 1, None, ("concat", (("lit", "a"), ("lit", "b")))))

    def test_non_capturing(self):
        self.assertEqual(tp("(?:ab)"),
                         ("group", False, 0, None, ("concat", (("lit", "a"), ("lit", "b")))))

    def test_named(self):
        self.assertEqual(tp("(?P<word>a)"), ("group", True, 1, "word", ("lit", "a")))

    def test_numbering(self):
        # две группы подряд нумеруются 1,2; незахватная не считается
        self.assertEqual(tp("(a)(?:b)(c)"),
                         ("concat", (("group", True, 1, None, ("lit", "a")),
                                     ("group", False, 0, None, ("lit", "b")),
                                     ("group", True, 2, None, ("lit", "c")))))

    def test_nested_numbering(self):
        self.assertEqual(tp("((a))"),
                         ("group", True, 1, None, ("group", True, 2, None, ("lit", "a"))))

    def test_empty_group(self):
        self.assertEqual(tp("()"), ("group", True, 1, None, ("empty",)))

    def test_lookahead(self):
        self.assertEqual(tp("(?=a)"), ("look", False, False, ("lit", "a")))
        self.assertEqual(tp("(?!a)"), ("look", False, True, ("lit", "a")))

    def test_lookbehind(self):
        self.assertEqual(tp("(?<=a)"), ("look", True, False, ("lit", "a")))
        self.assertEqual(tp("(?<!a)"), ("look", True, True, ("lit", "a")))

    def test_atomic_group(self):
        self.assertEqual(tp("(?>ab)"),
                         ("atomic", ("concat", (("lit", "a"), ("lit", "b")))))
        # притяжательный квантор и атомарная группа — оба барьеры отката (разные узлы)
        self.assertEqual(tp("(?>a|b)"), ("atomic", ("alt", (("lit", "a"), ("lit", "b")))))


class TestParseClasses(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(tp("[abc]"),
                         ("class", False, (("ch", "a"), ("ch", "b"), ("ch", "c"))))

    def test_range(self):
        self.assertEqual(tp("[a-z]"), ("class", False, (("range", "a", "z"),)))

    def test_negated(self):
        self.assertEqual(tp("[^0-9]"), ("class", True, (("range", "0", "9"),)))

    def test_shorthand_in_class(self):
        self.assertEqual(tp(r"[\d\w]"),
                         ("class", False, (("shorthand", "d"), ("shorthand", "w"))))

    def test_bare_shorthand(self):
        self.assertEqual(tp(r"\d"), ("class", False, (("shorthand", "d"),)))

    def test_leading_bracket_is_literal(self):
        self.assertEqual(tp("[]]"), ("class", False, (("ch", "]"),)))

    def test_dash_at_end_is_literal(self):
        self.assertEqual(tp("[a-]"), ("class", False, (("ch", "a"), ("ch", "-"))))


class TestParseEscapesAndBackrefs(unittest.TestCase):
    def test_escaped_literal(self):
        self.assertEqual(tp(r"\."), ("lit", "."))
        self.assertEqual(tp(r"a\.b"), ("concat", (("lit", "a"), ("lit", "."), ("lit", "b"))))

    def test_control_escape(self):
        self.assertEqual(tp(r"\n"), ("lit", "\n"))

    def test_numbered_backref(self):
        self.assertEqual(tp(r"(a)\1"),
                         ("concat", (("group", True, 1, None, ("lit", "a")), ("backref", 1))))

    def test_named_backref(self):
        self.assertEqual(tp(r"(?P<x>a)(?P=x)"),
                         ("concat", (("group", True, 1, "x", ("lit", "a")), ("backref", "x"))))


class TestConditionalsAndRefs(unittest.TestCase):
    """Условные группы (?(id)yes|no) и единая проверка существования ссылок (зеркало re)."""

    def _syntax(self, pattern):
        with self.assertRaises(TyphonError) as cm:
            parse(Serotonin(B), pattern)
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    # ── разбор условных групп ──
    def test_conditional_numbered(self):
        self.assertEqual(tp(r"(a)(?(1)x|y)"),
                         ("concat", (("group", True, 1, None, ("lit", "a")),
                                     ("cond", 1, ("lit", "x"), ("lit", "y")))))

    def test_conditional_yes_only(self):
        # ветка no отсутствует → Empty
        self.assertEqual(tp(r"(a)(?(1)x)"),
                         ("concat", (("group", True, 1, None, ("lit", "a")),
                                     ("cond", 1, ("lit", "x"), ("empty",)))))

    def test_conditional_named(self):
        self.assertEqual(tp(r"(?P<n>a)(?(n)x|y)"),
                         ("concat", (("group", True, 1, "n", ("lit", "a")),
                                     ("cond", "n", ("lit", "x"), ("lit", "y")))))

    def test_conditional_numbered_forward_ok(self):
        # номерное условие вперёд — разрешено (проверка в конце против итогового числа групп)
        node = parse(Serotonin(B), r"(?(1)x|y)(a)")
        self.assertEqual(node.to_tuple()[0], "concat")

    def test_conditional_open_ok(self):
        # условие на открытую группу — разрешено (в отличие от бэкрефа)
        node = parse(Serotonin(B), r"(a(?(1)x|y))")
        self.assertIsNotNone(node)

    # ── бэкреференсы: только назад, на закрытую ──
    def test_backref_forward_rejected(self):
        self._syntax(r"\1(a)")

    def test_backref_nonexistent_rejected(self):
        self._syntax(r"(a)\2")

    def test_backref_open_rejected(self):
        self._syntax(r"(a\1)")

    def test_named_backref_forward_rejected(self):
        self._syntax(r"(?P=n)(?P<n>a)")

    def test_named_backref_open_rejected(self):
        self._syntax(r"(?P<n>(?P=n))")

    # ── условия: номер вперёд можно, имя вперёд нельзя, несуществующее нельзя ──
    def test_conditional_nonexistent_rejected(self):
        self._syntax(r"(?(1)x|y)")

    def test_conditional_named_forward_rejected(self):
        self._syntax(r"(?(name)x|y)(?P<name>a)")

    def test_conditional_three_branches_rejected(self):
        self._syntax(r"(a)(?(1)a|b|c)")


class TestParseErrors(unittest.TestCase):
    def _syntax(self, pattern):
        with self.assertRaises(TyphonError) as cm:
            parse(Serotonin(B), pattern)
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_unclosed_group(self):
        self._syntax("(a")

    def test_unmatched_paren(self):
        self._syntax("a)")

    def test_unclosed_class(self):
        self._syntax("[abc")

    def test_nothing_to_repeat(self):
        self._syntax("*a")

    def test_double_quantifier(self):
        self._syntax("a**")

    def test_reversed_range(self):
        self._syntax("[z-a]")

    def test_braces_reversed(self):
        self._syntax("a{5,2}")

    def test_lone_backslash(self):
        self._syntax("a\\")

    def test_duplicate_group_name(self):
        self._syntax("(?P<x>a)(?P<x>b)")

    def test_unknown_group_construct(self):
        self._syntax("(?Z)")


class TestParseSerotonin(unittest.TestCase):
    def test_consumes_serotonin(self):
        f = Serotonin(B)
        before = f.remaining
        parse(f, "abc")
        self.assertLess(f.remaining, before)

    def test_nesting_costs_more_than_flat(self):
        # вложенность дороже плоского той же длины (depth_cost растёт)
        f_flat = Serotonin(B)
        parse(f_flat, "abcdefgh")
        f_nest = Serotonin(B)
        parse(f_nest, "(((((a)))))")
        self.assertLess(B - f_flat.remaining, B - f_nest.remaining)

    def test_deep_nesting_runs_out_of_serotonin(self):
        # глубоко вложенные ГРУППЫ (не бомба — просто дерево) при малом серотонине умирают на depth_cost
        # ДО потолка стека Python: кап вложенности работает.
        pattern = "(" * 80 + "a" + ")" * 80
        with self.assertRaises(TyphonError) as cm:
            parse(Serotonin(10 ** 4), pattern)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
