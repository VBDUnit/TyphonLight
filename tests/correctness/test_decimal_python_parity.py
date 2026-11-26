# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Нулевые и особые случаи Decimal — сверка с `decimal` Python (контекст по умолчанию).

Правило одно: либо как в Python, либо явный отказ `python_mismatch`. Тихо другой результат
недопустим — по нему скрипт отличает песочницу от Python одной строкой.

Сверка идёт перебором: значения × операции, ответ Python берётся из самого Python. Числа
подобраны так, чтобы точность контекста Python (28 цифр) не участвовала: у нас потолок 256
цифр, и это известное отличие, а не предмет этой сверки.

Отдельно — номер строки у ошибок времени исполнения: позицию даёт инструкция, через которую
ошибка прошла."""

import decimal
import math
import unittest

from typhon_light.errors import ErrorKind
from typhon_light.evaluator import __run_internal as run_proc

ЗНАЧЕНИЯ = ["Decimal('0')", "Decimal('-0')", "Decimal('0.0')", "Decimal('1')", "Decimal('-1')",
            "Decimal('2.5')", "Decimal('-2.5')", "Decimal('0.5')", "Decimal('Infinity')",
            "Decimal('-Infinity')", "Decimal('NaN')", "Decimal('-NaN')", "Decimal('1E+5')"]
ПОКАЗАТЕЛИ = ["0", "1", "2", "3", "-1", "-2", "Decimal('0')", "Decimal('-0')", "Decimal('-1')",
              "Decimal('2')", "Decimal('2.0')", "Decimal('0.5')", "Decimal('-0.5')",
              "Decimal('Infinity')", "Decimal('-Infinity')", "Decimal('NaN')"]
ФУНКЦИИ = ["math.sqrt(%s)", "math.log(%s)", "math.log10(%s)", "math.exp(%s)",
           "%s.sqrt()", "%s.ln()", "%s.log10()", "%s.exp()", "int(%s)", "float(%s)",
           "round(%s)", "round(%s, 1)", "round(%s, -1)", "math.floor(%s)", "math.ceil(%s)",
           "abs(%s)", "-%s", "+%s", "[%s]", "divmod(%s, Decimal('2'))", "%s == %s"]


def _случаи():
    for a in ЗНАЧЕНИЯ:
        for p in ПОКАЗАТЕЛИ:
            yield "%s ** %s" % (a, p)
        for op in ("/", "//", "%"):
            for b in ЗНАЧЕНИЯ:
                yield "%s %s %s" % (a, op, b)
        for f in ФУНКЦИИ:
            yield f.replace("%s", a)


def _python(выражение):
    try:
        v = eval(выражение, {"Decimal": decimal.Decimal, "math": math})
    except Exception:
        return None                                 # отказ
    if isinstance(v, float) and v != v:
        return "nan"
    return repr(v)


class НулевыеИОсобые(unittest.TestCase):

    def test_matches_python_or_refuses_explicitly(self):
        тихие = []
        for выражение in _случаи():
            ждём = _python(выражение)
            r = run_proc("repr(%s)" % выражение, 10_000_000)
            if r.ok:
                if ждём is None:
                    тихие.append("%s: Python отказывает, здесь %s" % (выражение, r.value))
                elif r.value != ждём:
                    тихие.append("%s: Python %s, здесь %s" % (выражение, ждём, r.value))
            elif ждём is not None and r.error.kind != ErrorKind.PYTHON_MISMATCH:
                тихие.append("%s: Python %s, здесь отказ без признака: %s"
                             % (выражение, ждём, r.error.message))
        self.assertEqual(тихие, [])

    def test_zero_to_zero_is_an_error(self):
        for выражение in ("Decimal(0) ** 0", "Decimal('-0') ** Decimal(0)", "Decimal('0.0') ** 0"):
            with self.subTest(выражение=выражение):
                r = run_proc(выражение, 10_000_000)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.VALUE)

    def test_blocked_methods_carry_the_marker(self):
        for метод in ("sqrt", "ln", "log10", "exp", "quantize", "normalize"):
            with self.subTest(метод=метод):
                r = run_proc("Decimal(2).%s()" % метод, 10_000_000)
                self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
                self.assertEqual(r.error.mismatch, "decimal-method")

    def test_signaling_nan_is_not_hashable(self):
        for выражение in ("hash(Decimal('sNaN'))", "{Decimal('sNaN'): 1}", "{Decimal('sNaN')}"):
            with self.subTest(выражение=выражение):
                r = run_proc(выражение, 10_000_000)
                self.assertEqual(r.error.kind, ErrorKind.TYPE)

    def test_mixed_float_message_names_operands_in_order(self):
        for выражение, ждём in (
                ("Decimal(2) + 1.5", "'decimal.Decimal' and 'float'"),
                ("1.5 * Decimal(2)", "'float' and 'decimal.Decimal'"),
                ("Decimal(2) ** 0.5", "** or pow(): 'decimal.Decimal' and 'float'")):
            with self.subTest(выражение=выражение):
                r = run_proc(выражение, 10_000_000)
                self.assertIn(ждём, r.error.message)


class СтрокаОшибкиИсполнения(unittest.TestCase):
    """Ошибка, поднятая во время исполнения, называет строку — как ошибка разбора."""

    СЛУЧАИ = [
        ('x = 1\ny = "a".foo', "line 2: 'str' object has no attribute 'foo'"),
        ("x = 1\nlen(1, 2)", "line 2: "),
        ("x = 1\ny = 1 / 0", "line 2: division by zero"),
        ("def f(a):\n    return a / 0\nx = 1\nf(2)", "line 2: division by zero"),
        ("x = [1,\n  2]\ny = x[9]", "line 3: "),
        ('x = 1\nexec("y = 1\\nz = 1 / 0")', "line 2: division by zero"),
        ("x = 1\nfor i in range(3):\n    if i == 2:\n        y = 1 / 0", "line 4: "),
    ]

    def test_runtime_errors_name_the_line(self):
        for исходник, начало in self.СЛУЧАИ:
            with self.subTest(исходник=исходник):
                r = run_proc(исходник, 10_000_000)
                self.assertFalse(r.ok)
                self.assertTrue(r.error.message.startswith(начало), r.error.message)
                self.assertIsNotNone(r.error.position)
                self.assertEqual(r.error.position.line, int(начало.split()[1].rstrip(":")))

    def test_line_is_given_once(self):
        r = run_proc("def f():\n    return 1 / 0\nf()", 10_000_000)
        self.assertEqual(r.error.message.count("line "), 1, r.error.message)

    def test_burnout_has_no_line(self):
        # Строка, на которой кончился запас работы, случайна и уведёт искать не там
        # (общий вид с TyphonHeavy, вердикт 20.10).
        r = run_proc("x = 1\nwhile True:\n    x = x + 1", 100_000)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)
        self.assertIsNone(r.error.position)
        self.assertFalse(r.error.message.startswith("line "), r.error.message)
        self.assertNotIn("serotonin", r.error.message.lower())

    def test_nested_parse_error_names_both_lines(self):
        for исходник, ждём in (
                ("x = 1\ny = eval('1 +')", "line 2: in the code passed to eval(), line 1: invalid syntax"),
                ("x = 1\nexec('y = 1\\nz = (')",
                 "line 2: in the code passed to exec(), line 2: '(' was never closed")):
            with self.subTest(исходник=исходник):
                self.assertEqual(run_proc(исходник, 10_000_000).error.message, ждём)

    def test_function_declared_by_exec_reports_the_call_line(self):
        r = run_proc("x = 1\nexec('def f():\\n    y = 1\\n    return 1 / 0')\nz = 2\nf()",
                     10_000_000)
        self.assertEqual(r.error.message, "line 4: division by zero")

    def test_function_as_value_names_the_line(self):
        for исходник, ждём in (
                ("x = 1\ns = math.sqrt", "line 2: `math.sqrt` is a function, not a value"),
                ("x = 1\ns = 'a'.upper", "line 2: `.upper` is a method of str, not a value")):
            with self.subTest(исходник=исходник):
                r = run_proc(исходник, 10_000_000)
                self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
                self.assertEqual(r.error.mismatch, "func-as-value")
                self.assertTrue(r.error.message.startswith(ждём), r.error.message)


class РазборDecimal(unittest.TestCase):
    """Разбор строки в Decimal и int — общий вид с TyphonHeavy (вердикт 20.10)."""

    def test_nan_payload(self):
        for текст in ("NaN123", "-sNaN5", "nan١"):
            with self.subTest(текст=текст):
                r = run_proc("Decimal('%s')" % текст, 10_000_000)
                self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
                self.assertEqual(r.error.mismatch, "nan-payload")
        for текст, ждём in (("NaN0", "Decimal('NaN')"), ("-NaN000", "Decimal('-NaN')"),
                            ("sNaN00", "Decimal('sNaN')")):
            with self.subTest(текст=текст):
                self.assertEqual(run_proc("repr(Decimal('%s'))" % текст, 10_000_000).value, ждём)

    def test_other_script_digits(self):
        for исходник, ждём in (("str(Decimal('١٢٣'))", "123"), ("int('١٢٣')", 123),
                               ("str(Decimal('١.٥'))", "1.5"), ("int('१२३')", 123)):
            with self.subTest(исходник=исходник):
                r = run_proc(исходник, 10_000_000)
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, ждём)

    def test_one_text_for_every_refusal(self):
        for текст in ("abc", "", "  ", "1.2.3", "1e", "NaNx", "NaN-1", "Infinity1", "--1"):
            with self.subTest(текст=текст):
                r = run_proc("Decimal(%r)" % текст, 10_000_000)
                self.assertEqual(r.error.kind, ErrorKind.VALUE)
                self.assertEqual(r.error.message, "line 1: could not convert string to Decimal")

    def test_negative_nan_prints_without_sign(self):
        for исходник, ждём in (("str(-float('nan'))", "nan"), ("repr(-float('nan'))", "nan"),
                               ("f'{-float(\"nan\"):+}'", "+nan")):
            with self.subTest(исходник=исходник):
                self.assertEqual(run_proc(исходник, 10_000_000).value, ждём)


if __name__ == "__main__":
    unittest.main()
