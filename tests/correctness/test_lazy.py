# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Слой 6 — ленивые последовательности range/enumerate/zip/reversed.

Сверка с настоящим Python (значение И тип), как в 5.8/builtins. Плюс проверки самой ленивости
(создание дёшево, обход дренит серотонин по шагам), рефлексии (type/str/len/истинность), ошибок и
повторного обхода (наши ленивые re-iterable — намеренное расхождение с одноразовыми zip/enumerate
Python; для range это совпадает с Python).
"""

import ast as _ast
import unittest

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind
from tests.correctness._dicthelp import dnat_deep

B = 10 ** 7


def py_ref(src):
    tree = _ast.parse(src)
    ns = {}
    if tree.body and isinstance(tree.body[-1], _ast.Expr):
        last = tree.body.pop()
        if tree.body:
            exec(compile(tree, "<ref>", "exec"), ns)
        return eval(compile(_ast.Expression(last.value), "<ref>", "eval"), ns)
    exec(compile(tree, "<ref>", "exec"), ns)
    return None


RANGE = [
    "list(range(5))", "list(range(2,8))", "list(range(0,10,2))", "list(range(10,0,-1))",
    "list(range(0,-5,-1))", "list(range(5,5))", "list(range(-3,3))", "list(range(1,10,3))",
    "list(range(0))", "[x*x for x in range(5)]", "sum(range(101))", "sum(range(1,11))",
    "[i for i in range(10) if i%2==0]", "max(range(1,7))", "min(range(3,9))",
]
ENUM = [
    "list(enumerate(['a','b','c']))", "list(enumerate('xy'))", "list(enumerate([10,20],1))",
    "list(enumerate([]))", "[i+v for i,v in enumerate([5,5,5])]",
    "list(enumerate(range(4)))", "list(enumerate('abc',10))",
]
ZIP = [
    "list(zip([1,2,3],[4,5,6]))", "list(zip('ab','cd'))", "list(zip([1,2,3],[4,5]))",
    "list(zip([1,2],[3,4],[5,6]))", "[a+b for a,b in zip([1,2],[10,20])]",
    "list(zip(range(3),'abc'))", "list(zip([],[1,2]))", "list(zip())",
]
REV = [
    "list(reversed([1,2,3]))", "list(reversed('abc'))", "list(reversed(range(5)))",
    "list(reversed([]))", "[x for x in reversed(range(4))]", "list(reversed((1,2,3)))",
]
MISC = [
    "len(range(10))", "len(range(2,20,3))", "len(range(0))", "5 in range(10)", "100 in range(10)",
    "list(range(3)) == list(range(3))", "list(zip(range(2),range(5),range(3)))",
]


class TestLazyReconciliation(unittest.TestCase):
    """Каждая программа с range/enumerate/zip/reversed даёт тот же результат, что Python."""

    def _check_all(self, programs):
        for src in programs:
            with self.subTest(src=src):
                ref = py_ref(src)
                r = run(src, B)
                self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
                got = dnat_deep(r.value)
                self.assertEqual(got, ref, "значение")
                self.assertEqual(type(got), type(ref),
                                 "тип: %s vs %s" % (type(got).__name__, type(ref).__name__))

    def test_range(self):       self._check_all(RANGE)
    def test_enumerate(self):   self._check_all(ENUM)
    def test_zip(self):         self._check_all(ZIP)
    def test_reversed(self):    self._check_all(REV)
    def test_misc(self):        self._check_all(MISC)


class TestLaziness(unittest.TestCase):
    """Создание ленивого — дёшево (рецепт, не данные); обход дренит серотонин по шагам."""

    def test_huge_creation_is_cheap(self):
        # создание ленивого — дёшево (рецепт, не данные): создаём огромный ленивый и возвращаем
        # маленькое значение. Крошечный серотонин проходит, ведь материализации нет. (Сам ленивый КАК
        # РЕЗУЛЬТАТ материализовался бы на выдаче — см. test_huge_lazy_output_dies.)
        for expr in ("range(10**9)", "range(0,10**12,7)", "enumerate(range(10**9))",
                     "zip(range(10**9),range(10**9))"):
            with self.subTest(expr=expr):
                r = run("x = %s\n42" % expr, 10 ** 4)
                self.assertTrue(r.ok, "создание ленивого не должно материализовать")
                self.assertEqual(r.value, 42)

    def test_small_lazy_output_materializes(self):
        # ленивое КАК РЕЗУЛЬТАТ материализуется в нативный список на выдаче (from_typhon)
        self.assertEqual(run("range(5)", B).value, [0, 1, 2, 3, 4])
        self.assertEqual(run("enumerate('ab')", B).value, [(0, "a"), (1, "b")])
        self.assertEqual(run("zip([1,2],[3,4])", B).value, [(1, 3), (2, 4)])

    def test_huge_lazy_output_dies(self):
        # огромный ленивый КАК РЕЗУЛЬТАТ честно умирает на материализации (миллиард даром не выдашь)
        r = run("range(10**9)", 10 ** 6)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_iteration_drains_serotonin(self):
        # огромный диапазон в for умирает ПО ХОДУ обхода (а не на снимке)
        r = run("s=0\nfor i in range(10**9):\n    s=s+i\ns", 10 ** 6)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_small_loop_completes(self):
        r = run("s=0\nfor i in range(20):\n    s=s+i\ns", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 190)

    def test_zip_stops_at_shortest(self):
        r = run("c=0\nfor a,b in zip(range(10**9),[1,2,3]):\n    c=c+1\nc", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 3)                   # короткий источник обрывает, длинный не материализуется


class TestLazyReflection(unittest.TestCase):
    """type/str/len/истинность ленивых — наши детерминированные правила."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_refusal_names_the_function_and_the_argument(self):
        """Отказ на неперечисляемое называет, КТО отказал и в каком аргументе.

        Голое «значение типа целое не перечисляемое» бесполезно на `enumerate(zip(a, b))`:
        непонятно, какая из двух функций отказала. А у `zip` источников сколько угодно, и
        без номера автору пришлось бы проверять все по очереди — каждая проверка стоит
        прогона.

        Формулировки ОБЩИЕ с TyphonHeavy и расходиться не должны: хост работает с обоими
        деревьями, и разные объяснения одного и того же ему мешают. Сверка дословная."""
        from typhon_light import run
        for исходник, ожидание in (
                # ⚠ Формулировки сводятся с TyphonHeavy ЗАНОВО: оба дерева перевели их на
                # английский, и прежняя дословная сверка устарела. До сверки — наша редакция.
                ("enumerate(5)", "enumerate: 'int' object is not iterable"),
                ("reversed(5)", "reversed: 'int' object is not iterable"),
                ("zip([1], 5)", "zip argument #2: 'int' object is not iterable"),
                ("zip(5, [1])", "zip argument #1: 'int' object is not iterable"),
                ("zip([1], [2], 5)", "zip argument #3: 'int' object is not iterable")):
            r = run("list(%s)" % исходник, 3_000_000, DANGER_run_in_current_process=True)
            self.assertFalse(r.ok, "%s не отвергнуто" % исходник)
            # строку ставит инструкция: ошибка поднята во время исполнения
            self.assertEqual(r.error.message, "line 1: " + ожидание, исходник)

    def test_enumerability_is_checked_by_type_not_by_walking(self):
        """Цена проверки не зависит от длины источника.

        Если бы перечисляемость проверялась обходом, `enumerate` дорожал бы вместе с
        источником — и на длинном списке проверка стоила бы больше самой работы."""
        from typhon_light import run
        З = 10_000_000

        def цена(исходник):
            r = run(исходник, З, DANGER_run_in_current_process=True)
            self.assertTrue(r.ok)
            return З - r.serotonin_remaining

        цены = []
        for n in (100, 10000):
            создание = цена("x = list(range(%d))\n1" % n)
            с_ленивым = цена("x = list(range(%d))\ny = enumerate(x)\n1" % n)
            цены.append(с_ленивым - создание)
        self.assertEqual(цены[0], цены[1],
                         "цена enumerate выросла со 100 до 10000 элементов (%d → %d) — "
                         "значит проверка стала обходом" % (цены[0], цены[1]))

    def test_type_names(self):
        """Типы ленивых последовательностей — такие же значения, как `int` и `list`.

        ⚠ Переписано: `type()` возвращает ТИП. Проверяем сравнение внутри языка, а не
        строку — и заодно, что типы РАЗНЫХ ленивых не совпадают между собой."""
        self.assertIs(self._val("type(range(5)) == range"), True)
        self.assertIs(self._val("type(enumerate([])) == enumerate"), True)
        self.assertIs(self._val("type(zip()) == zip"), True)
        self.assertIs(self._val("type(reversed([1])) == reversed"), True)
        self.assertIs(self._val("type(range(5)) == zip"), False)
        self.assertIs(self._val("isinstance(range(5), range)"), True)

    def test_repr(self):
        self.assertEqual(self._val("str(range(0,5))"), "range(0, 5)")
        self.assertEqual(self._val("str(range(0,10,2))"), "range(0, 10, 2)")
        self.assertEqual(self._val("repr(range(3))"), "range(0, 3)")

    def test_truthiness(self):
        self.assertIs(self._val("bool(range(0))"), False)
        self.assertIs(self._val("bool(range(5))"), True)
        self.assertIs(self._val("bool(zip())"), True)     # объекты-итераторы всегда истинны

    def test_len_range(self):
        self.assertEqual(self._val("len(range(10))"), 10)
        self.assertEqual(self._val("len(range(2,20,3))"), 6)
        self.assertEqual(self._val("len(range(0))"), 0)


