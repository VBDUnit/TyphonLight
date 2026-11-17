# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Корректность интерпретатора: выражения, коллекции, вызовы, инструкции, включения, f-строки.

Эталон (оракул) — `eval` настоящего Python В ТЕСТЕ (в библиотеку он не попадает). На чистых
выражениях результат Typhon обязан совпасть с Python. Плюс отдельные проверки: морж,
обращение к необъявленному имени, правило результата, списание стресса.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from tests.correctness._dicthelp import dnat, dnat_deep


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


# Чистые выражения: Typhon должен дать то же, что и Python eval.
ORACLE = [
    "0", "42", "3.14", "-5", "+5", "~5", "- -5", "not not 3",
    "2 + 3", "2 + 3 * 4", "(2 + 3) * 4", "10 - 4 - 3", "2 ** 10",
    "17 // 5", "17 % 5", "7 / 2",
    "5 & 3", "5 | 2", "5 ^ 1", "1 << 4", "256 >> 2",
    "True and False", "True or False", "1 and 2", "0 or 7", "0 and 9", "3 or 4",
    "not 0", "not 5", "2 < 3 and 10 or 0",
    "1 < 2", "2 < 1", "1 < 2 < 3", "1 < 3 < 2", "3 >= 3 >= 1", "1 == 1 != 2",
    "5 if True else 9", "5 if 0 else 9", "1 + 2 if 3 < 4 else 99",
    "'abc'", "'a' + 'b'", "'ab' == 'ab'", "'x' != 'y'",
]


class TestOracle(unittest.TestCase):
    def test_matches_python(self):
        for src in ORACLE:
            self.assertEqual(run(src), eval(src), "расхождение на %r" % src)


class TestWalrus(unittest.TestCase):
    def test_assign_then_read(self):
        self.assertEqual(run("(x := 5) + x"), 10)

    def test_returns_assigned_value(self):
        self.assertEqual(run("(y := 3 * 4)"), 12)


class TestNameError(unittest.TestCase):
    def test_undefined_name(self):
        with self.assertRaises(TyphonError) as cm:
            run("nosuch")
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)


class TestResultRule(unittest.TestCase):
    def test_single_expression_is_result(self):
        self.assertEqual(run("40 + 2"), 42)


class TestSerotonin(unittest.TestCase):
    def test_exhausted_before_finishing(self):
        with self.assertRaises(TyphonError) as cm:
            run("2 + 3 * 4 + 5", serotonin=2)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


# ── коллекции, индексация, срезы ──

ORACLE_2 = [
    "[1, 2, 3]", "[]", "[1, [2, 3], 4]",
    "(1, 2, 3)", "(1,)", "()",
    "{1: 'a', 2: 'b'}", "{}", "{'k': [1, 2]}",
    "[10, 20, 30][1]", "(1, 2, 3)[-1]", "'hello'[1]", "{1: 'a', 2: 'b'}[2]",
    "[1, 2, 3, 4, 5][1:4]", "[1, 2, 3, 4, 5][:3]", "[1, 2, 3, 4, 5][2:]",
    "'hello'[::2]", "[1, 2, 3][::-1]", "(0, 1, 2, 3, 4)[1:4:2]",
    "{(1, 2): 'x'}[(1, 2)]",
    "2 in [1, 2, 3]", "5 not in [1, 2, 3]", "'e' in 'hello'", "1 in {1: 'a'}",
    "[1, 2, 3] + [4, 5]", "[1, 2] * 3", "(1, 2) + (3,)",
]


class TestCollections(unittest.TestCase):
    def test_matches_python(self):
        for src in ORACLE_2:
            self.assertEqual(dnat_deep(run(src)), eval(src), "расхождение на %r" % src)


class TestAttributeRead(unittest.TestCase):
    def test_method_as_value_forbidden(self):
        with self.assertRaises(TyphonError) as cm:
            run("'abc'.upper")
        # метод без скобок — не значение: явный отказ с признаком, а не «нет атрибута»
        self.assertEqual(cm.exception.kind, ErrorKind.PYTHON_MISMATCH)
        self.assertEqual(cm.exception.mismatch, "func-as-value")

    def test_no_data_attribute(self):
        with self.assertRaises(TyphonError) as cm:
            run("[1, 2, 3].foo")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestAccessErrors(unittest.TestCase):
    def test_index_out_of_range(self):
        with self.assertRaises(TyphonError) as cm:
            run("[1, 2, 3][9]")
        self.assertEqual(cm.exception.kind, ErrorKind.INDEX)

    def test_missing_dict_key(self):
        with self.assertRaises(TyphonError) as cm:
            run("{1: 'a'}[2]")
        self.assertEqual(cm.exception.kind, ErrorKind.KEY)

    def test_bad_dict_key(self):
        with self.assertRaises(TyphonError) as cm:
            run("{[1]: 2}")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestCollectionSerotonin(unittest.TestCase):
    def test_building_stresses_serotonin(self):
        with self.assertRaises(TyphonError) as cm:
            run("[1, 2, 3, 4, 5]", serotonin=3)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


