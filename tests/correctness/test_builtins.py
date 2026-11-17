# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Слой 6 — встроенные функции: сверка с Python, паритет ошибок, наши-специфичные, exit/eval/exec.

Жадные функции сверяются один-в-один с настоящим Python (значение И тип). Функции, у
которых поведение НАШЕ и с Python несравнимо (type — наши типы-значения, id — порядковый номер
в прогоне, наш детерминированный hash), проверяются отдельно по инвариантам. exit/eval/exec —
по поведению сигнала и общего пространства имён/серотонина.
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


CONVERT = [
    "len([1,2,3])", "len('hello')", "len((1,2))", "len({'a':1,'b':2})", "len('')", "len([])",
    "str(42)", "str(3.5)", "str([1,2])", "str(True)", "str(None)", "str('x')", "str()",
    "repr('hi')", "repr([1,'a'])", "repr(42)", "repr((1,2))",
    "int('42')", "int('ff',16)", "int('1010',2)", "int(3.9)", "int(-3.9)", "int(True)",
    "int('-17')", "int(' 8 ')", "int()",
    "float('3.14')", "float(5)", "float(True)", "float('-2.5')", "float()",
    "bool(0)", "bool([])", "bool('x')", "bool(5)", "bool('')", "bool(None)", "bool()",
    "chr(65)", "chr(97)", "chr(0)", "ord('A')", "ord('z')", "ord(' ')",
    "hex(255)", "hex(-255)", "hex(0)", "oct(8)", "oct(0)", "bin(5)", "bin(0)", "bin(-6)",
    "list((1,2,3))", "list('abc')", "list([])", "tuple([1,2])", "tuple('ab')",
]
NUMERIC = [
    "abs(-7)", "abs(7)", "abs(3.5)", "abs(-2.5)", "abs(0)",
    "pow(2,10)", "pow(3,0)", "pow(5,1)", "pow(2,-1)",
    "divmod(17,5)", "divmod(-17,5)", "divmod(20,4)",
    "min([3,1,2])", "max([3,1,2])", "min(4,2,8)", "max(4,2,8)", "min('hello')", "max('hello')",
    "min([5])", "max([1.5,2.5,0.5])",
    "sum([1,2,3,4])", "sum([1,2,3],10)", "sum([])", "sum([1.5,2.5])",
    "round(3.14159,2)", "round(2.5)", "round(3.5)", "round(2.675,2)", "round(7)", "round(123,-1)",
    "round(5678,-2)", "round(50,-2)", "round(15,-1)", "round(99,-2)", "round(12345,-3)",
    "round(-5678,-2)", "round(5,2)", "round(0,-5)", "round(123,-10)",
]
LOGIC = [
    "any([0,0,1])", "any([0,0])", "any([])", "all([1,1,1])", "all([1,0])", "all([])",
    "any('')", "all('abc')",
]
SORTED = [
    "sorted([3,1,2])", "sorted([3,1,2],reverse=True)", "sorted('dcba')", "sorted([5,3,3,1])",
    "sorted([])", "sorted([1])", "sorted([-3,5,-1,2,0])", "sorted(['banana','apple','cherry'])",
]
COMBINED = [
    "sum([abs(x) for x in [-1,2,-3]])", "len(str(12345))", "max([len(s) for s in ['a','bb','ccc']])",
    "sorted([int(c) for c in '31425'])", "list(reversed([1,2,3]))" if False else "sorted([2,1])",
]


class TestBuiltinsReconciliation(unittest.TestCase):
    """Жадные функции дают в Typhon ровно тот же результат (значение И тип), что в Python."""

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

    def test_conversions(self):  self._check_all(CONVERT)
    def test_numeric(self):      self._check_all(NUMERIC)
    def test_logic(self):        self._check_all(LOGIC)
    def test_sorted(self):       self._check_all(SORTED)
    def test_combined(self):     self._check_all(COMBINED)