class TestLazyErrors(unittest.TestCase):
    """Ошибки совпадают с Python (или наши осмысленные расхождения)."""

    def _kind(self, src, kind):
        r = run(src, B)
        self.assertFalse(r.ok, "ожидалась ошибка на %r" % src)
        self.assertEqual(r.error.kind, kind, "род ошибки на %r" % src)

    def test_no_len_for_non_range(self):
        for src in ("len(enumerate([1]))", "len(zip([1]))", "len(reversed([1]))"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_range_step_zero(self):
        self._kind("range(1,2,0)", ErrorKind.VALUE)

    def test_range_non_int(self):
        for src in ("range(1.5)", "range(0,'x')", "range(1,2,1.0)"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_not_subscriptable(self):
        # индексацию/срез ленивых не поддерживаем (расхождение с Python: list(range(..))[i])
        for src in ("range(5)[2]", "enumerate([1])[0]"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_not_orderable(self):
        self._kind("range(5)<range(6)", ErrorKind.TYPE)

    def test_arity(self):
        for src in ("range()", "range(1,2,3,4)", "reversed()", "reversed(1,2)", "enumerate()"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_non_iterable_source_on_iteration(self):
        # enumerate(5) создаётся, но обход падает (как Python: enumerate создан, list() кидает)
        r = run("list(enumerate(5))", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TYPE)


class TestReiterable(unittest.TestCase):
    """Наши ленивые re-iterable: повторный обход даёт то же. Для range — как Python; для
    zip/enumerate — расхождение с одноразовыми итераторами Python (у нас нет скрытого состояния)."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_range_reiterable_matches_python(self):
        # range и в Python re-iterable
        self.assertEqual(self._val("r=range(3)\nlist(r)+list(r)"), [0, 1, 2, 0, 1, 2])

    def test_zip_reiterable_our_behavior(self):
        # Python вернул бы пустой список вторым проходом; у нас — снова те же пары
        self.assertEqual(self._val("z=zip([1,2],[3,4])\nlist(z)+list(z)"),
                         [(1, 3), (2, 4), (1, 3), (2, 4)])

    def test_enumerate_reiterable_our_behavior(self):
        self.assertEqual(self._val("e=enumerate('ab')\nlist(e)+list(e)"),
                         [(0, "a"), (1, "b"), (0, "a"), (1, "b")])


if __name__ == "__main__":
    unittest.main()
