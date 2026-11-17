# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Интерфейс запуска (5.7): результат программы, конверт результата, импорт входных данных
с клонированием и стрессом, граница ошибок.
Ожидаемые результаты сверены с настоящим Python."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typhon_light.evaluator import __run_internal as run, RunResult
from typhon_light.errors import ErrorKind
from typhon_light.values.DANGER_dictionary import TyphonDict


B = 10 ** 7        # щедрый серотонин для тестов корректности


class TestResultNuance1(unittest.TestCase):
    """Результат — значение ПОСЛЕДНЕЙ инструкции верхнего уровня, если она выражение,
    иначе «ничего»."""

    def test_last_statement_is_expression(self):
        self.assertEqual(run("x = 10\n40 + 2", B).value, 42)
        self.assertEqual(run("40 + 2", B).value, 42)

    def test_last_statement_is_assignment(self):
        self.assertIsNone(run("40 + 2\nx = 10", B).value)
        self.assertIsNone(run("x = 10", B).value)

    def test_empty_program(self):
        self.assertIsNone(run("", B).value)


class TestEnvelopeNuance2(unittest.TestCase):
    """Конверт {ок, значение, остаток_серотонина, ошибка}; остаток отдаётся и при ошибке."""

    def test_success_envelope(self):
        r = run("2 + 3", B)
        self.assertIsInstance(r, RunResult)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)
        self.assertIsNone(r.error)
        self.assertLess(r.serotonin_remaining, B)         # что-то потрачено
        self.assertGreater(r.serotonin_remaining, 0)

    def test_error_envelope_keeps_remaining(self):
        r = run("1 / 0", B)
        self.assertFalse(r.ok)
        self.assertIsNone(r.value)
        self.assertIsNotNone(r.error)
        self.assertLess(r.serotonin_remaining, B)         # остаток есть и при ошибке
        self.assertGreaterEqual(r.serotonin_remaining, 0)


class TestInputsNuance4(unittest.TestCase):
    """Импорт входов — проверка типов, клонирование изменяемого в новые/наши значения,
    стресс за содержимое; чужое отвергается."""

    def test_scalars_and_collections_import(self):
        self.assertEqual(run("x + y", B, {"x": 5, "y": 10}).value, 15)
        self.assertEqual(run("name", B, {"name": "Вася"}).value, "Вася")
        self.assertEqual(run("flag", B, {"flag": True}).value, True)
        self.assertIsNone(run("nothing", B, {"nothing": None}).value)
        self.assertEqual(run("L + [4]", B, {"L": [1, 2, 3]}).value, [1, 2, 3, 4])
        self.assertEqual(run("t", B, {"t": (1, 2)}).value, (1, 2))

    def test_dict_output_is_native(self):
        # на входе словарь пересобирается в наш TyphonDict (это проверяет test_convert);
        # на ВЫХОДЕ from_typhon распаковывает его обратно в нативный питоновский dict.
        r = run("d", B, {"d": {"k": 7}})
        self.assertTrue(r.ok)
        self.assertIsInstance(r.value, dict)              # нативный dict, не обёртка
        self.assertNotIsInstance(r.value, TyphonDict)
        self.assertEqual(r.value, {"k": 7})

    def test_list_input_is_cloned_not_shared(self):
        src = [1, 2, 3]
        r = run("L", B, {"L": src})
        self.assertIsNot(r.value, src)                    # импортированный список — НОВЫЙ объект
        self.assertEqual(r.value, src)                    # но равный по значению

    def test_nested_mutable_inside_tuple_is_cloned(self):
        inner = [1, 2]
        r = run("t", B, {"t": (inner,)})
        self.assertIsNot(r.value[0], inner)               # изменяемое внутри кортежа скопировано

    def test_foreign_inputs_rejected(self):
        for bad in [frozenset([1, 2]), len, bytearray(b"x"), object()]:
            r = run("v", B, {"v": bad})
            self.assertFalse(r.ok, "чужой вход должен быть отвергнут: %r" % (bad,))
            self.assertIsNotNone(r.error)

    def test_big_scalar_input_is_stressed(self):
        serotonin = 10 ** 7
        r = run("s", serotonin, {"s": "z" * 100000})
        self.assertTrue(r.ok)
        self.assertLessEqual(r.serotonin_remaining, serotonin - 100000)   # содержимое скаляра оплачено


class TestErrorBoundaryNuance15(unittest.TestCase):
    """Наружу только структурный результат; питоновская диагностика не утекает никогда."""

    def test_syntax_error_is_structured(self):
        r = run("x = = 5", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.SYNTAX)

    def test_out_of_serotonin_is_structured(self):
        r = run("'a' * 1000", 5)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_runtime_error_is_structured(self):
        r = run("1 / 0", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)

    def test_undefined_name_is_structured(self):
        r = run("nope", B)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_error_is_our_type_with_kind(self):
        # ошибка в конверте — наш структурный тип (есть .kind), а не сырое питоновское исключение
        r = run("1 / 0", B)
        self.assertTrue(hasattr(r.error, "kind"))


if __name__ == "__main__":
    unittest.main()
