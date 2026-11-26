# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность парсера (слой 4): хорошие входы дают ожидаемое дерево; плохие — ошибку syntax."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.lang import ast_nodes as ast


def F():
    return Serotonin(10 ** 7)


def tree(src):
    f = F()
    return parse(f, tokenize(f, src))


def body(src):
    return tree(src).body


def one(src):
    b = body(src)
    assert len(b) == 1, "ожидалась одна инструкция, получено %d" % len(b)
    return b[0]


def expr(src):
    node = one(src)
    assert isinstance(node, ast.ExprStmt), "ожидалось выражение-инструкция, получено %r" % node
    return node.value


class TestPrecedence(unittest.TestCase):

    def test_mul_binds_tighter_than_add(self):
        self.assertEqual(
            repr(expr("1 + 2 * 3")),
            "BinOp(left=Num(value=1), op='+', right=BinOp(left=Num(value=2), op='*', right=Num(value=3)))",
        )

    def test_parens_override(self):
        e = expr("(1 + 2) * 3")
        self.assertEqual(e.op, "*")
        self.assertIsInstance(e.left, ast.BinOp)
        self.assertEqual(e.left.op, "+")

    def test_power_right_associative(self):
        e = expr("2 ** 3 ** 2")
        self.assertEqual(e.op, "**")
        self.assertIsInstance(e.right, ast.BinOp)   # 3 ** 2 справа
        self.assertEqual(e.right.op, "**")

    def test_unary_minus_below_power(self):
        # -2 ** 2 == -(2 ** 2)
        e = expr("-2 ** 2")
        self.assertIsInstance(e, ast.UnaryOp)
        self.assertEqual(e.op, "-")
        self.assertIsInstance(e.operand, ast.BinOp)
        self.assertEqual(e.operand.op, "**")

    def test_power_right_can_be_unary(self):
        # 2 ** -3 == 2 ** (-3)
        e = expr("2 ** -3")
        self.assertEqual(e.op, "**")
        self.assertIsInstance(e.right, ast.UnaryOp)

    def test_shift_below_add(self):
        e = expr("1 << 2 + 3")          # 1 << (2 + 3)
        self.assertEqual(e.op, "<<")
        self.assertIsInstance(e.right, ast.BinOp)
        self.assertEqual(e.right.op, "+")

    def test_bitor_below_bitand(self):
        e = expr("1 | 2 & 3")           # 1 | (2 & 3)
        self.assertEqual(e.op, "|")
        self.assertEqual(e.right.op, "&")


class TestComparisonsAndLogic(unittest.TestCase):

    def test_chained_comparison(self):
        e = expr("1 < 2 < 3")
        self.assertIsInstance(e, ast.Compare)
        self.assertEqual(e.ops, ["<", "<"])
        self.assertEqual(len(e.comparators), 2)

    def test_is_not(self):
        e = expr("a is not b")
        self.assertEqual(e.ops, ["is not"])

    def test_not_in(self):
        e = expr("a not in b")
        self.assertEqual(e.ops, ["not in"])

    def test_mixed_chain(self):
        e = expr("a < b <= c == d")
        self.assertEqual(e.ops, ["<", "<=", "=="])

    def test_and_binds_tighter_than_or(self):
        e = expr("a and b or c")
        self.assertIsInstance(e, ast.BoolOp)
        self.assertEqual(e.op, "or")
        self.assertIsInstance(e.values[0], ast.BoolOp)
        self.assertEqual(e.values[0].op, "and")

    def test_or_nary(self):
        e = expr("a or b or c")
        self.assertEqual(e.op, "or")
        self.assertEqual(len(e.values), 3)

    def test_not_above_comparison(self):
        # not a == b → not (a == b)
        e = expr("not a == b")
        self.assertIsInstance(e, ast.UnaryOp)
        self.assertEqual(e.op, "not")
        self.assertIsInstance(e.operand, ast.Compare)


