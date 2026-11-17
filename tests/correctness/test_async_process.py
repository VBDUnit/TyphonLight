# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Уровень 2: воркер поверх подставленного интерфейса. Процессов по-прежнему нет.

Здесь проверяется протокол и обработка сбоев — то, что лежит между интерфейсом и пулом.
Настоящих процессов нет намеренно: если протокол ломается, виноват протокол, а не запуск.
Уровень 1 (сама подделка) уже проверен, поэтому ему можно доверять.

Подделка отвечает **настоящими кадрами**: она собирает ответ тем же `frame`/`message`, что и
живой воркер. Иначе проверялся бы не протокол, а согласие двух самодельных форматов.
"""

import asyncio
import unittest

from tests.correctness._process_io_fake import FakeProcessIO
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.pool import frame, message, output
from typhon_light.pool.async_process import AsyncWorkerProcess
from typhon_light.serotonin import Serotonin

ЗАПАС = 1_000_000


ОЖИДАНИЕ = 10.0       # сторож на сценарий: подделка умеет ждать вечно, тест — не должен


def _прогнать(корутина, таймаут=ОЖИДАНИЕ):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


def _кадр(serotonin_amount, body):
    from struct import Struct
    return Struct(">II").pack(serotonin_amount, len(body)) + body


def _готовность():
    from struct import Struct
    return Struct(">I").pack(frame.READY_MAGIC)


class _ОтвечающаяПодделка(FakeProcessIO):
    """Подделка, которая ведёт себя как настоящий воркер: подаёт сигнал готовности и
    отвечает на задачу настоящим кадром результата."""

    def __init__(self, значение=42, тратить=100):
        FakeProcessIO.__init__(self)
        self._значение = значение
        self._тратить = тратить
        self.полученные_задачи = []

    async def spawn(self, command, env):
        handle = await FakeProcessIO.spawn(self, command, env)
        self.push_stdout(handle, _готовность())          # воркер сразу сообщает о готовности
        return handle

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        if self.silent or not self.is_alive(handle):
            return
        # разбираем полученную задачу тем же кодом, что и настоящий воркер
        amount, size = frame._HEADER.unpack(data[:8])
        тело = data[8:8 + size]
        self.полученные_задачи.append((amount, тело))
        остаток = max(1, amount - self._тратить)
        s = Serotonin(остаток)
        ответ = message.pack_result(s, True, self._значение, None, None)
        self.перед_результатом(handle)
        self.push_stderr(handle, output.КОНЕЦ_ЗАДАЧИ)     # как настоящий воркер: конец печати
        self.push_stdout(handle, _кадр(s.remaining, ответ))

    def перед_результатом(self, handle):
        """Печать задачи — до рамки конца. Подклассы печатают здесь."""


class ШтатныйПуть(unittest.TestCase):

    def test_task_goes_and_result_comes_back(self):
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=42)
            w = await AsyncWorkerProcess.start(io=io)
            r = await w.run_task("2 + 40", ЗАПАС)
            return io, r
        io, r = _прогнать(сценарий())
        self.assertTrue(r.ok, "штатная задача не прошла")
        self.assertEqual(r.value, 42)
        self.assertEqual(io.calls["spawn"], 1)
        self.assertGreaterEqual(io.calls["write"], 1)

    def test_interface_is_actually_used(self):
        """Пункт 3 приёмки: подделка считает вызовы. Если бы библиотека звала Popen мимо
        интерфейса, счётчики остались бы нулевыми."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            await w.run_task("1", ЗАПАС)
            w.is_alive()
            await w.kill()
            return io
        io = _прогнать(сценарий())
        self.assertEqual(io.calls["spawn"], 1, "spawn не вызван — запуск идёт мимо интерфейса")
        self.assertEqual(io.calls["write"], 1, "задача не отправлена через интерфейс")
        self.assertGreater(io.calls["read_stdout"], 0, "чтение идёт мимо интерфейса")
        self.assertGreater(io.calls["is_alive"], 0)
        self.assertEqual(io.calls["kill"], 1, "убийство идёт мимо интерфейса")

    def test_worker_command_and_env_are_passed(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            await AsyncWorkerProcess.start(io=io)
            return io
        io = _прогнать(сценарий())
        команда = io.spawned_commands[0]
        self.assertIn("typhon_light.pool.worker", " ".join(команда))
        self.assertIn("TYPHON_PARENT_PID", io.spawned_envs[0],
                      "воркер не узнает номер хозяина и не умрёт, осиротев")

    def test_sent_frame_is_wellformed(self):
        """Заголовок и тело едут ОДНОЙ записью: две дали бы окно, в которое может влезть
        посторонний вывод, и приёмник склеил бы заголовок одного кадра с телом другого."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            await w.run_task("1", ЗАПАС)
            return io, w
        io, w = _прогнать(сценарий())
        записи = io.processes[w.handle]["written"]
        self.assertEqual(len(записи), 1, "кадр отправлен несколькими записями")
        amount, size = frame._HEADER.unpack(записи[0][:8])
        self.assertEqual(len(записи[0]), 8 + size, "длина в заголовке не сходится с телом")
        self.assertLessEqual(amount, ЗАПАС, "послан остаток больше исходного запаса")


class РваноеЧтение(unittest.TestCase):
    """Труба вправе вернуть меньше, чем просили, — читатель обязан добирать циклом.

    ⚠ Эту проверку пришлось добавить после проверки мутациями: мутация «короткое чтение
    принято за полное» не ловилась ничем. Причина была в подделке — она всегда отдавала
    весь кадр разом, и ситуация просто не возникала. Ошибка не в проверяемом коде, а в
    проверялке; ровно то, ради чего стенд и нужен."""

    def test_frame_is_read_in_pieces(self):
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=42)
            io.max_chunk = 3                    # труба отдаёт по три байта за раз
            w = await AsyncWorkerProcess.start(io=io)
            return io, await w.run_task("2 + 40", ЗАПАС, timeout=5)
        io, r = _прогнать(сценарий())
        self.assertTrue(r.ok, "кадр, приходящий кусками, не собрался")
        self.assertEqual(r.value, 42)
        self.assertGreater(io.calls["read_stdout"], 4,
                           "чтение шло не кусками — проверка пустая")

    def test_single_byte_chunks(self):
        """Крайний случай: труба отдаёт по одному байту."""
        async def сценарий():
            io = _ОтвечающаяПодделка(значение=7)
            io.max_chunk = 1
            w = await AsyncWorkerProcess.start(io=io)
            return await w.run_task("1", ЗАПАС, timeout=10)
        r = _прогнать(сценарий(), таймаут=20)
        self.assertTrue(r.ok, "побайтовый приём не собрал кадр")
        self.assertEqual(r.value, 7)


class СбоиОбрабатываются(unittest.TestCase):
    """Каждый сбой — воспроизводимый, по команде подделке, а не случайность."""

    def test_spawn_failure_is_reported(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            io.spawn_fails = True
            await AsyncWorkerProcess.start(io=io)
        with self.assertRaises(TyphonError) as cm:
            _прогнать(сценарий())
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)

    def test_no_ready_signal_times_out_with_clear_error(self):
        async def сценарий():
            io = FakeProcessIO()                      # молчит: сигнала готовности не будет
            await AsyncWorkerProcess.start(io=io, spawn_timeout=0.2)
        with self.assertRaises(TyphonError) as cm:
            _прогнать(сценарий())
        self.assertEqual(cm.exception.kind, ErrorKind.WORKER_CRASHED)
        # Сообщение обязано объяснять, ЧТО не так, а не просто «крах»: причина обычно в
        # сломанном импорте или нехватке памяти, и это надо сказать.
        # ⚠ Правда — в `debug`, а не в public: public видит агент, и он не должен знать
        # про процесс, воркер и учёт (эталон, п. 2). Debug живёт в объекте ошибки, которую
        # СОБИРАЕТ ХОСТ, — поэтому хосту диагностика доступна, а в кадр к агенту не едет.
        текст = cm.exception.debug.lower()
        self.assertTrue("не запустился" in текст or "готовност" in текст,
                        "debug не объясняет причину: %s" % cm.exception.debug)
        self.assertNotIn("исполнител", cm.exception.message, "устройство протекло в public")

    def test_silent_worker_times_out(self):
        """Пункт 7 приёмки: не отвечающий воркер снимается через интерфейс."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.silent = True
            r = await w.run_task("1", ЗАПАС, timeout=0.2)
            return io, r
        io, r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TIMEOUT)
        self.assertEqual(io.calls["kill"], 1, "зависший воркер не снят через интерфейс")

    def test_channel_closed_is_a_crash_not_a_hang(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.cut_after = 4                          # после готовности канал закрыт
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)

    def test_garbage_instead_of_frame(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.garbage = True
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertIn(r.error.kind, (ErrorKind.WORKER_CRASHED, ErrorKind.PROTOCOL_VIOLATION,
                                     ErrorKind.BURNOUT, ErrorKind.TIMEOUT))

    def test_half_frame_then_close_is_protocol_violation(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.half_then_close = True
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok, "оборванный кадр принят за результат")

    def test_grown_serotonin_is_rejected(self):
        """Ранний страж: остаток не может вырасти. Воркер, приславший больше, чем получил, —
        либо испорчен, либо враждебен."""
        class Растущая(_ОтвечающаяПодделка):
            async def write(self, handle, data):
                await FakeProcessIO.write(self, handle, data)
                s = Serotonin(ЗАПАС)
                тело = message.pack_result(s, True, 1, None, None)
                self.push_stdout(handle, _кадр(ЗАПАС * 2, тело))   # больше посланного

        async def сценарий():
            io = Растущая()
            w = await AsyncWorkerProcess.start(io=io)
            return io, await w.run_task("1", ЗАПАС, timeout=2)
        io, r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.PROTOCOL_VIOLATION)
        self.assertEqual(io.calls["kill"], 1, "подозрительный воркер не снят")

    def test_dead_worker_is_reported_not_hung(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.die(w.handle)
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)


