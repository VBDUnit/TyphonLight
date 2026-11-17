# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Уровень 3: всё вместе — пул, прогоны, переиспользование, нагрузка.

Уровни 1 и 2 проверены, поэтому поломка здесь означает, что виноват пул: интерфейс и
протокол уже подтверждены.

Отдельный раздел — **ловушка асинхронного контекста**. ТЗ называет её обязательной, и не
зря: это самая частая беда асинхронного кода, и проявляется она ЗАВИСАНИЕМ, а не ошибкой,
если не позаботиться.
"""

import asyncio
import unittest

import typhon_light
from tests.correctness._process_io_fake import FakeProcessIO
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.pool import frame, message
from typhon_light.pool.async_pool import AsyncWorkerPool
from typhon_light.pool.async_process import AsyncWorkerProcess
from typhon_light.serotonin import Serotonin

ЗАПАС = 1_000_000
ОЖИДАНИЕ = 30.0


def _прогнать(корутина, таймаут=ОЖИДАНИЕ):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


def _кадр(amount, body):
    return frame._HEADER.pack(amount, len(body)) + body


class _ОтвечающаяПодделка(FakeProcessIO):
    """Подделка, ведущая себя как настоящий воркер: сигнал готовности и настоящие кадры."""

    def __init__(self, значение=7):
        FakeProcessIO.__init__(self)
        self._значение = значение
        self.задач_обработано = 0

    async def spawn(self, command, env):
        handle = await FakeProcessIO.spawn(self, command, env)
        self.push_stdout(handle, frame.struct.pack(">I", frame.READY_MAGIC)
                         if hasattr(frame, "struct") else __import__("struct").pack(
                             ">I", frame.READY_MAGIC))
        return handle

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        if self.silent or not self.is_alive(handle):
            return
        await self._подумать()        # без паузы задачи идут по очереди — см. _подумать
        amount, size = frame._HEADER.unpack(data[:8])
        self.задач_обработано += 1
        s = Serotonin(max(1, amount - 100))
        тело = message.pack_result(s, True, self._значение, None, None)
        from typhon_light.pool import output
        self.push_stderr(handle, output.КОНЕЦ_ЗАДАЧИ)   # как настоящий воркер: конец печати
        self.push_stdout(handle, _кадр(s.remaining, тело))


class ПулРаботаетЧерезИнтерфейс(unittest.TestCase):

    def test_single_task(self):
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=7)
            пул = AsyncWorkerPool(io=io, reaper_interval=3600)
            try:
                return await пул.submit("1", ЗАПАС)
            finally:
                await пул.close()
        r = _прогнать(сценарий())
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 7)

    def test_worker_is_reused_between_tasks(self):
        """Десять прогонов через один воркер: пул обязан переиспользовать, а не плодить."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            пул = AsyncWorkerPool(io=io, reaper_interval=3600)
            try:
                for _ in range(10):
                    r = await пул.submit("1", ЗАПАС)
                    self.assertTrue(r.ok)
                return io, await пул.stats()
            finally:
                await пул.close()
        io, статистика = _прогнать(сценарий())
        self.assertEqual(io.calls["spawn"], 1,
                         "воркер не переиспользован: запусков %d" % io.calls["spawn"])
        self.assertEqual(io.задач_обработано, 10)
        self.assertEqual(статистика["total"], 1)

    def test_hundred_tasks_in_a_row(self):
        """Нагрузка: редкие ошибки согласования вылезают на объёме, а не на одном прогоне."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            пул = AsyncWorkerPool(io=io, reaper_interval=3600)
            try:
                значения = []
                for _ in range(100):
                    r = await пул.submit("1", ЗАПАС)
                    значения.append(r.value if r.ok else None)
                return значения
            finally:
                await пул.close()
        значения = _прогнать(сценарий())
        self.assertEqual(значения, [7] * 100, "на объёме результаты разъехались")

    def test_ceiling_is_never_exceeded(self):
        """Инвариант 1: число живых не превысит потолок ни при какой гонке.

        ⚠ Задержка ответа обязательна. Без неё подделка отвечает синхронно, тридцать задач
        выполняются строго по очереди, и пулу хватает ОДНОГО воркера — при снятом потолке
        тоже одного. Мутационный стенд это и показал: проверка была пустой.

        С задержкой задачи реально держат воркеров одновременно, и без потолка пул поднял
        бы тридцать процессов вместо трёх."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            io.answer_delay = 0.05                      # воркер занят — место не отдаётся
            пул = AsyncWorkerPool(io=io, max_workers=3, reaper_interval=3600)
            try:
                await asyncio.gather(*[пул.submit("1", ЗАПАС) for _ in range(30)])
                return io.calls["spawn"], await пул.stats()
            finally:
                await пул.close()
        запусков, статистика = _прогнать(сценарий())
        self.assertLessEqual(запусков, 3,
                             "ПОТОЛОК ПРЕВЫШЕН: запущено %d воркеров при пределе 3" % запусков)
        self.assertGreater(запусков, 1,
                           "задачи не шли одновременно — проверка потолка пустая")
        self.assertLessEqual(статистика["total"], 3)

    def test_dead_worker_is_replaced(self):
        """Пункт 6 приёмки: процесс умер посреди работы — пул поднимает новый."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            пул = AsyncWorkerPool(io=io, reaper_interval=3600)
            try:
                первый = await пул.submit("1", ЗАПАС)
                for handle in list(io.processes):
                    io.die(handle)                      # воркер умер между задачами
                второй = await пул.submit("1", ЗАПАС)
                return io, первый, второй
            finally:
                await пул.close()
        io, первый, второй = _прогнать(сценарий())
        self.assertTrue(первый.ok)
        self.assertTrue(второй.ok, "пул не поднял нового воркера взамен мёртвого")
        self.assertEqual(io.calls["spawn"], 2)

    def test_slot_is_released_even_on_crash(self):
        """Инвариант 2: место освобождается ВСЕГДА — иначе ожидающий зависнет навсегда.

        ⚠ Проверять надо ЖДУЩЕЙ задачей при потолке в одного воркера. Прежняя версия просто
        запускала вторую задачу подряд: место к тому времени освобождалось само собой, и
        при снятом освобождении тест всё равно зеленел. Мутационный стенд это показал.

        Здесь первая задача умирает, а вторая УЖЕ СТОИТ в очереди за единственным местом.
        Не освободили — она не дождётся никогда."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            io.answer_delay = 0.05
            пул = AsyncWorkerPool(io=io, max_workers=1, reaper_interval=3600)
            try:
                async def падающая():
                    # воркер умирает прямо во время работы — место обязано вернуться
                    await asyncio.sleep(0.01)
                    for handle in list(io.processes):
                        io.die(handle)
                первая = пул.submit("1", ЗАПАС)
                убийца = падающая()
                вторая = пул.submit("1", ЗАПАС)          # уже ждёт единственного места
                итог = await asyncio.gather(первая, убийца, вторая, return_exceptions=True)
                return итог[2]
            finally:
                await пул.close()
        вторая = _прогнать(сценарий(), таймаут=15)
        self.assertNotIsInstance(вторая, asyncio.TimeoutError,
                                 "место не освободилось — ждущая задача зависла навсегда")
        self.assertIsNotNone(вторая)

    def test_breaker_stops_spawn_storm(self):
        """Инвариант 4: серия неудачных запусков не превращается в лавину."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            io.spawn_fails = True
            пул = AsyncWorkerPool(io=io, reaper_interval=3600, spawn_retries=1,
                                  spawn_backoff=0, breaker_threshold=4)
            try:
                исходы = [await пул.submit("1", ЗАПАС) for _ in range(6)]
                return io.calls["spawn"], исходы
            finally:
                await пул.close()
        запусков, исходы = _прогнать(сценарий())
        self.assertTrue(all(not r.ok for r in исходы))
        self.assertLess(запусков, 12, "предохранитель не сработал: попыток %d" % запусков)
        self.assertEqual(исходы[-1].error.kind, ErrorKind.WORKER_CRASHED)


class ЛовушкаАсинхронногоКонтекста(unittest.TestCase):
    """ТЗ, п. 8.8: «проверять обязательно».

    Синхронный вызов изнутри работающего цикла событий обязан давать ВНЯТНУЮ ОШИБКУ, а не
    зависание. Тихая попытка спасти — вложенный цикл, увод в поток тайком — хуже громкого
    отказа: она даёт трудноуловимые зависания у пользователя, а не в тестах."""

    def test_sync_run_inside_loop_raises_clearly(self):
        async def сценарий():
            with self.assertRaises(RuntimeError) as cm:
                typhon_light.run("2 + 3", ЗАПАС)
            return str(cm.exception)
        сообщение = _прогнать(сценарий(), таймаут=10)
        self.assertIn("run_async", сообщение,
                      "ошибка не говорит, что делать вместо: %s" % сообщение)
        self.assertIn("цикл", сообщение.lower())

    def test_sync_analyze_inside_loop_raises_clearly(self):
        async def сценарий():
            with self.assertRaises(RuntimeError) as cm:
                typhon_light.analyze("x = 1", ЗАПАС)
            return str(cm.exception)
        сообщение = _прогнать(сценарий(), таймаут=10)
        self.assertIn("analyze_async", сообщение)

    def test_in_current_process_still_works_inside_loop(self):
        """Внутрипроцессный путь цикла не трогает, значит запрещать его нечего."""
        async def сценарий():
            return typhon_light.run("2 + 3", ЗАПАС, DANGER_run_in_current_process=True)
        r = _прогнать(сценарий(), таймаут=10)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_sync_run_outside_loop_works(self):
        """Обратная сторона: без цикла обычный путь обязан работать."""
        r = typhon_light.run("2 + 3", ЗАПАС)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)


class НастоящиеПроцессы(unittest.TestCase):
    """Уровень 3 на живых процессах: интерфейс по умолчанию, никаких подделок."""

    def test_async_run_end_to_end(self):
        async def сценарий():
            try:
                r = await typhon_light.run_async("2 + 40", ЗАПАС)
                return r
            finally:
                await typhon_light.aclose()
        r = _прогнать(сценарий(), таймаут=60)
        self.assertTrue(r.ok, "асинхронный прогон на живых процессах не прошёл")
        self.assertEqual(r.value, 42)

    def test_ten_async_runs_reuse_worker(self):
        async def сценарий():
            try:
                значения = []
                for i in range(10):
                    r = await typhon_light.run_async("%d + 1" % i, ЗАПАС)
                    значения.append(r.value if r.ok else None)
                return значения
            finally:
                await typhon_light.aclose()
        значения = _прогнать(сценарий(), таймаут=120)
        self.assertEqual(значения, list(range(1, 11)))

    def test_async_analyze_end_to_end(self):
        async def сценарий():
            try:
                return await typhon_light.analyze_async("x = 1\ny = x + z", ЗАПАС)
            finally:
                await typhon_light.aclose()
        res = _прогнать(сценарий(), таймаут=60)
        self.assertIn("z", res.free, "анализ через асинхронный путь дал не то")


if __name__ == "__main__":
    unittest.main(verbosity=2)