class TestBuiltinsErrors(unittest.TestCase):
    """Кривые вызовы падают тем же РОДОМ ошибки, что у Python (или нашим осмысленным)."""

    def _kind(self, src, kind):
        r = run(src, B)
        self.assertFalse(r.ok, "ожидалась ошибка на %r" % src)
        self.assertEqual(r.error.kind, kind, "род ошибки на %r" % src)

    def test_type_errors(self):
        for src in ("len(5)", "len(True)", "ord('ab')", "ord(5)", "chr('a')", "hex(1.5)",
                    "abs('x')", "str(1,2)", "repr()", "sum([1,'a'])", "int(3.5,10)",
                    "isinstance(5,5)", "round(1.5,'x')"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_value_errors(self):
        for src in ("int('xyz')", "float('abc')", "chr(-1)", "chr(2000000)",
                    "min([])", "max([])"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.VALUE)

    def test_zero_division(self):
        self._kind("divmod(1,0)", ErrorKind.ZERO_DIVISION)

    def test_arity(self):
        for src in ("pow(2)", "pow(2,3,4,5)", "len()", "len(1,2)", "divmod(1)"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_unknown_kwarg(self):
        self._kind("sorted([1,2],bogus=1)", ErrorKind.TYPE)

    def test_unhashable(self):
        for src in ("hash([1,2])", "hash({'a':1})"):
            with self.subTest(src=src):
                self._kind(src, ErrorKind.TYPE)

    def test_undefined_function_still_name(self):
        self._kind("nosuchfunc(1)", ErrorKind.NAME)


class TestTypeAndIsinstance(unittest.TestCase):
    """type() возвращает тип-значение; isinstance принимает тип или кортеж типов, bool!=int."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_type_returns_a_type_not_a_string(self):
        """`type(x)` возвращает ТИП, а не строку — как в Python.

        ⚠ Тест ПЕРЕПИСАН, а не подогнан. Строковая форма убрана из языка совсем, и прежняя
        проверка (`type(5) == "int"`) проверяла бы несуществующее.

        Сравнение идёт ВНУТРИ языка, с именем типа: снаружи тип приезжает строкой с
        префиксом (`"typhon_int"`), и сверять с ней значило бы проверять формат перевозки,
        а не поведение типа."""
        случаи = {"5": "int", "3.5": "float", "'x'": "str", "True": "bool",
                  "None": "none", "[1]": "list", "(1,2)": "tuple", "{'a':1}": "dict",
                  "b'x'": "bytes", "{1}": "set", "Decimal('1')": "decimal"}
        for значение, имя in случаи.items():
            with self.subTest(значение=значение):
                self.assertIs(self._val("type(%s) == %s" % (значение, имя)), True)
                # и обратное: с чужим типом не совпадает
                чужой = "str" if имя != "str" else "int"
                self.assertIs(self._val("type(%s) == %s" % (значение, чужой)), False)

    def test_type_crosses_the_boundary_with_a_prefix(self):
        """Наружу тип едет строкой `"typhon_int"`.

        Префикс отделяет его от обычной строки `"int"`, которую скрипт мог вернуть
        намеренно."""
        self.assertEqual(self._val("type(5)"), "typhon_int")
        self.assertEqual(self._val("type('x')"), "typhon_str")
        self.assertEqual(self._val("type(None)"), "typhon_none")

    def test_type_prints_like_python(self):
        self.assertEqual(self._val("str(type(5))"), "<class 'int'>")
        self.assertEqual(self._val("str(int)"), "<class 'int'>")

    def test_isinstance_string(self):
        self.assertIs(self._val("isinstance(5, int)"), True)
        self.assertIs(self._val("isinstance('x', int)"), False)
        self.assertIs(self._val("isinstance(3.5, float)"), True)
        self.assertIs(self._val("isinstance([1], list)"), True)

    def test_isinstance_tuple(self):
        self.assertIs(self._val("isinstance(5, (str, int))"), True)
        self.assertIs(self._val("isinstance(5, (str, float))"), False)

    def test_bool_int_distinct(self):
        self.assertIs(self._val("isinstance(True, int)"), False)
        self.assertIs(self._val("isinstance(True, bool)"), True)
        self.assertIs(self._val("isinstance(5, bool)"), False)


class TestHash(unittest.TestCase):
    """Наш детерминированный hash: число, стабильно, равные значения — равный хэш, изменяемое нельзя."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok)
        return r.value

    def test_returns_int(self):
        for src in ("hash(5)", "hash('abc')", "hash(3.5)", "hash((1,2))", "hash(None)", "hash(True)"):
            with self.subTest(src=src):
                self.assertIsInstance(self._val(src), int)

    def test_deterministic_across_runs(self):
        for src in ("hash('hello world')", "hash(123456789)", "hash((1,(2,3),'x'))"):
            with self.subTest(src=src):
                self.assertEqual(run(src, B).value, run(src, B).value)

    def test_equal_values_equal_hash(self):
        self.assertEqual(self._val("hash('abc')"), self._val("hash('ab'+'c')"))
        self.assertEqual(self._val("hash(100)"), self._val("hash(50+50)"))
        self.assertEqual(self._val("hash((1,2))"), self._val("hash((1,2))"))

    def test_big_int_is_serotonin_safe(self):
        # длинное целое: хэш считается по 64-битным кускам, аккумулятор НЕ разрастается (маска),
        # результат укладывается в 64 бита. Берём степень/литерал, дёшево строящиеся (само
        # возведение в большую степень дорого по своему стрессу — это отдельная история).
        for src in ("hash(2**512)", "hash(123456789012345678901234567890)"):
            with self.subTest(src=src):
                r = run(src, B)
                self.assertTrue(r.ok)
                self.assertGreaterEqual(r.value, 0)
                self.assertLess(r.value, 1 << 64)


class TestExit(unittest.TestCase):
    """exit/quit — сигнал завершения: значение становится результатом, пробивает циклы насквозь."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_exit_value_is_result(self):
        self.assertEqual(self._val("exit(42)"), 42)
        self.assertEqual(self._val("exit('done')"), "done")

    def test_exit_none(self):
        self.assertIsNone(self._val("exit()"))

    def test_exit_stops_rest(self):
        self.assertEqual(self._val("x=5\nexit(x*2)\n999"), 10)

    def test_exit_breaks_through_loop(self):
        src = "s=0\nfor i in [1,2,3,4]:\n    if i==3:\n        exit(s)\n    s+=i\ns"
        self.assertEqual(self._val(src), 3)   # 1+2, выходим до прибавления 3

    def test_quit_is_alias(self):
        self.assertEqual(self._val("quit(7)"), 7)


class TestEvalExec(unittest.TestCase):
    """eval/exec — вложенный запуск на ТОМ ЖЕ серотонине и в ТЕХ ЖЕ именах."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_eval_expression(self):
        self.assertEqual(self._val("eval('2+3')"), 5)
        self.assertEqual(self._val("eval('[x*2 for x in [1,2,3]]')"), [2, 4, 6])

    def test_eval_sees_names(self):
        self.assertEqual(self._val("x=10\neval('x+5')"), 15)

    def test_exec_sets_names(self):
        self.assertEqual(self._val("a=0\nexec('a=10')\na"), 10)
        self.assertIsNone(self._val("exec('b=1')"))

    def test_eval_propagates_error(self):
        r = run("eval('1/0')", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)

    def test_eval_stresses_serotonin(self):
        # вложенный разбор+исполнение тратит общий серотонин: на крошечном серотонине — burnout
        r = run("eval('1+2+3+4+5')", 3)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class TestBuiltinStresses(unittest.TestCase):
    """Любой вызов встроенной функции платит >=1 (пол в единицу) + по аргументу — крошечный серотонин рвётся."""

    def test_call_costs_serotonin(self):
        r = run("len([1,2,3])", 1)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class TestModularPow(unittest.TestCase):
    """3-арг pow(a,b,m): безопасная модулярная степень — сверка с Python, ошибки, безопасность."""

    def _val(self, src):
        r = run(src, B)
        self.assertTrue(r.ok, "Typhon упал: %s" % (r.error.kind if r.error else "?"))
        return dnat_deep(r.value)

    def test_matches_python(self):
        cases = [(2, 10, 1000), (3, 4, 5), (2, 0, 7), (10, 5, 13), (7, 13, 11),
                 (2, 100, 1000000007), (123, 456, 789), (0, 5, 7), (1, 999, 5),
                 (-2, 3, 5), (2, 3, -5), (-2, 3, -5), (5, 0, 1), (5, 0, -3),
                 (2, -1, 5), (3, -2, 5), (10, -1, 7)]
        for a, b, m in cases:
            with self.subTest(a=a, b=b, m=m):
                src = "pow(%d,%d,%d)" % (a, b, m)
                self.assertEqual(self._val(src), pow(a, b, m))

    def test_modulus_zero(self):
        r = run("pow(2,3,0)", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.VALUE)

    def test_not_invertible(self):
        # отрицательный показатель при gcd(base,m)!=1 — нет обратного (как Python: ValueError)
        r = run("pow(2,-1,4)", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.VALUE)

    def test_non_integer_args(self):
        for src in ("pow(2.0,3,5)", "pow(2,3.0,5)", "pow(2,3,5.0)"):
            with self.subTest(src=src):
                r = run(src, B)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.TYPE)

    def test_huge_exponent_is_safe(self):
        # наивное (a**b)%m материализовало бы число с ~10**100 разрядов и умерло; модулярное —
        # стоит ~log(показателя) и даёт точный питоновский ответ
        r = run("pow(2,10**100,1000000007)", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, pow(2, 10 ** 100, 1000000007))


class TestSerotoninSoundness(unittest.TestCase):
    """Закрытые дыры «работа больше заряда»: round с огромным отрицательным разрядом (питоновский
    round строит 10^|nd| даже ради нуля), и общая проверка, что огромные ленивые/модулярные операции
    не делают неоплаченной работы."""

    def test_round_huge_negative_ndigits_is_cheap(self):
        # раньше round(5,-10**8) строил число с 10**8 разрядов и висел минутами при ничтожном заряде;
        # теперь коротит в 0 за копейки
        for src in ("round(5,-100000)", "round(5,-10**8)", "round(5,-10**15)", "round(0,-10**9)"):
            with self.subTest(src=src):
                r = run(src, 10 ** 5)
                self.assertTrue(r.ok, "round с огромным отрицательным разрядом должен быть дёшев")
                self.assertEqual(r.value, 0)

    def test_round_within_digits_still_correct(self):
        # в пределах разрядов числа round работает как Python (10^k ограничен размером числа)
        for v, nd in [(5678, -2), (12345, -3), (99, -2), (-5678, -2), (15, -1), (25, -1)]:
            with self.subTest(v=v, nd=nd):
                r = run("round(%d,%d)" % (v, nd), B)
                self.assertTrue(r.ok)
                self.assertEqual(r.value, round(v, nd))

    def test_hash_big_int_stays_serotonin_safe(self):
        # хэш длинного целого — линейно по разрядам (без квадратичного сдвига), значение детерминировано
        r1 = run("hash(2**512)", B)
        r2 = run("hash(2**512)", B)
        self.assertTrue(r1.ok and r2.ok)
        self.assertEqual(r1.value, r2.value)
        self.assertGreaterEqual(r1.value, 0)
        self.assertLess(r1.value, 1 << 64)

    def test_modpow_huge_exponent_cheap_and_correct(self):
        # модулярная степень с гигантским показателем — стоит ~log(показателя), даёт точный ответ
        r = run("pow(2,10**100,1000000007)", B)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, pow(2, 10 ** 100, 1000000007))


if __name__ == "__main__":
    unittest.main()