class ДиагностикаДоходит(unittest.TestCase):
    """Пункт 4 приёмки: stderr доходит до вызывающего, а не теряется."""

    def test_stderr_reaches_the_caller_on_crash(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.push_stderr(w.handle, b"MemoryError in worker")
            io.cut_after = 4                          # канал закрывается — крах
            return await w.run_task("1", ЗАПАС, timeout=2)
        r = _прогнать(сценарий())
        self.assertFalse(r.ok)
        # ⚠ Правда — в `debug`, а не в public: public видит агент, и он не должен знать
        # про процесс, воркер и учёт. Debug живёт в объекте ошибки, которую
        # СОБИРАЕТ ХОСТ, — поэтому хосту диагностика доступна, а в кадр к агенту не едет.
        self.assertNotIn("MemoryError", r.error.message, "диагностика протекла в public")
        self.assertIn("MemoryError in worker", r.error.debug,
                      "диагностика воркера потерялась")

    def test_stderr_is_bounded(self):
        """Воркер в цикле падения может печатать бесконечно: неограниченное чтение
        превратило бы диагностику в новую беду."""
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.push_stderr(w.handle, b"x" * (300 * 1024))
            from typhon_light.pool import async_frame
            return await async_frame.drain_stderr(io, w.handle)
        собрано = _прогнать(сценарий())
        self.assertLessEqual(len(собрано), 64 * 1024, "чтение диагностики не ограничено")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class ОтменаПосредиЗадачи(unittest.TestCase):
    """Отмена вызывающего посреди задачи (`run_async` снят по своему таймауту).

    В трубе остаётся недочитанный кадр результата прерванной задачи. Исполнитель, вернувшийся
    в пул живым, отдал бы его СЛЕДУЮЩЕЙ задаче — невинная задача получила бы чужой
    результат. Поэтому недоведённая задача снимает исполнителя. Найдено в TyphonHeavy."""

    def test_fake_worker_is_killed_on_cancel(self):
        async def сценарий():
            io = _ОтвечающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            io.silent = True                               # ответ «ещё в пути»
            задача = asyncio.ensure_future(w.run_task("1", ЗАПАС, timeout=30))
            await asyncio.sleep(0.05)
            задача.cancel()
            отмена_дошла = False
            try:
                await задача
            except asyncio.CancelledError:
                отмена_дошла = True
            return io, w, отмена_дошла
        io, w, отмена_дошла = _прогнать(сценарий())
        self.assertTrue(отмена_дошла, "отмена вызывающего проглочена")
        self.assertFalse(w.is_alive(), "исполнитель с недочитанным кадром остался живым")
        self.assertEqual(io.calls["kill"], 1)

    def test_real_pool_next_task_gets_its_own_result(self):
        import typhon_light

        async def сценарий():
            долгая = asyncio.ensure_future(typhon_light.run_async(
                "i = 0\nwhile i < 10 ** 9:\n    i = i + 1\ni", 10 ** 9))
            await asyncio.sleep(1.0)
            долгая.cancel()
            try:
                await долгая
            except asyncio.CancelledError:
                pass
            try:
                return await typhon_light.run_async("6 * 7", 10 ** 7)
            finally:
                await typhon_light.aclose()
        r = _прогнать(сценарий(), 120)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.value, 42)


