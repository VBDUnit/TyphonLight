# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты слоя 8: обёртка над процессом-исполнителем (`typhon_light.pool.async_process`).

Гоняем настоящий исполнитель и поддельные процессы (для краха и сторожа). Проверяем: штатный результат,
входные данные, сохранение топологии через процесс, ошибку гостя, повторное использование, обнаружение
краха (WORKER_CRASHED), снятие по сторожу (TIMEOUT), закрытие."""

import asyncio
import sys
import unittest

from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.pool import frame
from typhon_light.pool.async_process import AsyncWorkerProcess

BIG = 50_000_000


def _ready_prefix():
    """Код для python -c: послать сигнал готовности и сбросить буфер."""
    return ("import sys,struct; sys.stdout.buffer.write(struct.pack('>I',%d)); "
            "sys.stdout.buffer.flush(); " % frame.READY_MAGIC)


def _прогнать(сценарий, command=None, spawn_timeout=60):
    """Запустить исполнителя, прогнать `сценарий(w)`, снять исполнителя."""
    async def обёртка():
        w = await AsyncWorkerProcess.start(command=command, spawn_timeout=spawn_timeout)
        try:
            return await сценарий(w)
        finally:
            await w.kill()
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(обёртка(), 120))
    finally:
        цикл.close()


class Штатно(unittest.TestCase):

    def test_simple(self):
        async def с(w):
            return await w.run_task("2 + 3", BIG), w.is_alive()
        r, жив = _прогнать(с)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)
        self.assertIsNone(r.error)
        self.assertLess(r.serotonin_remaining, BIG)
        self.assertTrue(жив)                          # пригоден для следующих задач

    def test_inputs(self):
        async def с(w):
            return await w.run_task("x * y", BIG, inputs={"x": 6, "y": 7})
        self.assertEqual(_прогнать(с).value, 42)

    def test_topology_through_process(self):
        async def с(w):
            return await w.run_task("a = [1, 2]\n[a, a]", BIG)
        r = _прогнать(с)
        self.assertEqual(r.value, [[1, 2], [1, 2]])
        self.assertIs(r.value[0], r.value[1])         # общая ссылка пережила границу процесса

    def test_guest_error(self):
        async def с(w):
            return await w.run_task("undefined_name", BIG), w.is_alive()
        r, жив = _прогнать(с)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertTrue(жив)                          # ошибка гостя — не повод выбрасывать исполнитель

    def test_reuse(self):
        async def с(w):
            return [await w.run_task(src, BIG) for src in ("1+1", "2*8", "'x'*3")]
        self.assertEqual([r.value for r in _прогнать(с)], [2, 16, "xxx"])

    def test_close(self):
        async def с(w):
            await w.run_task("1+1", BIG)
            await w.close()
            return w.is_alive()
        self.assertFalse(_прогнать(с))


class Сбои(unittest.TestCase):

    def test_crash_on_receive(self):
        # поддельный исполнитель: готов, читает заголовок задачи и выходит, не ответив → крах
        cmd = [sys.executable, "-c", _ready_prefix() + "sys.stdin.buffer.read(8)"]

        async def с(w):
            return await w.run_task("1+1", BIG), w.is_alive()
        r, жив = _прогнать(с, cmd)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)
        self.assertFalse(жив)

    def test_timeout(self):
        # поддельный исполнитель: готов, но на задачу не отвечает (спит) → снятие по сторожу
        cmd = [sys.executable, "-c", _ready_prefix() + "import time; time.sleep(30)"]

        async def с(w):
            return await w.run_task("1+1", BIG, timeout=1), w.is_alive()
        r, жив = _прогнать(с, cmd)
        self.assertEqual(r.error.kind, ErrorKind.TIMEOUT)
        self.assertFalse(жив)

    def test_run_on_dead_is_crashed(self):
        cmd = [sys.executable, "-c", _ready_prefix() + "sys.stdin.buffer.read(8)"]

        async def с(w):
            await w.run_task("1+1", BIG)               # первый запуск убивает поддельного
            return await w.run_task("2+2", BIG)        # второй — на мёртвом
        self.assertEqual(_прогнать(с, cmd).error.kind, ErrorKind.WORKER_CRASHED)

    def test_garbage_instead_of_ready_from_live_worker(self):
        """Исполнитель жив, но прислал мусор вместо сигнала готовности: запуск отказывает
        быстро, а не ждёт диагностику живого процесса вечно."""
        import time
        cmd = [sys.executable, "-c",
               "import sys, time; sys.stdout.write('SERVICE NOISE'); sys.stdout.flush(); "
               "time.sleep(30)"]
        начало = time.monotonic()
        with self.assertRaises(TyphonError) as cm:
            _прогнать(lambda w: None, cmd, spawn_timeout=20)
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)
        self.assertLess(time.monotonic() - начало, 10, "запуск ждал диагностику живого процесса")

    def test_spawn_timeout(self):
        # исполнитель не шлёт готовность вовсе → запуск не удаётся за отведённое время
        cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
        with self.assertRaises(TyphonError) as cm:
            _прогнать(lambda w: None, cmd, spawn_timeout=1)
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)


if __name__ == "__main__":
    unittest.main()
