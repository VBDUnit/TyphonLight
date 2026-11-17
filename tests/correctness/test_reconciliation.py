# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""5.8 — сквозная сверка слоя 5 (приёмка интерпретатора как целого).

Широкая батарея ЧЕСТНЫХ программ прогоняется через Typhon и через НАСТОЯЩИЙ Python, результат
сверяется один-в-один. Эталон Python воспроизводит правило результата программы (результат =
последняя инструкция верхнего уровня, если она выражение; иначе «ничего»). Числа Typhon — нативные Python int/float,
строки/списки/кортежи/логические — нативные, поэтому сравниваются напрямую; словарь (TyphonDict)
сводится к нативному dict рекурсивно (dnat_deep). Программы не используют встроенные функции
(их не было до слоя 6): перебираем литералы, зовём только методы слоя 2.
"""

import ast as _ast
import unittest

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind
from tests.correctness._dicthelp import dnat_deep

B = 10 ** 7


def py_ref(src):
    """Прогнать исходник в настоящем Python: результат — последнее выражение верхнего уровня."""
    tree = _ast.parse(src)
    ns = {}
    if tree.body and isinstance(tree.body[-1], _ast.Expr):
        last = tree.body.pop()
        if tree.body:
            exec(compile(tree, "<ref>", "exec"), ns)
        return eval(compile(_ast.Expression(last.value), "<ref>", "eval"), ns)
    exec(compile(tree, "<ref>", "exec"), ns)
    return None


INTEGER = [
    "2+3*4", "(2+3)*4", "17//5", "17%5", "2**10", "-7//2", "-7%2", "10-3-2", "2**3**2",
]
FLOAT = [
    "1.5+2.25", "10/4", "1/3", "2.0**0.5", "7.5//2", "7.5%2", "3*0.1",
]
COMPARE = [
    "5>3", "3<=3", "2==2", "2!=3", "1<2<3", "3<2<5", "1==1.0", "2<3==True",
]
BOOLEAN = [
    "0 or 5", "3 and 0", "'' or 'x'", "not 0", "not [1]", "1 and 2 and 3", "0 or '' or 7",
]
STRINGS = [
    "'ab'+'cd'", "'ab'*3", "'hello'[1]", "'hello'[-1]", "'hello'[1:4]", "'hello'[::-1]",
    "'hello'[::2]", "'abcdef'[1:5:2]", "'Hello'.upper()", "'Hello'.lower()", "'  hi  '.strip()",
    "'a,b,c'.split(',')", "'-'.join(['a','b','c'])", "'abcabc'.replace('a','X')",
    "'abc'.startswith('ab')", "'abcabc'.find('c')", "'abcabc'.count('a')", "'abc'.endswith('c')",
    "'123'.isdigit()",
]
LISTS = [
    "[1,2,3]+[4,5]", "[0]*4", "[1,2,3][1]", "[1,2,3][-1]", "[1,2,3,4][1:3]", "[1,2,3][::-1]",
    "[1,2,3,4,5][::2]", "[10,20,30][-2:]",
]
TUPLES = [
    "(1,2,3)[1]", "a,b=1,2\na+b", "a,b,c=[1,2,3]\nc", "a,*b=[1,2,3,4]\nb", "(x,(y,z))=(1,(2,3))\ny+z",
]
DICTS = [
    "{'a':1,'b':2}['a']", "{'a':1}.get('z',9)", "'a' in {'a':1}", "'z' not in {'a':1}",
]
ASSIGN = [
    "x=5\nx+=3\nx", "x=2\nx*=4\nx", "x=10\nx//=3\nx", "s='a'\ns+='bc'\ns", "L=[1]\nL+=[2,3]\nL",
]
CONTROL = [
    "x=5\nif x>3:\n    r=1\nelif x>1:\n    r=2\nelse:\n    r=3\nr",
    "x=0\nif x:\n    r='t'\nelse:\n    r='f'\nr",
    "i=0\ns=0\nwhile i<5:\n    s+=i\n    i+=1\ns",
    "i=0\nwhile True:\n    i+=1\n    if i>=3:\n        break\ni",
    "s=0\nfor x in [1,2,3,4]:\n    s+=x\ns",
    "s=0\nfor x in [1,2,3,4,5]:\n    if x==3:\n        continue\n    s+=x\ns",
    "s=0\nfor c in 'abc':\n    s+=1\ns",
    "r=[]\nfor k in {'a':1,'b':2}:\n    r.append(k)\nr",
]
COMPREH = [
    "[x*x for x in [1,2,3,4]]", "[x for x in [1,2,3,4,5] if x%2==0]",
    "[(i,j) for i in [1,2] for j in [3,4]]", "[x+y for x,y in [(1,2),(3,4)]]",
]
TERNARY = [
    "5 if 2>1 else 9", "'yes' if 0 else 'no'",
]
FSTRINGS = [
    "x=42\nf'val={x}'", "x=3.14159\nf'{x:.2f}'", "n=7\nf'{n:>5}'", "n=7\nf'{n:<5}|'",
    "s='hi'\nf'{s!r}'", "w=6\nv=3\nf'{v:>{w}}'", "x=255\nf'{x:x}'", "x=10\nf'{x=}'",
]
MEMBERSHIP = [
    "3 in [1,2,3]", "5 not in [1,2,3]", "'b' in 'abc'", "2 in (1,2,3)",
]
NESTED = [
    "L=[1,2]\nM=L\nL.append(3)\nM",
    "d={'x':[1,2],'y':[3,4]}\nd['x'][1]+d['y'][0]",
    "m=[[1,2],[3,4]]\nm[1][0]",
]


class TestReconciliation(unittest.TestCase):
    """Каждая честная программа даёт в Typhon ровно тот же результат (значение И тип), что в Python."""

    def _check_all(self, programs):
        for src in programs:
            with self.subTest(src=src):
                ref = py_ref(src)
                r = run(src, B)
                self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
                got = dnat_deep(r.value)
                self.assertEqual(got, ref, "значение")
                self.assertEqual(type(got), type(ref), "тип: %s vs %s"
                                 % (type(got).__name__, type(ref).__name__))

    def test_integer_arithmetic(self):   self._check_all(INTEGER)
    def test_float_arithmetic(self):     self._check_all(FLOAT)
    def test_comparisons(self):          self._check_all(COMPARE)
    def test_boolean_ops(self):          self._check_all(BOOLEAN)
    def test_strings_and_methods(self):  self._check_all(STRINGS)
    def test_lists_and_slicing(self):    self._check_all(LISTS)
    def test_tuples_and_unpacking(self): self._check_all(TUPLES)
    def test_dicts(self):                self._check_all(DICTS)
    def test_assignment_augmented(self): self._check_all(ASSIGN)
    def test_control_flow(self):         self._check_all(CONTROL)
    def test_comprehensions(self):       self._check_all(COMPREH)
    def test_ternary(self):              self._check_all(TERNARY)
    def test_fstrings(self):             self._check_all(FSTRINGS)
    def test_membership(self):           self._check_all(MEMBERSHIP)
    def test_nested_and_aliasing(self):  self._check_all(NESTED)


class TestErrorParity(unittest.TestCase):
    """Нечестные программы падают в Typhon тем же РОДОМ ошибки, что у Python (структурно, без утечки)."""

    def _check_kind(self, src, kind):
        r = run(src, B)
        self.assertFalse(r.ok, "ожидалась ошибка на %r" % src)
        self.assertEqual(r.error.kind, kind, "род ошибки на %r" % src)

    def test_zero_division(self):
        for src in ("1/0", "1//0", "5%0"):
            self._check_kind(src, ErrorKind.ZERO_DIVISION)

    def test_index_out_of_range(self):
        for src in ("[1,2,3][9]", "'ab'[5]", "(1,2)[5]"):
            self._check_kind(src, ErrorKind.INDEX)

    def test_missing_key(self):
        self._check_kind("{'a':1}['z']", ErrorKind.KEY)

    def test_undefined_name(self):
        for src in ("nope", "x.attr"):
            self._check_kind(src, ErrorKind.NAME)

    def test_type_mismatch(self):
        for src in ("1+'a'", "[1,2]+5", "'a'*'b'"):
            self._check_kind(src, ErrorKind.TYPE)


if __name__ == "__main__":
    unittest.main()