# ── вызовы ──

ORACLE_3 = [
    "'hello'.upper()", "'WORLD'.lower()", "'  hi  '.strip()",
    "'a,b,c'.split(',')", "'a b c'.split()", "','.join(['a', 'b', 'c'])",
    "'aXbXc'.replace('X', '-')", "'abcabc'.find('c')", "'banana'.count('a')",
    "'abc'.startswith('ab')", "'abc'.endswith('bc')", "'123'.isdigit()",
    "[3, 1, 2].count(1)", "[1, 2, 3].index(2)", "(1, 2, 2, 3).count(2)",
    "{1: 'a', 2: 'b'}.get(1)", "{1: 'a'}.get(9)",
    "'Hello'.upper().lower()",                 # цепочка вызовов
    "'a,b,c'.split(',')[1]",                   # вызов + индексация
]


class TestCalls(unittest.TestCase):
    def test_method_calls_match_python(self):
        for src in ORACLE_3:
            self.assertEqual(run(src), eval(src), "расхождение на %r" % src)


class TestCallErrors(unittest.TestCase):
    def test_no_such_method(self):
        with self.assertRaises(TyphonError) as cm:
            run("'abc'.nosuchmethod()")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_method_rejects_keyword_args(self):
        with self.assertRaises(TyphonError) as cm:
            run("'abc'.upper(x=1)")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_service_name_banned(self):
        with self.assertRaises(TyphonError) as cm:
            run("'abc'.__class__()")
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_unknown_function_is_stub(self):
        with self.assertRaises(TyphonError) as cm:
            run("nosuchfunc(1, 2)")
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)

    def test_non_callable(self):
        with self.assertRaises(TyphonError) as cm:
            run("(1 + 2)(3)")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


# ── инструкции (присваивание и управление) ──

class TestAssign(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(run("x = 5\nx"), 5)
    def test_uses_previous(self):
        self.assertEqual(run("x = 5\ny = x + 1\ny"), 6)
    def test_chained(self):
        self.assertEqual(run("a = b = 3\na + b"), 6)
    def test_rebind(self):
        self.assertEqual(run("x = 1\nx = 2\nx"), 2)


class TestUnpack(unittest.TestCase):
    def test_tuple(self):
        self.assertEqual(run("a, b = 1, 2\na * 10 + b"), 12)
    def test_from_list(self):
        self.assertEqual(run("a, b, c = [1, 2, 3]\nc"), 3)
    def test_nested(self):
        self.assertEqual(run("(a, b), c = (1, 2), 3\na + b + c"), 6)
    def test_starred_middle(self):
        self.assertEqual(run("a, *b, c = 1, 2, 3, 4, 5\nb"), [2, 3, 4])
    def test_starred_front(self):
        self.assertEqual(run("*a, b = 1, 2, 3\na"), [1, 2])
    def test_starred_empty(self):
        self.assertEqual(run("a, *b = [1]\nb"), [])
    def test_count_mismatch(self):
        with self.assertRaises(TyphonError) as cm:
            run("a, b = [1, 2, 3]")
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)


class TestIndexAssign(unittest.TestCase):
    def test_list(self):
        self.assertEqual(run("lst = [1, 2, 3]\nlst[1] = 20\nlst"), [1, 20, 3])
    def test_dict_existing(self):
        self.assertEqual(dnat(run("d = {1: 'a'}\nd[1] = 'z'\nd")), {1: "z"})
    def test_dict_new_key(self):
        self.assertEqual(dnat(run("d = {}\nd[1] = 'a'\nd")), {1: "a"})


