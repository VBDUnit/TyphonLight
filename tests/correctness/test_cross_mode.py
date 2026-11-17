# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Сверка трёх режимов запуска по ВСЕЙ поверхности языка (шаг 8 стадии 8).

Идея: публичный `run` (в отдельном процессе и в текущем) должен давать ровно то же, что внутреннее ядро
`__run_internal`, которому доверяем (его валидируют ~1200 внутриязыковых тестов). Поэтому ядро — ЭТАЛОН:
для каждой программы гоним ядро, публичный `run` с флагом текущего процесса и публичный `run` в отдельном
процессе, и сверяем все три.

Сверяем ЗНАЧЕНИЕ (==) при успехе и ВИД ошибки при отказе. Остаток серотонина НЕ сверяем — в отдельном
процессе он всегда меньше (плата за перевозку), это нормально. Запас заведомо большой, чтобы ничего не
выгорало ни в одном режиме (разные пороги выгорания не должны маскировать расхождение).

Ожидаемые значения НЕ хардкодим — эталон берётся из ядра на прогоне (нет риска ошибиться руками). Но
ожидаем УСПЕХ для `_ok` (ловит опечатку, превратившую программу в ошибку) и КОНКРЕТНЫЙ вид ошибки для
`_err`.

Не входит (покрыто отдельно / непереносимо через процесс): сохранение тождества ссылок и циклы
(`test_integration_process`), серотонин-специфичное (остаток по режимам разный), несериализуемые
результаты (Pattern из `tre.compile`)."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light import run, ErrorKind
from typhon_light.evaluator import __run_internal as _core
from typhon_light.api import _shutdown

B = 10 ** 7


# ─────────────────────────── успешные программы (имя, исходник) ───────────────────────────

ATOMS = [
    ("none", "None"), ("true", "True"), ("false", "False"),
    ("int", "42"), ("neg_int", "-17"), ("huge_int", "10 ** 40"),
    ("float", "3.14"), ("str", "'привет'"), ("empty_str", "''"),
    ("list", "[1, 2, 3]"), ("dict", "{'a': 1, 'b': 2}"), ("tuple", "(1, 2, 3)"),
    ("nested", "[[1, {'k': (2, 3)}], []]"),
]

ARITHMETIC = [
    ("add", "2 + 3"), ("sub", "10 - 4"), ("mul", "6 * 7"), ("truediv", "7 / 2"),
    ("floordiv", "7 // 2"), ("mod", "17 % 5"), ("pow", "2 ** 10"),
    ("neg", "-(3 + 4)"), ("pos", "+5"), ("mixed", "(2 + 3) * 4 - 10 // 3"),
    ("int_float", "5 + 2.5"),
]

COMPARISON = [
    ("eq", "5 == 5"), ("ne", "5 != 6"), ("lt", "3 < 4"), ("le", "4 <= 4"),
    ("gt", "5 > 2"), ("ge", "5 >= 5"), ("chained", "1 < 2 < 3 < 4"),
    ("chained_false", "1 < 2 > 5"), ("is", "a = 5\nb = 5\na is b"),
    ("isnot", "[1] is not [1]"), ("in", "3 in [1, 2, 3]"), ("notin", "9 not in [1, 2, 3]"),
    ("in_str", "'ll' in 'hello'"), ("in_dict", "'a' in {'a': 1}"),
]

BOOL_BITWISE = [
    ("and", "True and False"), ("or", "False or 7"), ("not", "not False"),
    ("and_chain", "1 and 2 and 3"), ("or_short", "0 or '' or 'x'"),
    ("bitand", "5 & 3"), ("bitor", "5 | 2"), ("bitxor", "5 ^ 1"),
    ("invert", "~5"), ("lshift", "1 << 4"), ("rshift", "16 >> 2"),
]

STRINGS = [
    ("concat", "'foo' + 'bar'"), ("repeat", "'ab' * 3"), ("len", "len('hello')"),
    ("index", "'hello'[1]"), ("slice", "'hello'[1:4]"), ("slice_neg", "'hello'[-3:]"),
    ("slice_step", "'abcdef'[::2]"), ("lower", "'HELLO'.lower()"), ("upper", "'hi'.upper()"),
    ("strip", "'  x  '.strip()"), ("lstrip", "'xxy'.lstrip('x')"), ("rstrip", "'yxx'.rstrip('x')"),
    ("split", "'a,b,c'.split(',')"), ("join", "'-'.join(['a', 'b', 'c'])"),
    ("replace", "'aaa'.replace('a', 'b')"), ("find", "'hello'.find('ll')"),
    ("count", "'banana'.count('a')"), ("startswith", "'hello'.startswith('he')"),
    ("endswith", "'hello'.endswith('lo')"), ("isdigit", "'123'.isdigit()"),
    ("isalpha", "'abc'.isalpha()"), ("isspace", "'   '.isspace()"),
]

