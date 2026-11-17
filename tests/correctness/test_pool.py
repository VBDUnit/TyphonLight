# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты слоя 8: пул исполнителей (`typhon_light.pool.async_pool`).

Большинство — на поддельных исполнителях (быстро и детерминированно провоцируем то, по чему будет бить
атака: лавину одновременных запросов, петлю падений, дрейф учёта, простаивающие и втихую умершие
исполнители). Плюс прогон на настоящих процессах."""

import asyncio
import unittest

from typhon_light.errors import ErrorKind, worker_crashed
from typhon_light.evaluator import RunResult
from typhon_light.pool.async_pool import AsyncWorkerPool

BIG = 1_000_000


def _прогнать(корутина, предел=60):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, предел))
    finally:
        цикл.close()


async def _дождаться(условие, предел=5.0, шаг=0.01):
    for _ in range(int(предел / шаг)):
        if await условие():
            return True
        await asyncio.sleep(шаг)
    return await условие()


class FakeWorker:
    """Поддельный исполнитель в текущем процессе — для быстрых тестов логики пула."""

    def __init__(self, run_fn=None):
        self.alive = True
        self.run_fn = run_fn

    async def run_task(self, source, serotonin, inputs=None, timeout=None, mode="run",
                       на_вывод=None):
        if self.run_fn is not None:
            return await self.run_fn(self, source, serotonin, inputs, timeout)
        return RunResult(True, source, serotonin, None)

    def is_alive(self):
        return self.alive

    async def close(self):
        self.alive = False

    async def kill(self):
        self.alive = False


class FakeFactory:
    def __init__(self, run_fn=None, fail=False):
        self.run_fn = run_fn
        self.fail = fail
        self.calls = 0
        self.created = []

    async def __call__(self):
        self.calls += 1
        if self.fail:
            raise worker_crashed("поддельный сбой запуска")
        w = FakeWorker(self.run_fn)
        self.created.append(w)
        return w


class Пул(unittest.TestCase):

    def test_reuses_idle_worker(self):
        f = FakeFactory()

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, reaper_interval=100)
            for _ in range(5):
                self.assertTrue((await p.submit("x", BIG)).ok)
            итог = await p.stats()
            await p.close()
            return итог
        итог = _прогнать(сценарий())
        self.assertEqual(f.calls, 1)                  # один исполнитель на все пять задач
        self.assertEqual(итог["total"], 1)

    def test_never_exceeds_cap(self):
        состояние = {"cur": 0, "max": 0}

        async def run_fn(w, *a):
            состояние["cur"] += 1
            состояние["max"] = max(состояние["max"], состояние["cur"])
            await asyncio.sleep(0.02)
            состояние["cur"] -= 1
            return RunResult(True, None, BIG, None)

        f = FakeFactory(run_fn=run_fn)

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, max_workers=4, reaper_interval=100)
            await asyncio.gather(*[p.submit("x", BIG) for _ in range(30)])
            итог = await p.stats()
            await p.close()
            return итог
        итог = _прогнать(сценарий())
        self.assertLessEqual(состояние["max"], 4)     # одновременно — не больше потолка
        self.assertLessEqual(f.calls, 4)              # и исполнителей запущено не больше потолка
        self.assertLessEqual(итог["total"], 4)

    def test_all_complete_with_small_cap(self):
        async def run_fn(w, source, *a):
            await asyncio.sleep(0.01)
            return RunResult(True, source, BIG, None)

        f = FakeFactory(run_fn=run_fn)

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, max_workers=2, reaper_interval=100)
            итоги = await asyncio.gather(*[p.submit(i, BIG) for i in range(6)])
            await p.close()
            return итоги
        итоги = _прогнать(сценарий())
        self.assertEqual([r.value for r in итоги], list(range(6)))
        self.assertLessEqual(f.calls, 2)

    def test_crash_frees_slot_no_drift(self):
        async def crash(w, *a):
            w.alive = False                            # «крах» исполнителя
            return RunResult(False, None, 0, worker_crashed("бах"))

        f = FakeFactory(run_fn=crash)

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, max_workers=3, reaper_interval=100)
            for _ in range(20):
                r = await p.submit("x", BIG)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)
            итог = await p.stats()
            await p.close()
            return итог
        # после череды крахов учёт вернулся в ноль — дрейфа нет
        self.assertEqual(_прогнать(сценарий())["total"], 0)

    def test_spawn_storm_is_capped(self):
        f = FakeFactory(fail=True)                     # запуск всегда падает

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, max_workers=8, spawn_retries=0,
                                breaker_threshold=3, breaker_window=100, reaper_interval=100)
            итоги = [await p.submit("x", BIG) for _ in range(50)]
            await p.close()
            return итоги
        итоги = _прогнать(сценарий())
        self.assertTrue(all(not r.ok for r in итоги))
        # предохранитель не дал устроить лавину запусков
        self.assertLessEqual(f.calls, 5)               # ~порог, а не 50

    def test_idle_workers_are_trimmed(self):
        ворота = {}

        async def run_fn(w, *a):
            await ворота["событие"].wait()
            return RunResult(True, None, BIG, None)

        f = FakeFactory(run_fn=run_fn)

        async def сценарий():
            ворота["событие"] = asyncio.Event()
            p = AsyncWorkerPool(worker_factory=f, max_workers=8, idle_keep=1, idle_period=0.15,
                                reaper_interval=0.03)
            задачи = [asyncio.ensure_future(p.submit("x", BIG)) for _ in range(5)]

            async def все_заняты():
                return (await p.stats())["total"] == 5
            self.assertTrue(await _дождаться(все_заняты))   # пятеро заняты одновременно
            ворота["событие"].set()
            await asyncio.gather(*задачи)

            # пятеро простаивают → усушка стянет к норме
            async def стянуто():
                return (await p.stats())["total"] <= 1
            итог = await _дождаться(стянуто)
            await p.close()
            return итог
        self.assertTrue(_прогнать(сценарий()), "пятеро простаивают — усушка не стянула к норме")

    def test_dead_idle_worker_reconciled(self):
        f = FakeFactory()

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, reaper_interval=0.03)
            await p.submit("x", BIG)                   # один исполнитель ушёл в простой
            f.created[0].alive = False                 # втихую умер, пока простаивал

            async def сверено():
                return (await p.stats())["total"] == 0
            итог = await _дождаться(сверено)           # сборщик сверил и выбросил
            await p.close()
            return итог
        self.assertTrue(_прогнать(сценарий()), "уборка не сверила учёт с реальностью")

    def test_submit_after_close_errors(self):
        f = FakeFactory()

        async def сценарий():
            p = AsyncWorkerPool(worker_factory=f, reaper_interval=100)
            await p.submit("x", BIG)
            await p.close()
            return await p.submit("x", BIG)
        r = _прогнать(сценарий())
        self.assertIs(f.created[0].alive, False)       # простаивающий закрыт
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)

    def test_real_workers(self):
        async def сценарий():
            p = AsyncWorkerPool()                      # настоящая фабрика процессов
            r1 = await p.submit("2 + 3", BIG)
            r2 = await p.submit("x * y", BIG, inputs={"x": 6, "y": 7})
            await p.close()
            return r1, r2
        r1, r2 = _прогнать(сценарий())
        self.assertTrue(r1.ok and r2.ok)
        self.assertEqual((r1.value, r2.value), (5, 42))


if __name__ == "__main__":
    unittest.main()
