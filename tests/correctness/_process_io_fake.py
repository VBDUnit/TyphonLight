# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Подделка интерфейса запуска процессов: труба — очередь в памяти, сбои — по команде.

## Зачем

Нельзя проверять «а что если труба порвётся», ломая настоящую трубу: воспроизвести не
выйдет, и тест станет плавающим. Нужна подделка, которая ломается **по команде**, — тогда
каждый сценарий сбоя становится воспроизводимым тестом, а не случайностью.

Второе назначение — **отрезать уровень**. Проверяя протокол, не хочется зависеть от того,
запускаются ли процессы: здесь процессов нет вовсе, «труба» — это `bytearray` в памяти.

## Что умеет ломать

    не запуститься                    spawn_fails
    оборвать после N байт             cut_after
    вернуть мусор вместо кадра        garbage
    не ответить вовсе                 silent
    ответить ДВАЖДЫ на один запрос    duplicate
    вернуть кадр неверной длины       wrong_length
    вернуть половину кадра и закрыть  half_then_close
    задержать ответ                   delay
    умереть посреди работы            die_after_writes

## Что считает

Число вызовов каждого метода — чтобы проверять не только результат, но и то, что библиотека
обратилась к интерфейсу столько раз, сколько ожидается.

⚠ **Подделка сама покрыта тестами** (`test_process_io_fake.py`). Иначе ошибку будешь искать
в проверяемом коде, а она в проверялке.
"""

import asyncio


class FakeProcessIO(object):
    """Подделка интерфейса запуска. Процессов нет, трубы — очереди в памяти."""

    def __init__(self, responder=None):
        """`responder(handle, data) -> bytes | None` — что «воркер» отвечает на запись.

        `None` означает «ответа нет»: так проверяется зависание. По умолчанию воркер молчит
        — отвечающая подделка собирается тестом под свой протокол."""
        self._responder = responder
        self._next = 0
        self.processes = {}                 # handle -> состояние

        # счётчики вызовов — часть контракта подделки, по ним проверяют обращения
        self.calls = {"spawn": 0, "write": 0, "read_stdout": 0,
                      "read_stderr": 0, "is_alive": 0, "kill": 0}
        # что и когда сломать
        self.spawn_fails = False            # spawn бросает исключение
        self.cut_after = None               # оборвать stdout после N байт
        self.garbage = False                # вместо ответа — мусор
        self.silent = False                 # не отвечать вовсе
        self.duplicate = False              # ответить дважды на один запрос
        self.wrong_length = False           # в заголовке кадра — неверная длина
        self.half_then_close = False        # половина кадра, потом закрыть
        self.delay = 0.0                    # задержать ответ на T секунд
        self.die_after_writes = None        # умереть после N записей

        self.max_chunk = None               # отдавать не больше N байт за чтение
        self.answer_delay = 0.0             # насколько «воркер» думает над ответом

        self.spawned_commands = []          # с какими командами звали spawn
        self.spawned_envs = []

    # ───────────────────────── контракт ─────────────────────────

    async def spawn(self, command, env):
        self.calls["spawn"] += 1
        self.spawned_commands.append(list(command))
        self.spawned_envs.append(dict(env or {}))
        if self.spawn_fails:
            raise OSError("подделка: запуск запрещён (spawn_fails)")
        handle = self._next
        self._next += 1
        self.processes[handle] = {
            "alive": True,
            "stdout": bytearray(),
            "stderr": bytearray(),
            "written": [],
            "sent_bytes": 0,
        }
        return handle

    async def write(self, handle, data):
        self.calls["write"] += 1
        state = self._state(handle)
        state["written"].append(bytes(data))
        if self.die_after_writes is not None and len(state["written"]) >= self.die_after_writes:
            state["alive"] = False
            return
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.silent:
            return
        ответ = self._responder(handle, bytes(data)) if self._responder else None
        if ответ is None:
            return
        self._enqueue(state, ответ)
        if self.duplicate:
            # тот же ответ второй раз: проверка, что протокол не принимает лишний кадр
            # за ответ на следующий запрос
            self._enqueue(state, ответ)

    async def read_stdout(self, handle, size):
        """Прочитать из «трубы». Пусто и процесс ЖИВ — ЖДЁМ, как настоящая труба.

        ⚠ Это главное место, где подделка обязана вести себя как то, что она подделывает.
        Первая версия на пустоту сразу возвращала b"" — то есть «канал закрыт». Разница
        принципиальная: закрытый канал означает крах воркера, а молчание живого воркера
        означает зависание, и реакции на них РАЗНЫЕ (WORKER_CRASHED против TIMEOUT).

        Из-за этого тест «молчащий воркер снимается по сторожу» получал worker_crashed
        вместо timeout — и это была ошибка ПОДДЕЛКИ, а не проверяемого кода. Ровно тот
        случай, ради которого ТЗ требует покрывать подделку тестами: ошибку искали бы в
        протоколе, а она в проверялке.

        Ждём мелкими шагами, а не через событие: вызывающий ограничивает ожидание снаружи
        через `asyncio.wait_for`, и ему нужна возможность нас отменить."""
        self.calls["read_stdout"] += 1
        state = self._state(handle)
        while True:
            if self.cut_after is not None and state["sent_bytes"] >= self.cut_after:
                return b""                       # канал «закрыт» по команде
            if state["stdout"]:
                break
            if not state["alive"]:
                return b""                       # процесс умер — канал действительно закрыт
            await asyncio.sleep(0.005)           # живой, но молчит: ждём, как настоящая труба
        # РВАНОЕ ЧТЕНИЕ: настоящая труба вправе вернуть меньше, чем просили, и читатель
        # обязан добирать циклом. Без этого мутация «короткое чтение принято за полное» не
        # ловилась: подделка всегда отдавала всё разом, и ситуация просто не возникала.
        доступно = size if self.max_chunk is None else min(size, self.max_chunk)
        кусок = bytes(state["stdout"][:доступно])
        del state["stdout"][:len(кусок)]
        if self.cut_after is not None:
            осталось = self.cut_after - state["sent_bytes"]
            if len(кусок) > осталось:
                кусок = кусок[:осталось]
        state["sent_bytes"] += len(кусок)
        return кусок

    async def read_stderr(self, handle, size):
        self.calls["read_stderr"] += 1
        state = self._state(handle)
        кусок = bytes(state["stderr"][:size])
        del state["stderr"][:len(кусок)]
        return кусок

    def is_alive(self, handle):
        self.calls["is_alive"] += 1
        state = self.processes.get(handle)
        return state is not None and state["alive"]

    async def kill(self, handle):
        self.calls["kill"] += 1
        state = self.processes.get(handle)
        if state is not None:
            state["alive"] = False
            state["stdout"] = bytearray()

    # ───────────────────────── управление подделкой ─────────────────────────

    def push_stdout(self, handle, data):
        """Положить байты в «трубу» — то, что библиотека прочтёт как ответ."""
        self._enqueue(self._state(handle), data)

    def push_stderr(self, handle, data):
        """Положить байты в диагностический поток."""
        self._state(handle)["stderr"].extend(data)

    def written(self, handle):
        """Всё, что библиотека записала процессу."""
        return b"".join(self._state(handle)["written"])

    async def _подумать(self):
        """Пауза перед ответом. Нужна, чтобы задачи РЕАЛЬНО шли одновременно.

        Без неё подделка отвечает синхронно внутри `write`, и сколько задач ни запусти,
        они выполняются строго по очереди: пулу хватает одного воркера. Потолок и
        освобождение мест при этом непроверяемы — мутации не ловились."""
        if self.answer_delay:
            await asyncio.sleep(self.answer_delay)

    def die(self, handle):
        """Убить «процесс» извне — имитация краха посреди работы."""
        state = self.processes.get(handle)
        if state is not None:
            state["alive"] = False

    def _enqueue(self, state, data):
        if self.garbage:
            data = b"\xff\xfe\xfd\xfc" * 4          # заведомо не кадр
        elif self.wrong_length and len(data) >= 8:
            # портим поле длины в заголовке, оставляя тело как есть
            испорчено = bytearray(data)
            испорчено[4:8] = (0xFFFFFF).to_bytes(3, "big") + bytes([0])
            data = bytes(испорчено)
        elif self.half_then_close:
            data = data[:max(1, len(data) // 2)]
        state["stdout"].extend(data)

    def _state(self, handle):
        state = self.processes.get(handle)
        if state is None:
            raise KeyError("подделка: неизвестный дескриптор %r" % (handle,))
        return state