FSTRINGS = [
    ("basic", "x = 5\nf'value={x}'"), ("expr", "f'{2 + 3}'"),
    ("conversion", "x = 'hi'\nf'{x!r}'"), ("format_spec", "x = 3.14159\nf'{x:.2f}'"),
    ("multi", "a = 1\nb = 2\nf'{a}+{b}={a + b}'"),
]

NUMBERS = [
    ("decimal_arith", "Decimal('1.5') + Decimal('2.5')"),
    ("decimal_mul", "Decimal('0.1') * Decimal('3')"),
    ("int_decimal_coerce", "1 + Decimal('2.5')"),
    ("divmod", "divmod(17, 5)"), ("pow_mod", "pow(2, 10, 1000)"),
    ("round", "round(3.14159, 2)"), ("abs", "abs(-7)"),
    ("bool_as_int", "True + True + False"),
]

LISTS = [
    ("literal_index", "[10, 20, 30][1]"), ("neg_index", "[1, 2, 3][-1]"),
    ("slice", "[1, 2, 3, 4, 5][1:4]"), ("slice_step", "[0, 1, 2, 3, 4, 5][::2]"),
    ("seq_repeat", "[0] * 4"), ("concat", "[1, 2] + [3, 4]"),
    ("append", "x = [1, 2]\nx.append(3)\nx"), ("extend", "x = [1]\nx.extend([2, 3])\nx"),
    ("insert", "x = [1, 3]\nx.insert(1, 2)\nx"), ("pop", "x = [1, 2, 3]\nx.pop()\nx"),
    ("remove", "x = [1, 2, 3]\nx.remove(2)\nx"), ("sort", "x = [3, 1, 2]\nx.sort()\nx"),
    ("reverse", "x = [1, 2, 3]\nx.reverse()\nx"), ("index_m", "[10, 20, 30].index(20)"),
    ("count_m", "[1, 1, 2].count(1)"), ("subscript_assign", "x = [1, 2, 3]\nx[0] = 9\nx"),
    ("comp", "[i * i for i in range(5)]"), ("comp_if", "[i for i in range(10) if i % 2 == 0]"),
    ("comp_multi", "[a * b for a in [1, 2] for b in [10, 20]]"),
    ("copy", "x = [1, 2]\nc = x.copy()\nc.append(3)\nx"),
    ("clear", "x = [1, 2, 3]\nx.clear()\nx"),
]

DICTS = [
    ("literal", "{'a': 1, 'b': 2}"), ("subscript", "{'a': 1}['a']"),
    ("get", "{'a': 1}.get('b', 0)"), ("keys", "sorted({'a': 1, 'b': 2}.keys())"),
    ("values", "sorted({'a': 1, 'b': 2}.values())"),
    ("items", "sorted({'a': 1}.items())"), ("update", "d = {'a': 1}\nd.update({'b': 2})\nsorted(d.items())"),
    ("pop", "d = {'a': 1, 'b': 2}\nd.pop('a')\nsorted(d.items())"),
    ("setdefault", "d = {}\nd.setdefault('x', 5)\nd['x']"),
    ("subscript_assign", "d = {}\nd['k'] = 7\nd['k']"),
    ("comp", "{k: len(k) for k in ['a', 'bb', 'ccc']}"),
    ("clear", "d = {'a': 1, 'b': 2}\nd.clear()\nd"),
    ("copy", "d = {'a': 1}\nc = d.copy()\nc['b'] = 2\nsorted(d.items())"),
]

TUPLES = [
    ("literal", "(1, 2, 3)"), ("index", "(10, 20)[1]"), ("count", "(1, 1, 2).count(1)"),
    ("index_m", "(5, 6, 7).index(6)"), ("unpack", "a, b = 1, 2\n[a, b]"),
    ("unpack_list", "a, b, c = [1, 2, 3]\n[a, b, c]"),
    ("starred", "a, *b = [1, 2, 3, 4]\n[a, b]"), ("swap", "a, b = 1, 2\na, b = b, a\n[a, b]"),
]

