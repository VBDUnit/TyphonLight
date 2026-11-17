# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Письмо модулей «трасса warbler» от 12.11 — то же, что у TyphonHeavy 0.11.1.

- генераторные выражения вычисляются сразу как список; без своих скобок генератор — единственный
  аргумент вызова, иначе «Generator expression must be parenthesized»;
- кортеж в скобках как цель цикла во включениях и генераторах;
- %-форматирование строк — значения и тексты ошибок сверяются с настоящим Python
  (кроме ключа словаря: у нас общий текст `key not found`);
- рецепт «глубокая рекурсия — циклом со стеком» в тексте языка."""

import unittest
from decimal import Decimal

from typhon_light.errors import ErrorKind
from typhon_light.evaluator import __run_internal as run_proc
from typhon_light.language_prompt import get_language_prompt

_ТЕКСТ = get_language_prompt()

ЗАПАС = 10_000_000


def _ty(исходник, запас=ЗАПАС):
    return run_proc(исходник, запас)


def _без_строки(сообщение):
    return сообщение.split(": ", 1)[1] if сообщение.startswith("line ") else сообщение


class Генераторы(unittest.TestCase):

    СЛУЧАИ = [
        "sum(i * i for i in range(4))",
        "list(x * 2 for x in [1, 2, 3] if x != 2)",
        "max(len(w) for w in ['a', 'abc', 'ab'])",
        "min(n for n in [3, 1, 2])",
        "sorted(x for x in [3, 1, 2])",
        "any(x > 2 for x in [1, 2, 3])",
        "all(x > 0 for x in [])",
        "tuple((x, y) for x in range(2) for y in range(2))",
        "set((r, c) for (r, c) in [(1, 2), (3, 4), (1, 2)])",
        "dict((k, v) for k, v in [('a', 1), ('b', 2)])",
        "', '.join(str(x) for x in range(3))",
        "list((x for x in range(3)))",
        "sum((x for x in range(5)), 10)",
        "[(a, b) for (a, b) in [(1, 2), (3, 4)]]",
        "{a: b for (a, (b, c)) in [(1, (2, 3))]}",
        "[x for ((x, y)) in [(1, 2)]]",
    ]

    def test_values_as_in_python(self):
        for код in self.СЛУЧАИ:
            with self.subTest(код=код):
                r = _ty(код)
                self.assertTrue(r.ok, r.error.message if not r.ok else "")
                ожидание = eval(код)
                if isinstance(ожидание, (map, filter)) or type(ожидание).__name__ == "generator":
                    ожидание = list(ожидание)
                значение = r.value
                if isinstance(ожидание, tuple):
                    значение = tuple(значение)
                self.assertEqual(значение, ожидание)

    def test_bare_generator_is_a_list(self):
        r = _ty("(x for x in range(3))")
        self.assertTrue(r.ok)
        self.assertEqual(list(r.value), [0, 1, 2])

    def test_must_be_parenthesized(self):
        for код in ("sum(x for x in [1], 2)", "f(1, x for x in [1])",
                    "f(x for x in [1], k=1)", "f(k=1, x for x in [1])"):
            with self.subTest(код=код):
                with self.assertRaises(SyntaxError):
                    compile(код, "<t>", "eval")
                r = _ty(код)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.SYNTAX)

    def test_parenthesized_text(self):
        r = _ty("sum(x for x in [1], 2)")
        self.assertIn("Generator expression must be parenthesized", r.error.message)

    def test_generator_costs_like_a_comprehension(self):
        # Генератор платит как списочное включение: на малом запасе выгорает так же.
        большой = "sum(x for x in range(10 ** 7))"
        r = _ty(большой, 200_000)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


ПРОЦЕНТ = [("'%s'", "'x'"),("'%5s|%-5s|'","('x','y')"),("'%05s'","'ab'"),("'%d'","3.7"),("'%d'","'x'"),("'%x'","-255"),("'%#x'","255"),("'%#X'","255"),("'%#o'","8"),("'%c'","65"),("'%c'","'ab'"),("'%c'","0x110000"),("'%.2f'","1"),("'%f'","Decimal('1.1')"),("'%(a)s %(b)d'","{'a':1,'b':2}"),("'%s'","{'a':1}"),("''","{}"),("''","5"),("'%s %s'","(1,)"),("'%s'","(1,2)"),("'%z'","1"),("'%'","1"),("'%*d'","(5,3)"),("'%-*d'","(5,3)"),("'%.*f'","(2,3.14159)"),("'%*d'","(-5,3)"),("'%(a)s'","(1,)"),("'%i %u'","(1,2)"),("'%e'","12345.678"),("'%10.3e|%-10g|'","(1.5,2.5)"),("'%+d % d'","(5,5)"),("'%r'","('a',)"),("'%a'","('é',)"),("'%s'","(None,)"),("'%5.1s'","'abc'"),("'%ld'","5"),("'%#g'","1.0"),("'%d'","True"),("'%x'","3.0"),("'%o'","-8"),("'%%%d'","5"),("'%s%%'","'a'"),("'%(a)s %s'","{'a':1}"),("'%.3d'","5"),("'%5.3d|'","-5"),("'%-8.3x|'","255"),("'%#.3x'","5"),("'%+.2e'","-1234.5"),("'%010.3f'","-3.14159"),("'%-10s|'","[1,2]"),("'%s and %r'","('a','b')"),("'%.0f'","2.5"),("'%G'","1e-10"),("'%5%|'","()"),("'%s'","()"),("'%d items'","3"),("'%(x)05.1f'","{'x':2.25}"),("'%c%c'","(104,'i')"),("'%s'","[(1,2)]"),("'%x'","Decimal('3')"),("'%d'","Decimal('-3.9')"),("'%d'","float('nan')"),("'% 5d|'","42"),("'%#5o|'","8")]

ПРОЦЕНТ_ЕЩЁ = [("'%s %(a)s'","{'a':1}"),("'%5%'","(1,)"),("'%5%'","1"),("'%-5%|'","(1,)"),("'%(a)%'","{'a':1}"),("'%.1%'","()"),("'%d'","float('inf')"),("'%f'","'x'"),("'%s'","Decimal('1.50')"),("'%r'","Decimal('1.5')"),("'%.2f%%'","12.345"),("'%(a)d'","{}"),("'%(a)s'","{(1,2):1}"),("'%('","{}")]

# Отсутствующий ключ даёт наш общий текст `key not found`, а не питоновский KeyError('a').
КЛЮЧИ = {("'%(a)d'", "{}"), ("'%(a)s'", "{(1,2):1}")}


class ПроцентФорматирование(unittest.TestCase):

    def test_as_in_python(self):
        for шаблон, аргумент in ПРОЦЕНТ + ПРОЦЕНТ_ЕЩЁ:
            код = шаблон + " % " + аргумент
            with self.subTest(код=код):
                try:
                    py = ("ok", eval(код))
                except Exception as e:
                    py = ("err", str(e))
                r = _ty(код)
                if (шаблон, аргумент) in КЛЮЧИ:
                    self.assertFalse(r.ok)
                    self.assertEqual(r.error.kind, ErrorKind.KEY)
                    continue
                if py[0] == "ok":
                    self.assertTrue(r.ok, r.error.message if not r.ok else "")
                    self.assertEqual(r.value, py[1])
                else:
                    self.assertFalse(r.ok, "Python отказал (%s), а у нас %r" % (py[1], r.value if r.ok else None))
                    self.assertEqual(_без_строки(r.error.message), py[1])

    def test_minimum_from_letter(self):
        код = "'%s|%d|%i|%f|%.2f|%x|%r|%%|%5s|%-5s|' % ('a', 1, 2, 1.5, 2.345, 255, 'q', 'r', 'l')"
        r = _ty(код)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, eval(код))

    def test_single_value_on_the_right(self):
        self.assertEqual(_ty("'%d items' % 3").value, "3 items")

    def test_bytes_still_refused(self):
        r = _ty("b'%d' % 5")
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
        self.assertIn("bytes", r.error.message)

    def test_number_modulo_untouched(self):
        self.assertEqual(_ty("-7 % 3").value, -7 % 3)

    def test_long_output_burns(self):
        r = _ty("'%s' % ('x' * 10 ** 6)", 50_000)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class РецептРекурсии(unittest.TestCase):

    def test_recipe_near_def(self):
        self.assertIn("Recursion is shallow here", _ТЕКСТ)
        self.assertIn("stack.pop()", _ТЕКСТ)

    def test_recipe_runs(self):
        код = ("root = {'v': 1, 'children': [{'v': 2, 'children': []}, {'v': 3, 'children': []}]}\n"
               "total = 0\nstack = [root]\nwhile stack:\n    node = stack.pop()\n"
               "    total += node['v']\n    stack.extend(node['children'])\ntotal")
        r = _ty(код)
        self.assertTrue(r.ok, r.error.message if not r.ok else "")
        self.assertEqual(r.value, 6)


if __name__ == "__main__":
    unittest.main()