class TestTernaryAndWalrus(unittest.TestCase):

    def test_ternary(self):
        e = expr("a if c else b")
        self.assertIsInstance(e, ast.IfExp)
        self.assertEqual(e.body.id, "a")
        self.assertEqual(e.test.id, "c")
        self.assertEqual(e.orelse.id, "b")

    def test_walrus(self):
        e = expr("(n := 5)")
        self.assertIsInstance(e, ast.NamedExpr)
        self.assertEqual(e.target.id, "n")

    def test_walrus_target_must_be_name(self):
        with self.assertRaises(TyphonError) as cm:
            tree("(a.b := 5)")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)


class TestTrailersAndSlices(unittest.TestCase):

    def test_trailer_chain(self):
        e = expr("f(x)[0].y")
        self.assertIsInstance(e, ast.Attribute)
        self.assertEqual(e.attr, "y")
        self.assertIsInstance(e.value, ast.Subscript)
        self.assertIsInstance(e.value.value, ast.Call)

    def test_full_slice(self):
        e = expr("a[1:2:3]")
        self.assertIsInstance(e.index, ast.Slice)
        self.assertEqual(e.index.lower.value, 1)
        self.assertEqual(e.index.upper.value, 2)
        self.assertEqual(e.index.step.value, 3)

    def test_empty_slice(self):
        e = expr("a[:]")
        self.assertIsInstance(e.index, ast.Slice)
        self.assertIsNone(e.index.lower)
        self.assertIsNone(e.index.upper)
        self.assertIsNone(e.index.step)

    def test_step_only(self):
        e = expr("a[::2]")
        self.assertIsInstance(e.index, ast.Slice)
        self.assertEqual(e.index.step.value, 2)

    def test_tuple_index(self):
        e = expr("d[1, 2]")
        self.assertIsInstance(e.index, ast.Tuple)
        self.assertEqual(len(e.index.elts), 2)

    def test_call_trailing_comma(self):
        e = expr("f(1, 2,)")
        self.assertEqual(len(e.args), 2)


class TestLiteralsAndComprehensions(unittest.TestCase):

    def test_list(self):
        e = expr("[1, 2, 3]")
        self.assertIsInstance(e, ast.List)
        self.assertEqual(len(e.elts), 3)

    def test_dict(self):
        e = expr("{1: 'a', 2: 'b'}")
        self.assertIsInstance(e, ast.Dict)
        self.assertEqual(len(e.keys), 2)

    def test_bare_tuple(self):
        e = expr("1, 2, 3")
        self.assertIsInstance(e, ast.Tuple)
        self.assertEqual(len(e.elts), 3)

    def test_empty_tuple(self):
        e = expr("()")
        self.assertIsInstance(e, ast.Tuple)
        self.assertEqual(e.elts, [])

    def test_paren_is_grouping_not_tuple(self):
        e = expr("(5)")
        self.assertIsInstance(e, ast.Num)         # просто группировка, не кортеж

    def test_singleton_tuple(self):
        e = expr("(5,)")
        self.assertIsInstance(e, ast.Tuple)
        self.assertEqual(len(e.elts), 1)

    def test_list_comprehension(self):
        e = expr("[x * x for x in a if x > 0]")
        self.assertIsInstance(e, ast.ListComp)
        self.assertEqual(len(e.generators), 1)
        self.assertEqual(len(e.generators[0].ifs), 1)

    def test_dict_comprehension(self):
        e = expr("{k: v for k, v in items}")
        self.assertIsInstance(e, ast.DictComp)
        self.assertIsInstance(e.generators[0].target, ast.Tuple)

    def test_nested_comprehension(self):
        e = expr("[x for row in m for x in row]")
        self.assertIsInstance(e, ast.ListComp)
        self.assertEqual(len(e.generators), 2)