class TestAugAssign(unittest.TestCase):
    def test_int_ops(self):
        self.assertEqual(run("x = 5\nx += 3\nx"), 8)
        self.assertEqual(run("x = 10\nx -= 4\nx"), 6)
        self.assertEqual(run("x = 3\nx *= 4\nx"), 12)
        self.assertEqual(run("x = 7\nx %= 3\nx"), 1)
        self.assertEqual(run("x = 2\nx **= 3\nx"), 8)
        self.assertEqual(run("x = 17\nx //= 5\nx"), 3)
        self.assertEqual(run("x = 6\nx &= 3\nx"), 2)
        self.assertEqual(run("x = 5\nx |= 2\nx"), 7)
        self.assertEqual(run("x = 5\nx ^= 1\nx"), 4)
        self.assertEqual(run("x = 1\nx <<= 4\nx"), 16)
        self.assertEqual(run("x = 256\nx >>= 2\nx"), 64)
    def test_str(self):
        self.assertEqual(run("s = 'a'\ns += 'bc'\ns"), "abc")
        self.assertEqual(run("s = 'ab'\ns *= 3\ns"), "ababab")
    def test_list_iadd_shared_is_in_place(self):
        # список меняется НА МЕСТЕ — общее имя b видит изменение
        self.assertEqual(run("a = [1, 2]\nb = a\na += [3, 4]\nb"), [1, 2, 3, 4])
    def test_list_iadd_tuple(self):
        self.assertEqual(run("a = [1]\na += (2, 3)\na"), [1, 2, 3])
    def test_list_imul_shared_is_in_place(self):
        self.assertEqual(run("a = [1, 2]\nb = a\na *= 3\nb"), [1, 2, 1, 2, 1, 2])
    def test_list_imul_zero_empties(self):
        self.assertEqual(run("a = [1, 2]\na *= 0\na"), [])
    def test_on_index_target(self):
        self.assertEqual(run("lst = [1, 2, 3]\nlst[0] += 10\nlst"), [11, 2, 3])
    def test_list_iadd_bad_type(self):
        with self.assertRaises(TyphonError) as cm:
            run("a = [1]\na += 5")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
    def test_list_imul_bad_type(self):
        with self.assertRaises(TyphonError) as cm:
            run("a = [1]\na *= 'x'")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
    def test_undefined_name(self):
        with self.assertRaises(TyphonError) as cm:
            run("x += 1")
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)


class TestControlFlow(unittest.TestCase):
    def test_if_elif_else(self):
        self.assertEqual(run("x = 2\nif x > 5:\n    r = 'a'\nelif x > 1:\n    r = 'b'\nelse:\n    r = 'c'\nr"), "b")
    def test_if_false_no_else(self):
        self.assertEqual(run("r = 0\nif False:\n    r = 1\nr"), 0)
    def test_while(self):
        self.assertEqual(run("i = 0\ns = 0\nwhile i < 5:\n    s += i\n    i += 1\ns"), 10)
    def test_for_list(self):
        self.assertEqual(run("s = 0\nfor x in [1, 2, 3, 4]:\n    s += x\ns"), 10)
    def test_for_string(self):
        self.assertEqual(run("r = ''\nfor c in 'abc':\n    r += c\nr"), "abc")
    def test_for_dict_keys(self):
        self.assertEqual(run("ks = []\nfor k in {1: 9, 2: 9, 3: 9}:\n    ks += [k]\nks"), [1, 2, 3])
    def test_for_tuple_unpack(self):
        self.assertEqual(run("s = 0\nfor a, b in [(1, 2), (3, 4)]:\n    s += a * b\ns"), 14)
    def test_nested_loops(self):
        self.assertEqual(run("s = 0\nfor i in [1, 2]:\n    for j in [10, 20]:\n        s += i * j\ns"), 90)
    def test_break(self):
        self.assertEqual(run("s = 0\nfor x in [1, 2, 3, 4, 5]:\n    if x == 3:\n        break\n    s += x\ns"), 3)
    def test_continue(self):
        self.assertEqual(run("s = 0\nfor x in [1, 2, 3, 4]:\n    if x == 2:\n        continue\n    s += x\ns"), 8)
    def test_pass(self):
        self.assertEqual(run("if True:\n    pass\nr = 5\nr"), 5)


class TestStmtErrors(unittest.TestCase):
    def test_attribute_assign(self):
        with self.assertRaises(TyphonError) as cm:
            run("x = 5\nx.y = 1")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
    def test_break_outside_loop(self):
        with self.assertRaises(TyphonError) as cm:
            run("break")
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)
    def test_slice_assign_rejected(self):
        with self.assertRaises(TyphonError):
            run("lst = [1, 2, 3]\nlst[0:2] = [9]")
    def test_for_non_iterable(self):
        with self.assertRaises(TyphonError) as cm:
            run("for x in 5:\n    pass")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