class _ПечатающаяПодделка(_ОтвечающаяПодделка):
    """Воркер, который на задачу сначала печатает (stderr, рамками вывода), а результат
    присылает чуть позже — чтобы печать заведомо успела до результата."""

    def __init__(self, кусков=3, **kw):
        _ОтвечающаяПодделка.__init__(self, **kw)
        self._кусков = кусков

    async def write(self, handle, data):
        from typhon_light.pool import output
        await FakeProcessIO.write(self, handle, data)
        for k in range(self._кусков):
            self.push_stderr(handle, output.упаковать("строка %d\n" % k))
        self.push_stderr(handle, output.КОНЕЦ_ЗАДАЧИ)
        amount, size = frame._HEADER.unpack(data[:8])
        s = Serotonin(max(1, amount - 100))
        ответ = message.pack_result(s, True, 42, None, None)
        asyncio.get_running_loop().call_later(
            0.1, self.push_stdout, handle, _кадр(s.remaining, ответ))


class _ПечатьПозжеРезультата(_ОтвечающаяПодделка):
    """Худший случай гонки: результат в stdout приходит СРАЗУ, а печать и рамка конца в
    stderr — позже. До 0.6.11 слушателя снимали, как только прочитан результат, и печать
    терялась (письмо модулей 12.11)."""

    def __init__(self, задержка=0.2, рамка=True, **kw):
        _ОтвечающаяПодделка.__init__(self, **kw)
        self._задержка = задержка
        self._рамка = рамка

    async def write(self, handle, data):
        await FakeProcessIO.write(self, handle, data)
        amount, size = frame._HEADER.unpack(data[:8])
        s = Serotonin(max(1, amount - 100))
        ответ = message.pack_result(s, True, 42, None, None)
        self.push_stdout(handle, _кадр(s.remaining, ответ))
        хвост = output.упаковать("раз\n") + output.упаковать("два\n")
        if self._рамка:
            хвост += output.КОНЕЦ_ЗАДАЧИ
        asyncio.get_running_loop().call_later(self._задержка, self.push_stderr, handle, хвост)

    async def read_stderr(self, handle, size):
        # Как настоящая труба: у живого процесса пустое чтение ЖДЁТ данных, а не означает
        # конец потока (базовая подделка отвечает пустым сразу).
        while self.is_alive(handle) and not self._state(handle)["stderr"]:
            await asyncio.sleep(0.01)
        return await _ОтвечающаяПодделка.read_stderr(self, handle, size)


