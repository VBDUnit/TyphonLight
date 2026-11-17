# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Проверка самой подделки интерфейса запуска.

ТЗ, п. 6: «Каждая подделка сама покрыта тестами. Иначе вы будете искать ошибку в проверяемом
коде, а она в проверялке.»

Это уровень 1 испытаний: процессов нет вовсе, «труба» — очередь в памяти. Здесь проверяется
не библиотека, а инструмент, которым её будут проверять: считает ли он вызовы, ломается ли
по команде, и ломается ли ИМЕННО так, как обещает.
"""

import asyncio
import unittest

from tests.correctness._process_io_fake import FakeProcessIO


ОЖИДАНИЕ = 2.0        # сторож на каждый сценарий: зависший тест хуже упавшего


def _прогнать(корутина, таймаут=ОЖИДАНИЕ):
    """Прогнать корутину в своём цикле и ЗАКРЫТЬ его.

    Каждый сценарий под сторожем: подделка теперь ЖДЁТ на пустой трубе (как настоящая), и
    ошибка в тесте означала бы вечное ожидание, а не падение.

    Без закрытия Python сыплет ResourceWarning про незакрытый цикл, и этот шум маскирует
    настоящие предупреждения — а в заходе про процессы и трубы предупреждения читать надо."""
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


class ПодделкаВедётСебяКакИнтерфейс(unittest.TestCase):

    def test_spawn_returns_distinct_handles(self):
        async def сценарий():
            io = FakeProcessIO()
            a = await io.spawn(["x"], {})
            b = await io.spawn(["y"], {})
            return io, a, b
        io, a, b = _прогнать(сценарий())
        self.assertNotEqual(a, b, "подделка выдала одинаковые дескрипторы")
        self.assertEqual(io.calls["spawn"], 2)
        self.assertEqual(io.spawned_commands, [["x"], ["y"]])

    def test_write_then_read_round_trip(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"echo:" + d)
            h = await io.spawn(["x"], {})
            await io.write(h, "привет".encode("utf-8"))
            return io, h, await io.read_stdout(h, 4096)
        io, h, прочитано = _прогнать(сценарий())
        self.assertEqual(прочитано, b"echo:" + "привет".encode("utf-8"))
        self.assertEqual(io.written(h), "привет".encode("utf-8"))

    def test_read_returns_at_most_size(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            io.push_stdout(h, b"0123456789")
            первый = await io.read_stdout(h, 4)
            второй = await io.read_stdout(h, 100)
            return первый, второй
        первый, второй = _прогнать(сценарий())
        self.assertEqual(первый, b"0123")
        self.assertEqual(второй, b"456789")

    def test_stdout_and_stderr_are_separate(self):
        """Смешать их — испортить протокол мусором и потерять диагностику в кадрах."""
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            io.push_stdout(h, "кадр".encode("utf-8"))
            io.push_stderr(h, "упало".encode("utf-8"))
            return await io.read_stdout(h, 100), await io.read_stderr(h, 100)
        из_stdout, из_stderr = _прогнать(сценарий())
        self.assertEqual(из_stdout, "кадр".encode("utf-8"))
        self.assertEqual(из_stderr, "упало".encode("utf-8"))

    def test_is_alive_and_kill(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            до = io.is_alive(h)
            await io.kill(h)
            return io, до, io.is_alive(h)
        io, до, после = _прогнать(сценарий())
        self.assertTrue(до)
        self.assertFalse(после)
        self.assertEqual(io.calls["kill"], 1)

    def test_counts_every_call(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            await io.write(h, b"a")
            io.push_stdout(h, b"data")                 # иначе чтение ждало бы, и справедливо
            await io.read_stdout(h, 10)
            await io.read_stderr(h, 10)
            io.is_alive(h)
            await io.kill(h)
            return io
        io = _прогнать(сценарий())
        self.assertEqual(io.calls, {"spawn": 1, "write": 1, "read_stdout": 1,
                                    "read_stderr": 1, "is_alive": 1, "kill": 1})

    def test_unknown_handle_raises(self):
        io = FakeProcessIO()
        with self.assertRaises(KeyError):
            io.written(12345)


class ПодделкаЛомаетсяПоКоманде(unittest.TestCase):
    """Каждый вид сбоя обязан быть воспроизводимым — иначе тесты станут плавающими."""

    def test_spawn_fails_on_demand(self):
        async def сценарий():
            io = FakeProcessIO()
            io.spawn_fails = True
            await io.spawn(["x"], {})
        with self.assertRaises(OSError):
            _прогнать(сценарий())

    def test_cut_after_n_bytes(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            io.push_stdout(h, b"0123456789")
            io.cut_after = 4
            первый = await io.read_stdout(h, 100)
            второй = await io.read_stdout(h, 100)
            return первый, второй
        первый, второй = _прогнать(сценарий())
        self.assertEqual(первый, b"0123", "оборвано не на четвёртом байте")
        self.assertEqual(второй, b"", "после обрыва канал обязан быть закрыт")

    def test_garbage_instead_of_frame(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"normal frame")
            io.garbage = True
            h = await io.spawn(["x"], {})
            await io.write(h, "запрос".encode("utf-8"))
            return await io.read_stdout(h, 100)
        прочитано = _прогнать(сценарий())
        self.assertNotIn(b"\xd0", прочитано[:1])
        self.assertTrue(прочитано.startswith(b"\xff\xfe\xfd\xfc"))

    def test_silent_never_answers(self):
        """Молчащий ЖИВОЙ процесс заставляет чтение ждать — как настоящая труба.

        Это не то же самое, что закрытый канал: закрытие означает крах воркера, молчание —
        зависание, и реакции на них разные (WORKER_CRASHED против TIMEOUT). Проверяем
        именно ожидание: чтение обязано НЕ вернуться."""
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"answer")
            io.silent = True
            h = await io.spawn(["x"], {})
            await io.write(h, "запрос".encode("utf-8"))
            return await io.read_stdout(h, 100)
        with self.assertRaises(asyncio.TimeoutError):
            _прогнать(сценарий(), таймаут=0.2)

    def test_dead_and_empty_means_closed(self):
        """А вот мёртвый процесс с пустой трубой — это именно закрытие."""
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            io.die(h)
            return await io.read_stdout(h, 100)
        self.assertEqual(_прогнать(сценарий()), b"")

    def test_duplicate_answers_twice(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"answer")
            io.duplicate = True
            h = await io.spawn(["x"], {})
            await io.write(h, "запрос".encode("utf-8"))
            return await io.read_stdout(h, 100)
        self.assertEqual(_прогнать(сценарий()), b"answeranswer")

    def test_half_then_close(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"12345678")
            io.half_then_close = True
            h = await io.spawn(["x"], {})
            await io.write(h, "запрос".encode("utf-8"))
            return await io.read_stdout(h, 100)
        прочитано = _прогнать(сценарий())
        self.assertEqual(прочитано, b"1234", "должна прийти ровно половина")

    def test_wrong_length_in_header(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: bytes(range(16)))
            io.wrong_length = True
            h = await io.spawn(["x"], {})
            await io.write(h, "запрос".encode("utf-8"))
            return await io.read_stdout(h, 100)
        прочитано = _прогнать(сценарий())
        self.assertEqual(прочитано[4:8], b"\xff\xff\xff\x00", "поле длины не испорчено")
        self.assertEqual(прочитано[:4], bytes(range(4)), "испорчено больше, чем поле длины")

    def test_die_after_writes(self):
        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"answer")
            io.die_after_writes = 2
            h = await io.spawn(["x"], {})
            await io.write(h, "первая".encode("utf-8"))
            жив_после_первой = io.is_alive(h)
            await io.write(h, "вторая".encode("utf-8"))
            return жив_после_первой, io.is_alive(h)
        после_первой, после_второй = _прогнать(сценарий())
        self.assertTrue(после_первой)
        self.assertFalse(после_второй, "процесс обязан умереть на второй записи")

    def test_delay_actually_waits(self):
        import time

        async def сценарий():
            io = FakeProcessIO(responder=lambda h, d: b"answer")
            io.delay = 0.05
            h = await io.spawn(["x"], {})
            начало = time.monotonic()
            await io.write(h, "запрос".encode("utf-8"))
            return time.monotonic() - начало
        прошло = _прогнать(сценарий())
        self.assertGreaterEqual(прошло, 0.04, "задержка не сработала")

    def test_die_from_outside(self):
        async def сценарий():
            io = FakeProcessIO()
            h = await io.spawn(["x"], {})
            io.die(h)
            return io.is_alive(h)
        self.assertFalse(_прогнать(сценарий()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