# ── включения списков и словарей ──

ORACLE_5 = [
    "[x * 2 for x in [1, 2, 3]]",
    "[x for x in [1, 2, 3, 4] if x % 2 == 0]",
    "[x + y for x in [1, 2] for y in [10, 20]]",
    "[[y for y in [1, 2]] for x in [1, 2]]",
    "[a + b for a, b in [(1, 2), (3, 4)]]",
    "[x for x in [1, 2, 3, 4, 5, 6] if x % 2 == 0 if x > 2]",
    "[c for c in 'abc']",
    "[x for x in []]",
    "{x: x * x for x in [1, 2, 3]}",
    "{k: v for k, v in [(1, 'a'), (2, 'b')]}",
    "{x: x for x in [1, 2, 3, 4] if x > 2}",
    "{x: 0 for x in []}",
]


class TestComprehensions(unittest.TestCase):
    def test_matches_python(self):
        for src in ORACLE_5:
            self.assertEqual(dnat_deep(run(src)), eval(src), "расхождение на %r" % src)

    def test_reads_outer_name(self):
        self.assertEqual(run("n = 10\n[x + n for x in [1, 2, 3]]"), [11, 12, 13])


class TestComprehensionScope(unittest.TestCase):
    def test_variable_does_not_leak(self):
        with self.assertRaises(TyphonError) as cm:
            run("q = [x for x in [1, 2, 3]]\nx")
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)

    def test_unpacked_names_do_not_leak(self):
        with self.assertRaises(TyphonError) as cm:
            run("q = [a + b for a, b in [(1, 2)]]\na")
        self.assertEqual(cm.exception.kind, ErrorKind.NAME)

    def test_shadowed_name_restored(self):
        self.assertEqual(run("x = 99\nq = [x for x in [1, 2, 3]]\nx"), 99)


class TestComprehensionErrors(unittest.TestCase):
    def test_non_iterable_source(self):
        with self.assertRaises(TyphonError) as cm:
            run("[x for x in 5]")
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_nested_format_spec(self):
        # указатель формата — мини-f-строка: вложенные поля вычисляются во время работы.
        # Образец — настоящий format()/f-строка Python.
        self.assertEqual(run('x = 42\nw = 6\nf"{x:{w}}"'), format(42, "6"))
        self.assertEqual(run('x = 3.14159\nw = 8\np = 2\nf"{x:{w}.{p}f}"'), format(3.14159, "8.2f"))
        self.assertEqual(run('x = 7\nw = 5\nf"{x:>{w}}"'), format(7, ">5"))          # выравнивание + ширина
        self.assertEqual(run('x = 7\nw = 5\nc = "*"\nf"{x:{c}>{w}}"'), format(7, "*>5"))  # заполнитель
        self.assertEqual(run('x = 3.14159\np = 3\nf"{x:.{p}f}"'), format(3.14159, ".3f"))  # только точность
        self.assertEqual(run('x = 42\nf"{x:{2 + 4}}"'), format(42, "6"))             # выражение в поле указателя
        self.assertEqual(run('s = "hi"\nw = 5\nf"{s:>{w}}"'), format("hi", ">5"))
        self.assertEqual(run('x = 42\nw = 6\nf"{x=:{w}}"'), "x=" + format(42, "6"))  # отладка + вложенный
        self.assertEqual(run('x = 5\nw = 4\nz = 1\nf"{x:{w:{z}}}"'),
                         format(5, format(4, "1")))   # двойная вложенность (Python 3.11 её не разбирает)


if __name__ == "__main__":
    unittest.main()