class TestFStrings(unittest.TestCase):

    def test_plain(self):
        e = expr('f"x = {a + 1}"')
        self.assertIsInstance(e, ast.FString)
        self.assertEqual(e.parts[0], "x = ")
        self.assertIsInstance(e.parts[1], ast.FormattedValue)
        self.assertIsInstance(e.parts[1].value, ast.BinOp)

    def test_format_spec(self):
        e = expr('f"{x:.2f}"')
        self.assertEqual(e.parts[0].format_spec, ".2f")

    def test_conversion(self):
        e = expr('f"{x!r}"')
        self.assertEqual(e.parts[0].conversion, "r")

    def test_brace_escape(self):
        e = expr('f"{{literal}} {x}"')
        self.assertEqual(e.parts[0], "{literal} ")

    def test_nested_quotes(self):
        e = expr('f"{d[\'k\']}"')
        self.assertIsInstance(e.parts[0].value, ast.Subscript)

    def test_literal_escape_decoded(self):
        e = expr('f"a\\nb {x}"')        # \n в литеральной части должно стать переводом строки
        self.assertEqual(e.parts[0], "a\nb ")

    def test_raw_fstring_keeps_backslash_b(self):
        # rf"\b{x}\b" — граница слова в regex: \b обязан остаться литералом, не стать забоем
        e = expr('rf"\\b{x}\\b"')
        self.assertEqual(e.parts[0], "\\b")
        self.assertEqual(e.parts[2], "\\b")

    def test_raw_fstring_keeps_n(self):
        e = expr('rf"a\\nb{x}"')         # сырая: \n остаётся как есть
        self.assertEqual(e.parts[0], "a\\nb")

    def test_raw_fstring_prefix_fr(self):
        e = expr('fr"\\b{x}"')           # порядок приставок fr тоже сырой
        self.assertEqual(e.parts[0], "\\b")

    def test_raw_fstring_unknown_escape(self):
        e = expr('rf"\\d{x}"')           # неизвестный escape — и в сырой, и в обычной остаётся
        self.assertEqual(e.parts[0], "\\d")

    def test_nonraw_fstring_unknown_escape(self):
        e = expr('f"\\d{x}"')            # \d не спецсимвол → остаётся литералом (как в Python)
        self.assertEqual(e.parts[0], "\\d")

    def test_empty_field_rejected(self):
        with self.assertRaises(TyphonError):
            tree('f"{}"')


class TestStatements(unittest.TestCase):

    def test_assign(self):
        s = one("a = 1")
        self.assertIsInstance(s, ast.Assign)
        self.assertEqual(len(s.targets), 1)

    def test_chained_assign(self):
        s = one("a = b = 1")
        self.assertEqual(len(s.targets), 2)

    def test_augassign(self):
        s = one("a += 1")
        self.assertIsInstance(s, ast.AugAssign)
        self.assertEqual(s.op, "+=")

    def test_unpack(self):
        s = one("a, b = 1, 2")
        self.assertIsInstance(s.targets[0], ast.Tuple)
        self.assertIsInstance(s.value, ast.Tuple)

    def test_if_elif_else_nesting(self):
        s = one("if a:\n    x = 1\nelif b:\n    x = 2\nelse:\n    x = 3")
        self.assertIsInstance(s, ast.If)
        self.assertEqual(len(s.orelse), 1)
        self.assertIsInstance(s.orelse[0], ast.If)         # elif → вложенный If
        self.assertEqual(len(s.orelse[0].orelse), 1)        # else внутри

    def test_if_no_else(self):
        s = one("if a:\n    x = 1")
        self.assertEqual(s.orelse, [])

    def test_while(self):
        s = one("while a < 10:\n    a += 1")
        self.assertIsInstance(s, ast.While)

    def test_for(self):
        s = one("for i in range(10):\n    s += i")
        self.assertIsInstance(s, ast.For)
        self.assertEqual(s.target.id, "i")

    def test_for_tuple_target(self):
        s = one("for k, v in items:\n    pass")
        self.assertIsInstance(s.target, ast.Tuple)

    def test_inline_suite(self):
        s = one("if x: y = 1")
        self.assertIsInstance(s, ast.If)
        self.assertEqual(len(s.body), 1)
        self.assertIsInstance(s.body[0], ast.Assign)

    def test_semicolons(self):
        b = body("a = 1; b = 2; c = 3")
        self.assertEqual(len(b), 3)

    def test_break_continue_pass(self):
        b = body("while 1:\n    break\n    continue\n    pass")
        inner = b[0].body
        self.assertIsInstance(inner[0], ast.Break)
        self.assertIsInstance(inner[1], ast.Continue)
        self.assertIsInstance(inner[2], ast.Pass)

    def test_nested_blocks(self):
        s = one("for i in a:\n    if i:\n        while i:\n            i -= 1")
        self.assertIsInstance(s, ast.For)
        self.assertIsInstance(s.body[0], ast.If)
        self.assertIsInstance(s.body[0].body[0], ast.While)

    def test_empty_program(self):
        self.assertEqual(body(""), [])

    def test_comments_and_blanks(self):
        b = body("# заметка\n\n   \na = 1\n\n# конец\n")
        self.assertEqual(len(b), 1)