class ПечатьНеТеряется(unittest.TestCase):
    """Письмо модулей 12.11: печать по ходу терялась, если результат пришёл раньше."""

    def test_fake_late_print_is_delivered_before_return(self):
        async def сценарий():
            io = _ПечатьПозжеРезультата()
            w = await AsyncWorkerProcess.start(io=io)
            полученное = []
            r = await w.run_task("1", ЗАПАС, на_вывод=полученное.append)
            return w, r, list(полученное)
        w, r, полученное = _прогнать(сценарий())
        self.assertTrue(r.ok)
        self.assertEqual(полученное, ["раз\n", "два\n"])
        self.assertTrue(w.is_alive(), "исполнитель снят, хотя рамка конца пришла")

    def test_fake_without_end_frame_kills_worker_after_deadline(self):
        # Рамки нет — результат всё равно отдаётся, но исполнитель снимается: иначе
        # недочитанная печать досталась бы следующей задаче.
        async def сценарий():
            io = _ПечатьПозжеРезультата(рамка=False)
            w = await AsyncWorkerProcess.start(io=io)
            r = await w.run_task("1", ЗАПАС, timeout=1)
            return w, r
        w, r = _прогнать(сценарий())
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)
        self.assertFalse(w.is_alive())

    def test_real_worker_with_slow_stderr_door(self):
        """Настоящий исполнитель за дверью, у которой stderr приходит с опозданием, — так
        ведёт себя дверь хозяина под нагрузкой. Без дочитывания до рамки печать терялась
        здесь в каждом прогоне."""
        from typhon_light.pool import process_io

        class МедленныйStderr(object):
            def __init__(self, база):
                self._база = база

            def __getattr__(self, имя):
                return getattr(self._база, имя)

            async def read_stderr(self, handle, size):
                await asyncio.sleep(0.05)
                return await self._база.read_stderr(handle, size)

        async def сценарий():
            w = await AsyncWorkerProcess.start(io=МедленныйStderr(process_io.get_process_io()))
            try:
                итоги = []
                for k in range(5):
                    полученное = []
                    r = await w.run_task("print('раз', %d)\nprint('два', %d)\n'готово'" % (k, k),
                                         10 ** 7, на_вывод=полученное.append)
                    итоги.append((k, r, list(полученное)))
                return итоги, w.is_alive()
            finally:
                await w.kill()
        итоги, жив = _прогнать(сценарий(), 120)
        for k, r, полученное in итоги:
            self.assertTrue(r.ok, r.error)
            self.assertEqual("".join(полученное), "раз %d\nдва %d\n" % (k, k),
                             "прогон %d: печать потерялась или досталась другой задаче" % k)
        self.assertTrue(жив)

    def test_real_pool_under_load_every_run_gets_all_output(self):
        import typhon_light
        ПРОГОНОВ = 24

        async def один(k):
            полученное = []
            r = await typhon_light.run_async(
                "print('раз', %d)\nprint('два', %d)\n'готово'" % (k, k), 10 ** 7,
                on_output=полученное.append)
            return k, r, list(полученное)       # снимок в момент возврата

        async def нагрузка(стоп):
            # Занятый цикл хозяина — как под нагрузкой у модулей: обе трубы успевают
            # наполниться, пока цикл стоит, и порядок пробуждения решает случай.
            import time
            while not стоп.is_set():
                time.sleep(0.003)
                await asyncio.sleep(0)

        async def сценарий():
            стоп = asyncio.Event()
            фон = asyncio.ensure_future(нагрузка(стоп))
            try:
                return await asyncio.gather(*(один(k) for k in range(ПРОГОНОВ)))
            finally:
                стоп.set()
                await фон
                await typhon_light.aclose()
        итоги = _прогнать(сценарий(), 240)
        for k, r, полученное in итоги:
            self.assertTrue(r.ok, r.error)
            self.assertEqual(r.value, "готово")
            self.assertEqual("".join(полученное), "раз %d\nдва %d\n" % (k, k),
                             "прогон %d: печать не дошла до обработчика к возврату" % k)
            self.assertEqual("".join(полученное), "".join(r.output))