class TestFStrings(unittest.TestCase):
    """f-строки (5.6.6): куски, подстановки, преобразования !s/!r/!a, формат, отладочная {x=}.
    Ожидаемые строки сверены с настоящим Python."""

    def test_basic_and_expr(self):
        self.assertEqual(run('f"{1 + 1}"'), "2")
        self.assertEqual(run('x = 42\nf"x={x}"'), "x=42")
        self.assertEqual(run('a = 3\nb = 4\nf"{a * b}"'), "12")
        self.assertEqual(run('name = "мир"\nf"привет, {name}!"'), "привет, мир!")

    def test_braces_escaped(self):
        self.assertEqual(run('f"{{not a field}}"'), "{not a field}")
        self.assertEqual(run('x = 1\nf"{{{x}}}"'), "{1}")

    def test_conversions(self):
        self.assertEqual(run('s = "hi"\nf"{s!r}"'), repr("hi"))
        self.assertEqual(run('s = "hi"\nf"{s!s}"'), "hi")
        self.assertEqual(run('f"{\"кот\"!a}"'), ascii("кот"))

    def test_format_spec(self):
        self.assertEqual(run('f"{3.14159:.2f}"'), format(3.14159, ".2f"))
        self.assertEqual(run('f"{255:#x}"'), format(255, "#x"))
        self.assertEqual(run('f"{42:>6}"'), format(42, ">6"))
        self.assertEqual(run('f"{7:04d}"'), format(7, "04d"))

    def test_scalars_and_containers(self):
        self.assertEqual(run('f"{True} {False} {None}"'), "True False None")
        self.assertEqual(run('f"{[1, 2, 3]}"'), str([1, 2, 3]))
        self.assertEqual(run('f"{(1,)}"'), str((1,)))
        self.assertEqual(run('d = {1: "a"}\nf"{d}"'), str({1: "a"}))

    def test_debug_form(self):
        self.assertEqual(run('x = 5\nf"{x=}"'), "x=5")
        self.assertEqual(run('x = 5\nf"{x = }"'), "x = 5")
        self.assertEqual(run('x = 3.14159\nf"{x=:.2f}"'), "x=3.14")
        self.assertEqual(run('s = "hi"\nf"{s=}"'), "s='hi'")        # по умолчанию repr
        self.assertEqual(run('s = "hi"\nf"{s=!s}"'), "s=hi")
        self.assertEqual(run('a = 2\nb = 3\nf"{a + b=}"'), "a + b=5")
        self.assertEqual(run('a = 2\nb = 2\nf"{a == b=}"'), "a == b=True")

    def test_honest_field_string_escapes(self):
        # ЭКРАНИРОВАННЫЕ кавычки внутри строкового литерала поля — прежняя наивная эвристика тут
        # ломалась («незакрытая подстановка»); честный пропуск строк это чинит.
        self.assertEqual(run(r'''f"{'a\'b'}"'''), "a'b")
        self.assertEqual(run(r'''f'{"a\"b"}' '''.strip()), 'a"b')
        self.assertEqual(run(r'''f"{'a\':b'}"'''), "a':b")        # экран. кавычка + двоеточие внутри
        self.assertEqual(run(r'''f"{'a\'}b'}"'''), "a'}b")        # экран. кавычка + скобка внутри

    def test_honest_field_specials_in_string(self):
        # ':' '!' '=' '}' ВНУТРИ строкового литерала — не терминаторы поля
        self.assertEqual(run('''f"{'a:b'}"'''), "a:b")
        self.assertEqual(run('''f"{'a}b'}"'''), "a}b")
        self.assertEqual(run('''f"{'a!b'}"'''), "a!b")
        self.assertEqual(run('''f"{'a=b'}"'''), "a=b")
        self.assertEqual(run('''f"{'a:b'!r}"'''), repr("a:b"))    # !r после строкового литерала

    def test_honest_field_brackets_and_nesting(self):
        self.assertEqual(run('f"{ {1: 2} }"'), str({1: 2}))          # словарь-литерал как выражение поля
        self.assertEqual(run("L = [1, 2, 3, 4]\nf'{L[1:3]}'"), str([2, 3]))  # срез (двоеточие внутри [])
        self.assertEqual(run("x = 5\nf\"{f'{x}'}\""), "5")           # вложенная f-строка как выражение
        self.assertEqual(run("f\"{'''hi'''}\""), "hi")              # тройные кавычки в поле

    def test_honest_field_whitespace(self):
        # пробелы ВОКРУГ выражения (как разрешает Python) — не отступ
        self.assertEqual(run('x = 5\nf"{ x }"'), "5")
        self.assertEqual(run('x = 5\nf"{  x  =}"'), "  x  =5")       # отладка сохраняет пробелы

    def test_honest_field_operators_vs_terminators(self):
        # ==, != не путаются с отладочным '=' и преобразованием '!'
        self.assertEqual(run('a = 1\nb = 1\nf"{a == b}"'), "True")
        self.assertEqual(run('a = 1\nb = 2\nf"{a != b}"'), "True")
        self.assertEqual(run('a = 1\nb = 1\nf"{a == b!r}"'), "True")
        self.assertEqual(run('a = 1\nb = 1\nf"{a == b=}"'), "a == b=True")


if __name__ == "__main__":
    unittest.main()