class TestSyntaxErrors(unittest.TestCase):

    def _good(self, src):
        """Разбирается без ошибки. Нужен для конструкций, которые РАНЬШЕ отвергались:
        перевёрнутый тест сторожит, чтобы они не пропали обратно."""
        tree(src)          # бросит TyphonError, если разбор не удался

    def _bad(self, src):
        with self.assertRaises(TyphonError) as cm:
            tree(src)
        # Два законных вида: SYNTAX — кривой текст программы; PYTHON_MISMATCH — правильный
        # питоновский код, которого здесь нет. Второй появился, когда отказы на отсутствующие
        # конструкции получили машинный признак: хост по нему копит опыт агента, и мешать их
        # в одну кучу нельзя. Для проверки «разбор отверг» годятся оба.
        self.assertIn(cm.exception.kind, (ErrorKind.SYNTAX, ErrorKind.PYTHON_MISMATCH),
                      "неожиданный вид отказа: %s" % cm.exception.kind)
        return cm.exception

    def test_incomplete_binop(self):
        self._bad("1 +")

    def test_assign_to_literal(self):
        self._bad("1 = 2")

    def test_assign_to_call(self):
        self._bad("f() = 2")

    def test_def_is_supported_now(self):
        """Подпрограммы появились в языке — `def` больше не отвергается.

        Тест перевёрнут, а не удалён: он сторожит, чтобы конструкция не пропала обратно."""
        self._good("def f():\n    pass")
        self._good("def f(x, y):\n    return x + y")

    def test_nested_def_is_still_rejected(self):
        """Правило 1: только нулевой уровень. От этого зависит вся остальная модель — раз
        вложенных функций нет, нет и захвата, и таблица функций одна на прогон."""
        self._bad("def f():\n    def g():\n        pass\n    pass")

    def test_return_outside_function_parses_but_fails_at_run(self):
        """`return` вне функции ловится при ИСПОЛНЕНИИ, а не при разборе.

        Парсер не знает, где окажется инструкция: `return` внутри `if` внутри функции
        разбирается тем же кодом, что и на верхнем уровне. Отвергать его на разборе значило
        бы либо тащить контекст в парсер, либо запрещать законные случаи.

        Проверка исполнением — в `test_functions.py`; здесь фиксируем, что РАЗБОР проходит,
        чтобы кто-нибудь не «починил» это, добавив запрет в парсер."""
        tree("return 5")

    def test_unsupported_import(self):
        self._bad("def f(): import math")

    def test_unclosed_paren(self):
        self._bad("(1 + 2")

    def test_unclosed_bracket(self):
        self._bad("[1, 2")

    def test_augassign_to_tuple(self):
        self._bad("a, b += 1")

    def test_elif_without_if(self):
        self._bad("elif x:\n    pass")

    def test_keyword_as_value(self):
        self._bad("x = if")

    def test_error_has_position(self):
        e = self._bad("1 +")
        self.assertIsNotNone(e.position)