class ОшибкаОбработчикаВывода(unittest.TestCase):
    """ТЗ №5, п. 1: исключение `on_output` не глотается. Первое запоминается, обработчик
    больше не зовётся, исключение поднимается, когда задача доведена; исполнитель цел."""

    def test_fake_handler_error_surfaces_once(self):
        вызовы = []

        def обработчик(текст):
            вызовы.append(текст)
            raise RuntimeError("баг обработчика хоста")

        async def сценарий():
            io = _ПечатающаяПодделка()
            w = await AsyncWorkerProcess.start(io=io)
            try:
                await w.run_task("1", ЗАПАС, на_вывод=обработчик)
            except RuntimeError as e:
                return w, e
            return w, None
        w, ошибка = _прогнать(сценарий())
        self.assertIsNotNone(ошибка, "исключение обработчика проглочено")
        self.assertEqual(str(ошибка), "баг обработчика хоста")
        self.assertEqual(len(вызовы), 1, "обработчик звали после первой ошибки")
        self.assertTrue(w.is_alive(), "исполнитель снят из-за ошибки хоста")

    def test_real_pool_raises_and_stays_usable(self):
        import typhon_light

        def обработчик(текст):
            raise ValueError("сломанный обработчик")

        async def сценарий():
            try:
                try:
                    await typhon_light.run_async(
                        "print('a')\ni = 0\nwhile i < 20000:\n    i = i + 1\nprint('b')\ni",
                        10 ** 8, on_output=обработчик)
                except ValueError as e:
                    ошибка = e
                else:
                    ошибка = None
                следующая = await typhon_light.run_async("6 * 7", 10 ** 7)
                return ошибка, следующая
            finally:
                await typhon_light.aclose()
        ошибка, следующая = _прогнать(сценарий(), 120)
        self.assertIsInstance(ошибка, ValueError)
        self.assertTrue(следующая.ok, следующая.error)
        self.assertEqual(следующая.value, 42)


