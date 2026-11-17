# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты публичной поверхности (typhon_light.run / typhon_light.run_async).

Публичный вход по умолчанию гоняет код в ОТДЕЛЬНОМ процессе через пул-одиночку; флаг
DANGER_run_in_current_process=True — в текущем процессе. Раньше эти пути не были покрыты (тесты звали
внутреннее ядро напрямую), здесь закрываем: оба режима, входные данные, сохранение топологии ссылок через
процесс, распространение ошибок, выгорание, проверка влезания серотонина в 32 бита, асинхронный путь."""

import asyncio
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import typhon_light
from typhon_light import run, run_async, RunResult, ErrorKind
from typhon_light.api import _shutdown
from typhon_light.config import SEROTONIN_TRANSPORT_MAX

BIG = 10 ** 6


class _Base(unittest.TestCase):
    def tearDown(self):
        _shutdown()                       # закрыть пул-одиночку между тестами


class TestPublicSurface(_Base):
    def test_exports(self):
        self.assertEqual(set(typhon_light.__all__),
                         {"run", "run_async", "RunResult", "analyze", "analyze_async", "AnalyzeResult",
                          "TyphonError", "ErrorKind", "Position", "tre",
                          # Описание языка для того, кто на нём пишет. Публичное намеренно:
                          # смысл в том, чтобы его читали ДО написания скрипта, а не после
                          # отказа. См. typhon_light/language_prompt.py.
                          "get_language_prompt",
                          # Закрытие асинхронного пула. Публичное вынужденно: asyncio.run()
                          # закрывает цикл сразу после корутины, а воркеры живут дольше, и
                          # без явного закрытия Python сыплет «Event loop is closed» из
                          # сборщика мусора. См. api.aclose().
                          "aclose",
                          # Подстановка своей реализации запуска процессов. Публичная:
                          # хост, у которого всякое обращение к внешней среде идёт через
                          # собственный механизм, подключает его без обращения к
                          # внутренним подмодулям.
                          "set_process_io", "get_process_io", "ProcessIOMethods",
                          # Дверь хоста: время, ожидание, фон и запуск процессов стороны
                          # хозяина — через подставляемый объект. См. typhon_light/host.py.
                          "set_host", "get_host", "HostMethods",
                          # Параметры запуска одним объектом: проверки при сборке, а не в
                          # середине прогона. См. typhon_light/parameters.py.
                          "TyphonLightRunParameters"})

    def test_returns_run_result(self):
        r = run("2 + 3", BIG)
        self.assertIsInstance(r, RunResult)


class TestProcessPath(_Base):
    def test_simple(self):
        r = run("2 + 3", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_inputs(self):
        r = run("x * y", BIG, inputs={"x": 6, "y": 7})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_topology_preserved_across_process(self):
        r = run("a = [1, 2]\n[a, a]", BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, [[1, 2], [1, 2]])
        self.assertIs(r.value[0], r.value[1])         # общая ссылка доехала 1 в 1

    def test_error_propagates(self):
        r = run("1 / 0", BIG)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.ZERO_DIVISION)


class TestCurrentProcessPath(_Base):
    def test_simple(self):
        r = run("2 + 3", BIG, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_inputs(self):
        r = run("x * y", BIG, inputs={"x": 6, "y": 7}, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_name_error(self):
        r = run("undefined_name", BIG, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)

    def test_burnout(self):
        r = run("9 ** 99999", 1, DANGER_run_in_current_process=True)   # запас 1 — выгорит сразу
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


class TestSerotoninTransportCheck(_Base):
    def test_rejects_over_u32(self):
        with self.assertRaises(ValueError):
            run("1", SEROTONIN_TRANSPORT_MAX + 1)

    def test_rejects_over_u32_in_current_process(self):
        with self.assertRaises(ValueError):
            run("1", SEROTONIN_TRANSPORT_MAX + 1, DANGER_run_in_current_process=True)

    def test_accepts_max(self):
        r = run("1", SEROTONIN_TRANSPORT_MAX, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok)


class TestAsyncPath(_Base):
    def test_run_async(self):
        r = asyncio.run(run_async("7 * 6", BIG))
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_run_async_inputs(self):
        r = asyncio.run(run_async("a + b", BIG, inputs={"a": 20, "b": 22}))
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)


class TestPoolSingleton(_Base):
    def test_pool_recreated_after_shutdown(self):
        r1 = run("1 + 1", BIG)
        self.assertEqual(r1.value, 2)
        _shutdown()                                   # закрыли одиночку
        r2 = run("2 + 2", BIG)                         # пул создаётся заново, лениво
        self.assertEqual(r2.value, 4)


if __name__ == "__main__":
    unittest.main()