CONTROL = [
    ("if", "x = 5\nif x > 3:\n    r = 'big'\nelse:\n    r = 'small'\nr"),
    ("while", "i = 0\ns = 0\nwhile i < 5:\n    s = s + i\n    i = i + 1\ns"),
    ("for", "s = 0\nfor x in [1, 2, 3, 4]:\n    s = s + x\ns"),
    ("for_tuple", "s = 0\nfor a, b in [(1, 2), (3, 4)]:\n    s = s + a * b\ns"),
    ("break", "r = 0\nfor i in range(100):\n    if i == 5:\n        break\n    r = i\nr"),
    ("continue", "s = 0\nfor i in range(6):\n    if i % 2 == 0:\n        continue\n    s = s + i\ns"),
    ("ternary", "10 if 2 > 1 else 20"), ("pass", "if True:\n    pass\n42"),
    ("nested_loop", "n = 0\nfor i in range(3):\n    for j in range(3):\n        n = n + 1\nn"),
]

ASSIGNMENT = [
    ("aug_add", "x = 5\nx += 3\nx"), ("aug_mul", "x = 2\nx *= 5\nx"),
    ("aug_list", "x = [1]\nx += [2, 3]\nx"), ("multi", "a = b = 7\n[a, b]"),
    ("walrus", "(n := 10)\nn"), ("walrus_in_expr", "[y := 5, y + 1]"),
]

BUILTINS = [
    ("len", "len([1, 2, 3])"), ("abs", "abs(-9)"), ("min", "min([3, 1, 2])"),
    ("max", "max([3, 1, 2])"), ("sum", "sum([1, 2, 3, 4])"), ("sorted", "sorted([3, 1, 2])"),
    ("sorted_rev", "sorted([1, 3, 2], reverse=True)"), ("range", "list(range(5))"),
    ("range_step", "list(range(0, 10, 2))"), ("enumerate", "list(enumerate(['a', 'b']))"),
    ("zip", "list(zip([1, 2], [3, 4]))"), ("reversed", "list(reversed([1, 2, 3]))"),
    ("all", "all([True, True, False])"), ("any", "any([False, False, True])"),
    ("type", "type(5)"), ("str", "str(42)"), ("int", "int('17')"),
    ("int_base", "int('ff', 16)"), ("float", "float('2.5')"), ("repr", "repr('x')"),
    ("chr", "chr(65)"), ("ord", "ord('A')"), ("hex", "hex(255)"),
    ("bin", "bin(5)"), ("oct", "oct(8)"), ("bool", "bool(0)"),
    ("isinstance", "isinstance(5, int)"), ("hash", "hash('abc')"), ("list_ctor", "list((1, 2, 3))"),
    ("tuple_ctor", "tuple([1, 2])"), ("dict_ctor", "sorted(dict([('a', 1)]).items())"),
]

REGEX = [
    ("search_group", "tre.search('(\\\\d+)', 'ab123cd').group(0)"),
    ("search_span", "tre.search('\\\\d+', 'ab123cd').span()"),
    ("search_snapshot", "tre.search('(\\\\w)(\\\\d)', 'x5')"),
    ("search_none", "bool(tre.search('z', 'abc'))"),
    ("match", "bool(tre.match('\\\\d+', '12ab'))"),
    ("fullmatch", "bool(tre.fullmatch('\\\\d+', '123'))"),
    ("findall", "tre.findall('\\\\d', 'a1b2c3')"),
    ("sub", "tre.sub('\\\\d', 'X', 'a1b2')"),
    ("subn", "tre.subn('\\\\d', 'X', 'a1b2')"),
    ("split", "tre.split(',', 'a,b,c')"),
    ("finditer_materialized", "[m.group(0) for m in tre.finditer('\\\\d', 'a1b2c3')]"),
    ("escape", "tre.escape('a.b*c')"),
    ("flags", "tre.findall('a', 'aAaA', tre.I)"),
]

NESTED = [
    ("eval", "eval('2 + 3')"), ("exec", "exec('x = 7')\nx"),
]

INPUTS = [
    ("simple", "x * 2", {"x": 21}),
    ("two", "a + b", {"a": 20, "b": 22}),
    ("struct", "len(items) + total", {"items": [1, 2, 3], "total": 10}),
    ("dict_in", "cfg['n'] * 2", {"cfg": {"n": 5}}),
    ("decimal_in", "x + Decimal('0.5')", {"x": __import__("decimal").Decimal("1.5")}),
]

# ─────────────────────────── ошибки (имя, исходник, вид) ───────────────────────────

