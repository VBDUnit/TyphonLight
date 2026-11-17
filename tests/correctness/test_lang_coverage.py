# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""
Адресное покрытие АВТООПОЗНАВАЕМЫХ возможностей Typhon (этап 4). Цель: каждой возможности, бывшей под
10 кейсов по ревизии Стадии 3, дать ≥10 РАЗЛИЧНЫХ осмысленных кейсов. Самодостаточно.

  • PY_DIFF — дифференциал с Python (методы словарей/списков/строк через язык, операторы, сравнения,
    builtins, срезы, генераторы, распаковка, f-строки, управление). Источники генерируются шаблонами
    с варьированием — компактно и заведомо ≥10 различных на возможность.
  • omit_* (FIXED-отказ) — Typhon ОТВЕРГАЕТ намеренно отсутствующие фичи (class/import/lambda/
    try/with/генвыражение) и то, чего нет в `def` (вложенные объявления, звёздочки, значения по
    умолчанию). Истина — наш отказ.
  • bi_id/eval/exec/exit (FIXED) — поведение зашито (песочница), сверяется с зашитым ожиданием.

Покрытие меряется автодетекцией по реальным входам (аудит); расхождение с Python = реальный сигнал.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tests.correctness._langhelp import diff_py, rejects, run_ty


# ───────────────────────── генераторы PY_DIFF источников ─────────────────────────

def _dict_sources():
    out = []
    dicts = ["{'a': 1}", "{'a': 1, 'b': 2}", "{'x': 10, 'y': 20, 'z': 30}", "{'k': 5, 'm': 6}",
             "{'one': 1, 'two': 2}", "{'a': 1, 'b': 2, 'c': 3}", "{'q': 9, 'r': 8}", "{'n': 1, 'p': 2}",
             "{'aa': 1, 'bb': 2}", "{'z': 26, 'y': 25}", "{'h': 7, 'i': 8, 'j': 9}"]
    for d in dicts:
        out.append("d = %s\n[sorted(d.keys()), sorted(d.values())]" % d)
        out.append("d = %s\nsorted(d.items())" % d)
    for k in ["'a'", "'x'", "'k'", "'one'", "'q'", "'z'", "'h'", "'bb'", "'n'", "'missing'", "'p'"]:
        out.append("d = {'a': 1, 'x': 2, 'k': 3, 'q': 4}\n[d.get(%s), d.get(%s, 99)]" % (k, k))
    big = "{'a': 1, 'b': 2, 'x': 3, 'y': 4, 'k': 5, 'm': 6, 'one': 7, 'two': 8, 'q': 9, 'r': 10, 'h': 11}"
    for k in ["'a'", "'b'", "'x'", "'y'", "'k'", "'m'", "'one'", "'two'", "'q'", "'r'", "'h'"]:
        out.append("d = %s\nv = d.pop(%s, 0)\n[v, len(d)]" % (big, k))
    for i in range(11):
        out.append("d = {'a': 1}\nd.update({'b': %d, 'c': %d})\nsorted(d.items())" % (i, i + 1))
        out.append("d = {'a': %d, 'b': 2}\nd.clear()\nlen(d)" % i)
        out.append("d = {'a': %d, 'b': 2}\ne = d.copy()\n[sorted(e.keys()), len(e)]" % i)
        out.append("d = {'a': 1}\nd.setdefault('b', %d)\nd.setdefault('a', 99)\nsorted(d.items())" % i)
        out.append("d = {'k%d': %d}\nd['k%d']" % (i, i, i))                       # subscript_dict
    return out


def _list_sources():
    out = []
    for i in range(11):
        out.append("a = [%d]\na.append(%d)\na" % (i, i + 1))
        out.append("a = [1, 2, 3, %d]\nv = a.pop()\n[v, a]" % i)
        out.append("a = [1, 3]\na.insert(1, %d)\na" % i)
        out.append("a = [%d]\na.extend([1, 2])\na" % i)
        out.append("[%d, 1, 2, %d].index(%d)" % (i, i, i))
        out.append("[%d, %d, 1, %d].count(%d)" % (i, i, i, i))
        out.append("a = [1, 2, %d, 7]\na.remove(%d)\na" % (i, i) if i in (1, 2, 7)
                    else "a = [1, 2, %d]\na.remove(%d)\na" % (i, i))
        out.append("a = [1, 2, %d]\na.reverse()\na" % i)
        out.append("a = [%d, 1, 2]\na.clear()\na" % i)
        out.append("[%d, 1, 2].copy()" % i)
        out.append("a = [3, %d, 1]\na.sort()\na" % i)
    return out