class _ЛомающаясяДверь(_ПечатающаяПодделка):
    """Дверь, у которой чтение потока ошибок падает, пока процесс жив."""

    async def read_stderr(self, handle, size):
        self.calls["read_stderr"] += 1
        if self.is_alive(handle):
            raise OSError("дверь сломалась")
        return b""


class ОшибкаЧтенияДвери(unittest.TestCase):
    """ТЗ №5, п. 2: исключение `read_stderr` двери у ЖИВОГО процесса поднимается; у снятого —
    штатный конец потока."""

    def test_alive_process_read_error_surfaces(self):
        async def сценарий():
            io = _ЛомающаясяДверь(кусков=0)
            w = await AsyncWorkerProcess.start(io=io)
            try:
                await w.run_task("1", ЗАПАС)
            except OSError as e:
                return e
            return None
        ошибка = _прогнать(сценарий())
        self.assertIsNotNone(ошибка, "ошибка двери проглочена")
        self.assertEqual(str(ошибка), "дверь сломалась")

    def test_dead_process_read_error_is_end_of_stream(self):
        class _УмираетПриЗадаче(_ЛомающаясяДверь):
            async def write(self, handle, data):
                await FakeProcessIO.write(self, handle, data)
                await self.kill(handle)                      # исполнитель умер посреди задачи

            async def read_stderr(self, handle, size):
                raise OSError("труба закрыта")

        async def сценарий():
            io = _УмираетПриЗадаче(кусков=0)
            w = await AsyncWorkerProcess.start(io=io)
            return io, await w.run_task("1", ЗАПАС, timeout=2)
        io, r = _прогнать(сценарий())
        self.assertFalse(r.ok)                               # обычный исход, не исключение
        self.assertEqual(r.error.kind, ErrorKind.WORKER_CRASHED)