class TestStarUnpacking(unittest.TestCase):

    def _targets(self, src):
        s = one(src)
        assert isinstance(s, ast.Assign)
        return s.targets[0]

    def test_star_last(self):
        t = self._targets("a, *b = x")
        self.assertIsInstance(t, ast.Tuple)
        self.assertIsInstance(t.elts[1], ast.Starred)
        self.assertEqual(t.elts[1].value.id, "b")

    def test_star_first(self):
        t = self._targets("*a, b = x")
        self.assertIsInstance(t.elts[0], ast.Starred)
        self.assertIsInstance(t.elts[1], ast.Name)

    def test_star_middle(self):
        t = self._targets("a, *b, c = x")
        self.assertEqual([type(e).__name__ for e in t.elts], ["Name", "Starred", "Name"])

    def test_star_nested_inner_tuple(self):
        t = self._targets("first, *(a, b) = x")
        self.assertIsInstance(t.elts[1], ast.Starred)
        self.assertIsInstance(t.elts[1].value, ast.Tuple)

    def test_for_star_target(self):
        s = one("for a, *b in items:\n    pass")
        self.assertIsInstance(s, ast.For)
        self.assertIsInstance(s.target.elts[1], ast.Starred)

    # краевые

    def test_two_stars_rejected(self):
        with self.assertRaises(TyphonError) as cm:
            tree("a, *b, *c = x")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_bare_star_assign_rejected(self):
        with self.assertRaises(TyphonError):
            tree("*a = x")               # звёздочка вне () или [] недопустима

    def test_star_in_tuple_value(self):
        node = tree("x = *a, b").body[0].value
        self.assertIsInstance(node, ast.Tuple)
        self.assertIsInstance(node.elts[0], ast.Starred)

    def test_bare_star_expr_rejected(self):
        with self.assertRaises(TyphonError):
            tree("*a")

    def test_aug_star_rejected(self):
        with self.assertRaises(TyphonError):
            tree("*a += 1")


class TestKeywordArgs(unittest.TestCase):

    def test_keyword_only(self):
        e = expr("f(a=1)")
        self.assertEqual(e.args, [])
        self.assertEqual(len(e.keywords), 1)
        self.assertEqual(e.keywords[0].arg, "a")

    def test_mixed_positional_and_keyword(self):
        e = expr("f(1, 2, k=3)")
        self.assertEqual(len(e.args), 2)
        self.assertEqual(len(e.keywords), 1)

    def test_multiple_keywords(self):
        e = expr("f(a=1, b=2)")
        self.assertEqual([k.arg for k in e.keywords], ["a", "b"])

    def test_walrus_arg_is_positional(self):
        # f(x := 5) — это позиционный морж, НЕ именованный аргумент
        e = expr("f(x := 5)")
        self.assertEqual(len(e.args), 1)
        self.assertIsInstance(e.args[0], ast.NamedExpr)
        self.assertEqual(e.keywords, [])

    def test_equality_arg_is_positional(self):
        e = expr("f(a == b)")           # == не =, значит позиционное сравнение
        self.assertEqual(len(e.args), 1)
        self.assertEqual(e.keywords, [])

    def test_method_keyword(self):
        e = expr('"a,b".split(maxsplit=1)')
        self.assertEqual(e.keywords[0].arg, "maxsplit")

    # краевые

    def test_positional_after_keyword_rejected(self):
        with self.assertRaises(TyphonError) as cm:
            tree("f(1, k=2, 3)")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_duplicate_keyword_rejected(self):
        with self.assertRaises(TyphonError):
            tree("f(a=1, a=2)")

    def test_keyword_without_value_rejected(self):
        with self.assertRaises(TyphonError):
            tree("f(a=)")

    def test_attribute_keyword_name_rejected(self):
        with self.assertRaises(TyphonError):
            tree("f(a.b=1)")

    def test_call_unpacking_and_invalid_order(self):
        node = tree('f(*args, **options)').body[0].value
        self.assertIsInstance(node.args[0], ast.Starred)
        self.assertIsInstance(node.keywords[0], ast.MappingUnpack)
        for source in ('f(**options, *args)', 'f(**options, 1)', 'f(*xs for xs in x)'):
            with self.subTest(source=source):
                with self.assertRaises(TyphonError):
                    tree(source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