def _tuple_sources():
    out = []
    for i in range(11):
        out.append("(%d, 1, 2, %d).count(%d)" % (i, i, i))
        out.append("(%d, 5, 6).index(%d)" % (i, i))
    return out


def _str_sources():
    out = []
    words = ["'Hello'", "'WORLD'", "'  pad  '", "'abc'", "'a,b,c'", "'foofoo'", "'Test123'",
             "'   '", "'MixedCase'", "'xyz'", "'Banana'"]
    for w in words:
        out += ["%s.upper()" % w, "%s.lower()" % w, "%s.strip()" % w, "%s.lstrip()" % w,
                "%s.rstrip()" % w, "%s.isspace()" % w, "%s.isalpha()" % w, "%s.isdigit()" % w,
                "%s.startswith('a')" % w, "%s.endswith('o')" % w, "%s.find('o')" % w,
                "%s.count('o')" % w, "%s.replace('o', 'X')" % w]
    for sep in ["','", "'-'", "''", "' '", "'::'", "'|'", "'/'", "'+'", "'.'", "'_'", "';'"]:
        out.append("%s.join(['a', 'b', 'c'])" % sep)
    return out


def _op_sources():
    out = []
    for i in range(11):
        out += ["~%d" % i, "~(-%d)" % (i + 1), "%d & %d" % (i + 5, 3), "%d | %d" % (i, 2),
                "%d ^ %d" % (i, 1), "%d << %d" % (i, 2), "%d >> %d" % (i * 4, 1),
                "[%d] * 3" % i, "'ab' * %d" % i, "%d / %d" % (i + 1, 2), "%d / 4" % (i + 10)]
    return out


def _cmp_sources():
    out = []
    for i in range(11):
        out += ["%d is None" % i, "None is None", "True is True",
                "%d is not None" % i, "True is not False", "'a' is not None",
                "%d not in [1, 2, 3]" % i, "'x' not in 'abc'",
                "%d >= 5" % i, "%d <= 5" % i, "%d != 7" % i]
    return out


def _builtin_sources():
    out = []
    letters = "abcdefghijk"
    for i in range(11):
        out += ["oct(%d)" % (i * 8), "bin(%d)" % (i * 3), "hex(%d)" % (i * 16),
                "dict([('a', %d), ('b', 2)])" % i, "tuple([%d, 1, 2])" % i,
                "any([0, %d])" % i, "all([1, %d])" % i, "divmod(%d, 3)" % (i + 10),
                "float(%d)" % i, "float('%d.5')" % i, "min([%d, 1, 2])" % i, "max(%d, 5, 3)" % i,
                "ord('%s')" % letters[i], "chr(%d)" % (65 + i), "repr(%d)" % i, "repr('s%d')" % i,
                "abs(-%d)" % i, "abs(%d)" % i, "sum([%d, 1, 2])" % i]
    out += ["int('ff', 16)", "int('10', 2)", "int('777', 8)", "int('z', 36)", "int('100', 16)",
            "int('1010', 2)", "int('beef', 16)", "int('cafe', 16)", "int('17', 8)", "int('ZZ', 36)",
            "int('-1f', 16)"]
    return out


