# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Просьбы модулей системы (письма от 23.10).

1. Ошибку библиотеки можно поймать стандартным классом, не импортируя библиотеку:
   `TyphonError` — наследник `ValueError`.
2. Поиск по большому тексту с многими совпадениями: цена и объём кадра растут с размером
   текста, а не с «размером текста × числом совпадений»; есть операция «только позиции»."""

import unittest

from typhon_light import tre
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.evaluator import __run_internal as run_proc
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_serialize as S


def _текст(строк):
    return "\n".join("line %05d: some ordinary text here %s"
                     % (i, "TODO fix" if i % 20 == 0 else "ok") for i in range(строк))


class ОшибкаЛовитсяValueError(unittest.TestCase):

    def test_typhon_error_is_a_value_error(self):
        self.assertTrue(issubclass(TyphonError, ValueError))

    def test_broken_pattern_is_caught_as_value_error(self):
        try:
            tre.search("([", "x", DANGER_run_in_current_process=True)
        except ValueError as e:
            self.assertEqual(e.kind, ErrorKind.SYNTAX)
            self.assertTrue(e.message)
            self.assertEqual(str(e), e.message)
        else:
            self.fail("битый шаблон не поднял ошибку")

    def test_burnout_is_caught_as_value_error(self):
        with self.assertRaises(ValueError) as cm:
            tre.search("(a+)+b", "a" * 30 + "c", serotonin=10_000,
                       DANGER_run_in_current_process=True)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_caller_mistake_is_not_a_value_error(self):
        # поломка вызывающего (неверный вызов) остаётся своим классом и не ловится как ошибка шаблона
        with self.assertRaises(TypeError):
            tre.search("a")

    def test_inner_value_error_handlers_do_not_swallow_burnout(self):
        # обработчики `except ValueError` внутри библиотеки окружают только вызовы Python:
        # выгорание рядом с ними остаётся выгоранием, а не «неверным значением»
        for исходник in ("'abc' * 1000000 + 'x'.index('q')", "('x' * 1000000).index('q')",
                         "float.fromhex('0x' + '1' * 1000000)"):
            with self.subTest(исходник=исходник):
                r = run_proc(исходник, 10_000)
                self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class ПоискПоБольшомуТексту(unittest.TestCase):

    def _цена(self, функция, строк):
        r = функция("TODO", _текст(строк), 8, serotonin=10 ** 9, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error)
        return 10 ** 9 - r.serotonin_remaining, r.value

    def test_finditer_cost_is_linear_in_text(self):
        for функция in (tre.finditer_extended, tre.findall_extended, tre.finditer_spans_extended):
            with self.subTest(функция=функция.__name__):
                малая, _ = self._цена(функция, 2000)
                большая, _ = self._цена(функция, 8000)
                self.assertLess(большая, 5 * малая,
                                "вчетверо больший текст подорожал больше чем впятеро")

    def test_frame_carries_the_text_once(self):
        текст = _текст(4000)
        r = tre.finditer_extended("TODO", текст, 8, serotonin=10 ** 9, DANGER_run_in_current_process=True)
        self.assertEqual(len(r.value), 200)
        кадр = S.pack(Serotonin(10 ** 9), r.value)
        self.assertLess(len(кадр), 2 * len(текст))

    def test_spans_only(self):
        r = tre.finditer_spans_extended("TODO", _текст(4000), 8, serotonin=10 ** 9,
                                        DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(len(r.value), 200)
        self.assertTrue(all(isinstance(p, tuple) and len(p) == 2 for p in r.value))
        текст = _текст(4000)
        self.assertEqual(текст[r.value[0][0]:r.value[0][1]], "TODO")
        self.assertLess(len(S.pack(Serotonin(10 ** 9), r.value)), 50 * len(r.value))   # без текста

    def test_spans_through_the_worker(self):
        self.assertEqual(tre.finditer_spans(r"a+", "xaaybaa"), [(1, 3), (5, 7)])

    def test_same_string_is_packed_once(self):
        s = "x" * 100_000
        кадр = S.pack(Serotonin(10 ** 9), [s] * 100)
        self.assertLess(len(кадр), 2 * len(s))
        обратно = S.unpack(Serotonin(10 ** 9), кадр)
        self.assertEqual(обратно, [s] * 100)

    def test_search_cost_per_character(self):
        r = run_proc("tre.search('QQQ', t)", 10 ** 9, {"t": "x" * 100_000})
        self.assertLess((10 ** 9 - r.serotonin_remaining) / 100_000, 12)


if __name__ == "__main__":
    unittest.main()