ERRORS = [
    ("div_zero", "1 / 0", ErrorKind.ZERO_DIVISION),
    ("floordiv_zero", "1 // 0", ErrorKind.ZERO_DIVISION),
    ("mod_zero", "5 % 0", ErrorKind.ZERO_DIVISION),
    ("undefined", "nope_undefined", ErrorKind.NAME),
    ("index_oob", "[1, 2][9]", ErrorKind.INDEX),
    ("str_index_oob", "'ab'[5]", ErrorKind.INDEX),
    ("key_missing", "{}['x']", ErrorKind.KEY),
    ("type_add", "1 + 'a'", ErrorKind.TYPE),
    ("type_no_attr", "(5).nonexistent", ErrorKind.TYPE),
    ("type_float_decimal", "1.5 + Decimal('2.5')", ErrorKind.TYPE),
    ("value_unpack", "a, b = [1, 2, 3]", ErrorKind.VALUE),
]

# ⚠ `def` УБРАН из списка: подпрограммы появились в языке. Вложенное объявление
# по-прежнему отвергается (правило 1) — оно и стоит вместо него.
OMITTED = [
    ("вложенный def", "def f():\n    def g():\n        pass\n    pass"),
    ("lambda", "g = lambda x: x"),
    ("class", "class C:\n    pass"),
    ("import-star", "from math import *"),
    ("except-star", "try:\n    pass\nexcept* Exception:\n    pass"),
    ("with", "with x:\n    pass"),
]


class _Base(unittest.TestCase):
    def tearDown(self):
        _shutdown()

    def _ok(self, name, src, inputs=None):
        core = _core(src, B, inputs)
        self.assertTrue(core.ok, "%s: ядро не ок (%s)" % (name, "" if core.ok else core.error.kind))
        cur = run(src, B, inputs=inputs, DANGER_run_in_current_process=True)
        proc = run(src, B, inputs=inputs)
        self.assertTrue(cur.ok, "%s: текущий процесс не ок (%s)" % (name, "" if cur.ok else cur.error.kind))
        self.assertTrue(proc.ok, "%s: отдельный процесс не ок (%s)" % (name, "" if proc.ok else proc.error.kind))
        self.assertEqual(core.value, cur.value, "%s: текущий процесс разошёлся с ядром" % name)
        self.assertEqual(core.value, proc.value, "%s: отдельный процесс разошёлся с ядром" % name)

    def _err(self, name, src, kind):
        core = _core(src, B)
        self.assertFalse(core.ok, "%s: ядро неожиданно ок" % name)
        self.assertEqual(core.error.kind, kind, "%s: ядро дало %s, ждали %s" % (name, core.error.kind, kind))
        cur = run(src, B, DANGER_run_in_current_process=True)
        proc = run(src, B)
        self.assertFalse(cur.ok, "%s: текущий процесс неожиданно ок" % name)
        self.assertFalse(proc.ok, "%s: отдельный процесс неожиданно ок" % name)
        self.assertEqual(cur.error.kind, kind, "%s: текущий дал %s" % (name, cur.error.kind))
        self.assertEqual(proc.error.kind, kind, "%s: процесс дал %s" % (name, proc.error.kind))


def _make_ok_test(battery):
    def test(self):
        for entry in battery:
            name, src = entry[0], entry[1]
            inputs = entry[2] if len(entry) > 2 else None
            with self.subTest(name):
                self._ok(name, src, inputs)
    return test


class TestSuccessAcrossModes(_Base):
    test_atoms = _make_ok_test(ATOMS)
    test_arithmetic = _make_ok_test(ARITHMETIC)
    test_comparison = _make_ok_test(COMPARISON)
    test_bool_bitwise = _make_ok_test(BOOL_BITWISE)
    test_strings = _make_ok_test(STRINGS)
    test_fstrings = _make_ok_test(FSTRINGS)
    test_numbers = _make_ok_test(NUMBERS)
    test_lists = _make_ok_test(LISTS)
    test_dicts = _make_ok_test(DICTS)
    test_tuples = _make_ok_test(TUPLES)
    test_control = _make_ok_test(CONTROL)
    test_assignment = _make_ok_test(ASSIGNMENT)
    test_builtins = _make_ok_test(BUILTINS)
    test_regex = _make_ok_test(REGEX)
    test_nested_eval = _make_ok_test(NESTED)
    test_inputs = _make_ok_test(INPUTS)


class TestErrorsAcrossModes(_Base):
    def test_error_kinds(self):
        for name, src, kind in ERRORS:
            with self.subTest(name):
                self._err(name, src, kind)

    def test_omitted_features_rejected(self):
        for name, src in OMITTED:
            with self.subTest(name):
                # PYTHON_MISMATCH, а не SYNTAX: отсутствующая конструкция — правильный
                # питоновский код, которого здесь нет, и хост копит по нему опыт агента.
                self._err(name, src, ErrorKind.PYTHON_MISMATCH)


if __name__ == "__main__":
    unittest.main()