def _slice_comp_sources():
    out = []
    for i in range(11):
        out += ["'abcdefgh'[-%d:]" % (i + 1), "[1,2,3,4,5][-%d:]" % (i % 4 + 1),
                "[1,2,3,4,5][-%d]" % (i % 4 + 1),                                    # subscript_neg
                "[x + y for x in [%d, 1] for y in [10, 20]]" % i,                    # listcomp_multi
                "[x for x in [%d, 1, 2, 3, 4] if x %% 2 == 0]" % i,                  # listcomp_if
                "{x: x * x for x in [%d, 1, 2]}" % i]                                # dictcomp
    out += ["'abcdefghij'[::2]", "[0,1,2,3,4,5,6,7][::3]", "'hello world'[::2]", "[1,2,3,4,5][1::2]",
            "'abcdef'[::-1]", "[10,20,30,40,50][::2]", "'abcdefgh'[1::3]", "[1,2,3,4,5,6,7,8][2::2]",
            "'python'[::-2]", "[9,8,7,6,5][::-1]", "'abcdefghij'[1:8:2]"]
    return out


def _misc_sources():
    out = []
    for i in range(11):
        out += ["True + %d" % i, "False + %d" % (i + 1), "True * %d" % i,           # num_bool_as_int
                "(q := %d) + q" % i,                                                 # namedexpr_walrus
                "a, *b = %d, 1, 2, 3\nb" % i,                                        # unpack_starred
                "f'{%d!r}'" % i, "f'{chr(%d)!s}'" % (65 + i),                        # fstring_conversion
                "s = 0\nfor x, y in [(%d, 1), (2, 3)]:\n    s += x * y\ns" % i,       # stmt_for_tuple
                "s = 0\nfor x in range(%d):\n    if x == 2:\n        continue\n    s += x\ns" % (i + 3),
                "s = 0\nfor x in range(%d):\n    if x == 2:\n        break\n    s += x\ns" % (i + 3),
                "x = %d\nif x:\n    pass\nx" % i]
    return out


class TestDictMethodsLang(unittest.TestCase):
    def test_all(self):
        for src in _dict_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestListMethodsLang(unittest.TestCase):
    def test_all(self):
        for src in _list_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestTupleMethodsLang(unittest.TestCase):
    def test_all(self):
        for src in _tuple_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestStringMethodsLang(unittest.TestCase):
    def test_all(self):
        for src in _str_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestOperators(unittest.TestCase):
    def test_all(self):
        for src in _op_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestComparisons(unittest.TestCase):
    def test_all(self):
        for src in _cmp_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestBuiltins(unittest.TestCase):
    def test_all(self):
        for src in _builtin_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestSlicesAndComprehensions(unittest.TestCase):
    def test_all(self):
        for src in _slice_comp_sources():
            with self.subTest(src=src):
                diff_py(self, src)


class TestMiscExpressions(unittest.TestCase):
    def test_all(self):
        for src in _misc_sources():
            with self.subTest(src=src):
                diff_py(self, src)


# ───────────────────────── omit_* (намеренный отказ) ─────────────────────────

OMIT = {
    "class": ["class A:\n    pass", "class B(object):\n    x = 1", "class C:\n    def m(self):\n        pass",
              "x = 1\nclass D:\n    pass", "class E:\n    y = 2\n    z = 3", "class F(A, B):\n    pass",
              "class G:\n    pass\nG()", "class H:\n    a = 1", "class I:\n    pass\n1",
              "class J:\n    k = 5"],
    # ⚠ Простой `def` УБРАН: подпрограммы появились в языке. Осталось то, чего в них нет —
    # вложенные объявления (правило 1), звёздочки и значения по умолчанию в параметрах.
    # Это не сужение проверки: раньше десять образцов сторожили отсутствие конструкции,
    # теперь столько же сторожат её ГРАНИЦЫ.
    "def_ограничения": ["def f():\n    def g():\n        pass\n    pass",
                        "def f():\n    if 1:\n        def g():\n            pass\n    pass",
                        "def s(*args):\n    args", "def s(**kw):\n    kw",
                        "def q(a=1):\n    a", "def q(a, b=2):\n    b",
                        "def f() -> int:\n    1", "def f(a, a):\n    a",
                        "def f(x):\n    def g(y):\n        y\n    x",
                        "def f():\n    pass\ndef g():\n    def h():\n        pass\n    pass"],
    "import": ["import os", "import sys", "import math", "from os import path", "import a, b",
               "import os.path", "x = 1\nimport sys", "from sys import argv", "import json\njson",
               "import re as r"],
    "lambda": ["f = lambda x: x", "(lambda: 1)()", "lambda a, b: a + b", "g = lambda: None",
               "(lambda x: x * 2)(5)", "h = lambda x, y, z: x", "sorted([1], key=lambda x: x)",
               "lambda: True", "k = lambda a: a + 1", "(lambda *a: a)(1, 2)"],
    "try": ["try:\n    x = 1\nexcept:\n    pass", "try:\n    1 / 0\nexcept:\n    pass",
            "try:\n    x = 1\nfinally:\n    pass", "try:\n    pass\nexcept Exception:\n    pass",
            "try:\n    a = 1\nexcept ValueError:\n    pass", "try:\n    1\nexcept:\n    2\nelse:\n    3",
            "try:\n    x = 1\nexcept:\n    pass\nfinally:\n    pass", "try:\n    pass\nexcept:\n    raise",
            "x = 1\ntry:\n    x\nexcept:\n    pass", "try:\n    [][0]\nexcept:\n    pass"],
    "with": ["with a as b:\n    pass", "with open('x') as f:\n    pass", "with ctx:\n    pass",
             "with a as b, c as d:\n    pass", "x = 1\nwith a:\n    x", "with foo() as bar:\n    bar",
             "with lock:\n    pass", "with a as b:\n    b\n1", "with res:\n    res.read()",
             "with x:\n    pass"],
}


class TestOmittedFeaturesRejected(unittest.TestCase):
    """omit_class/import/lambda/try/with и границы def — Typhon отвергает (истина — наш отказ)."""
    def _check(self, key):
        for src in OMIT[key]:
            with self.subTest(src=src):
                rejects(self, src)

    def test_class(self):    self._check("class")
    def test_def_limits(self): self._check("def_ограничения")
    def test_import(self):   self._check("import")
    def test_lambda(self):   self._check("lambda")
    def test_try(self):      self._check("try")
    def test_with(self):     self._check("with")


# ───────────────────────── FIXED builtins (поведение зашито) ─────────────────────────

ID_EXPRS = ["5", "[1, 2]", "'abc'", "(1, 2)", "{'a': 1}", "True", "None", "3.14", "[1, 2, 3]", "''"]
EVAL_CASES = [("eval('2 + 3')", 5), ("eval('len([1,2,3])')", 3), ("eval('10 * 4')", 40),
              ("eval('[1,2,3][1]')", 2), ("eval('max([5,1,9])')", 9), ("eval('abs(-7)')", 7),
              ("eval('3 ** 2')", 9), ("eval('sorted([3,1,2])')", [1, 2, 3]), ("eval('100 // 7')", 14),
              ("eval('\\'x\\' * 3')", "xxx")]
EXEC_STMTS = ["exec('y = 2')", "exec('z = 1 + 1')", "exec('a = [1, 2, 3]')", "exec('pass')",
              "exec('for i in range(3):\\n    i')", "exec('b = {1: 2}')", "exec('c = 5 * 5')",
              "exec('if True:\\n    x = 1')", "exec('d = len([1,2])')", "exec('e = \\'hi\\'')"]
EXIT_VALUES = [0, 1, 7, 42, 100, -1, 255, 13, 99, 2]


class TestFixedBuiltins(unittest.TestCase):
    def test_id_returns_int(self):
        for e in ID_EXPRS:
            with self.subTest(expr=e):
                self.assertIs(run_ty("isinstance(id(%s), int)" % e), True)

    def test_eval_values(self):
        for src, expected in EVAL_CASES:
            with self.subTest(src=src):
                self.assertEqual(run_ty(src), expected)

    def test_exec_returns_none(self):
        for src in EXEC_STMTS:
            with self.subTest(src=src):
                self.assertIsNone(run_ty(src))

    def test_exit_returns_value(self):
        for v in EXIT_VALUES:
            with self.subTest(v=v):
                self.assertEqual(run_ty("exit(%d)" % v), v)


if __name__ == "__main__":
    unittest.main()
