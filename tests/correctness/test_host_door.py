# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Дверь хоста: на асинхронном пути мимо неё не уходит ничего.

Проверяется:

  1. Счётная дверь (наследник двери по умолчанию, считающий вызовы) видит запуски процессов,
     сон, часы, ожидания с пределом и фоновые задачи на прогонах `run_async`, `analyze_async`,
     `tre.*_async`, при крахе исполнителя, при откате после неудачного запуска и в уборке пула.
  2. Сторож вызовов: на время прогона `asyncio.sleep/wait_for/ensure_future/create_task/
     Condition/create_subprocess_exec` и `time.monotonic` подменены обёртками, которые
     записывают вызов из любого модуля библиотеки, кроме `host_default`. Запись — значит,
     кто-то пошёл мимо двери.
  3. Сторож по тексту исходников: вне файлов с пометкой `# external-environment`
     (дверь по умолчанию `host_default.py`, исполнитель `pool/worker.py`, `pool/limits.py`) нет импорта `threading`,
     `subprocess`, `atexit`, `time` и обращений к `os.environ`, `os.getpid`, `sys.executable`,
     запрещённым функциям `asyncio`; помеченные файлы хостовый код загружает только лениво.
  4. Синхронный путь идёт через ту же дверь (`run_blocking`); двери без этого метода он
     отказывает внятной ошибкой.
"""

import ast
import asyncio
import os
import sys
import time
import unittest

import typhon_light
from typhon_light import host as host_mod
from typhon_light.host_default import DefaultHost
from typhon_light.pool.async_pool import AsyncWorkerPool
from tests.correctness._process_io_fake import FakeProcessIO

ЗАПАС = 1_000_000
КОРЕНЬ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ПАКЕТ = os.path.join(КОРЕНЬ, "typhon_light")


def _прогнать(корутина, предел=120):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, предел))
    finally:
        цикл.close()


class СчётнаяДверь(DefaultHost):
    """Дверь по умолчанию, которая считает каждый вызов."""

    ИМЕНА = ("spawn", "write", "read_stdout", "read_stderr", "is_alive", "kill",
             "worker_launch", "monotonic", "sleep", "wait_for", "start_background",
             "make_condition", "at_exit", "run_blocking")

    def __init__(self):
        super().__init__()
        self.calls = dict.fromkeys(self.ИМЕНА, 0)
        self.фоновые = []
        self.при_выходе = []

    async def spawn(self, command, env):
        self.calls["spawn"] += 1
        return await super().spawn(command, env)

    async def write(self, handle, data):
        self.calls["write"] += 1
        return await super().write(handle, data)

    async def read_stdout(self, handle, size):
        self.calls["read_stdout"] += 1
        return await super().read_stdout(handle, size)

    async def read_stderr(self, handle, size):
        self.calls["read_stderr"] += 1
        return await super().read_stderr(handle, size)

    def is_alive(self, handle):
        self.calls["is_alive"] += 1
        return super().is_alive(handle)

    async def kill(self, handle):
        self.calls["kill"] += 1
        return await super().kill(handle)

    def worker_launch(self, launch):
        self.calls["worker_launch"] += 1
        return super().worker_launch(launch)

    def monotonic(self):
        self.calls["monotonic"] += 1
        return super().monotonic()

    async def sleep(self, seconds):
        self.calls["sleep"] += 1
        return await super().sleep(seconds)

    async def wait_for(self, awaitable, seconds):
        self.calls["wait_for"] += 1
        return await super().wait_for(awaitable, seconds)

    def start_background(self, coroutine, name):
        self.calls["start_background"] += 1
        self.фоновые.append(name)
        return super().start_background(coroutine, name)

    def make_condition(self):
        self.calls["make_condition"] += 1
        return super().make_condition()

    def at_exit(self, function):
        self.calls["at_exit"] += 1
        self.при_выходе.append(function)        # в тесте не регистрируем по-настоящему

    def run_blocking(self, coroutine):
        self.calls["run_blocking"] += 1
        return super().run_blocking(coroutine)


class _СторожВызовов(object):
    """Подменить функции стандартной библиотеки обёртками, которые записывают вызов из модуля
    библиотеки, если это не `host_default`."""

    ЦЕЛИ = [(asyncio, "sleep"), (asyncio, "wait_for"), (asyncio, "ensure_future"),
            (asyncio, "create_task"), (asyncio, "Condition"),
            (asyncio, "create_subprocess_exec"), (time, "monotonic")]

    def __init__(self):
        self.мимо = []
        self._прежние = []

    def __enter__(self):
        for модуль, имя in self.ЦЕЛИ:
            прежняя = getattr(модуль, имя)
            self._прежние.append((модуль, имя, прежняя))
            setattr(модуль, имя, self._обёртка(модуль.__name__ + "." + имя, прежняя))
        return self

    def __exit__(self, *exc):
        for модуль, имя, прежняя in reversed(self._прежние):
            setattr(модуль, имя, прежняя)
        return False

    def _обёртка(self, полное_имя, прежняя):
        сторож = self

        def обёртка(*args, **kwargs):
            кто = sys._getframe(1).f_globals.get("__name__", "")
            if кто.startswith("typhon_light") and кто != "typhon_light.host_default":
                сторож.мимо.append("%s из %s" % (полное_имя, кто))
            return прежняя(*args, **kwargs)
        return обёртка


class _СДверью(unittest.TestCase):

    def setUp(self):
        typhon_light.api._shutdown()
        self.дверь = СчётнаяДверь()
        typhon_light.set_host(self.дверь)

    def tearDown(self):
        typhon_light.set_host(None)
        typhon_light.api._shutdown()


class ВсёЧерезДверь(_СДверью):

    def test_public_async_paths(self):
        async def сценарий():
            r1 = await typhon_light.run_async("print('hi')\n2 + 40", ЗАПАС)
            r2 = await typhon_light.analyze_async("a + b", ЗАПАС)
            r3 = await typhon_light.tre.search_async(r"\d+", "ab12")
            await typhon_light.aclose()
            return r1, r2, r3
        with _СторожВызовов() as сторож:
            r1, r2, r3 = _прогнать(сценарий())
        self.assertEqual(сторож.мимо, [], "вызовы мимо двери:\n  " + "\n  ".join(сторож.мимо))
        self.assertTrue(r1.ok)
        self.assertEqual(r1.value, 42)
        self.assertEqual(sorted(r2.free), ["a", "b"])
        self.assertEqual(r3["match"], "12")
        д = self.дверь.calls
        for имя in ("spawn", "write", "read_stdout", "read_stderr", "is_alive", "kill",
                    "worker_launch", "monotonic", "wait_for", "start_background",
                    "make_condition", "at_exit"):
            self.assertGreater(д[имя], 0, "дверь не видела %s" % имя)
        self.assertIn("typhon-light: уборка пула", self.дверь.фоновые)
        self.assertIn("typhon-light: вывод исполнителя", self.дверь.фоновые)

    def test_worker_crash(self):
        """Крах исполнителя: процесс снимается и перезапускается через дверь."""
        async def сценарий():
            r1 = await typhon_light.run_async("1", ЗАПАС)
            пул = typhon_light.api._асинхронный.pool
            for w in list(пул._free):
                await self.дверь.kill(w.handle)          # «исполнитель умер сам»
            r2 = await typhon_light.run_async("2", ЗАПАС)
            await typhon_light.aclose()
            return r1, r2
        with _СторожВызовов() as сторож:
            r1, r2 = _прогнать(сценарий())
        self.assertEqual(сторож.мимо, [])
        self.assertTrue(r1.ok and r2.ok)
        self.assertGreaterEqual(self.дверь.calls["spawn"], 2, "замена исполнителя мимо двери")

    def test_sync_path_goes_through_door(self):
        """Синхронный путь — та же асинхронная работа через `run_blocking` двери."""
        with _СторожВызовов() as сторож:
            r1 = typhon_light.run("2 + 40", ЗАПАС)
            r2 = typhon_light.analyze("a + b", ЗАПАС)
            r3 = typhon_light.tre.search(r"\d+", "ab12")
            typhon_light.api._shutdown()
        self.assertEqual(сторож.мимо, [], "вызовы мимо двери:\n  " + "\n  ".join(сторож.мимо))
        self.assertEqual(r1.value, 42)
        self.assertEqual(sorted(r2.free), ["a", "b"])
        self.assertEqual(r3["match"], "12")
        д = self.дверь.calls
        for имя in ("run_blocking", "spawn", "write", "read_stdout", "worker_launch",
                    "wait_for", "start_background", "make_condition", "at_exit"):
            self.assertGreater(д[имя], 0, "синхронный путь: дверь не видела %s" % имя)


class ПулЧерезДверь(unittest.TestCase):
    """Откат после неудачного запуска и уборка — на подделке процессов и счётной двери."""

    def test_spawn_backoff_sleeps_through_door(self):
        дверь = СчётнаяДверь()
        io = FakeProcessIO()
        io.spawn_fails = True

        async def сценарий():
            пул = AsyncWorkerPool(io=io, host=дверь, reaper_interval=3600, spawn_retries=2,
                                  spawn_backoff=0.01)
            r = await пул.submit("1", ЗАПАС)
            await пул.close()
            return r
        with _СторожВызовов() as сторож:
            r = _прогнать(сценарий())
        self.assertEqual(сторож.мимо, [])
        self.assertFalse(r.ok)
        # два отката между тремя попытками плюс первый такт уборки, которую запускает submit
        self.assertEqual(дверь.calls["sleep"], 3, "откат между попытками — не через дверь")
        self.assertGreater(дверь.calls["monotonic"], 0)

    def test_reaper_runs_through_door(self):
        дверь = СчётнаяДверь()
        io = FakeProcessIO()

        async def сценарий():
            пул = AsyncWorkerPool(io=io, host=дверь, reaper_interval=0.01)
            пул._ensure_reaper()
            for _ in range(20):
                await asyncio.sleep(0.01)
            await пул.close()
        with _СторожВызовов() as сторож:
            _прогнать(сценарий())
        self.assertEqual(сторож.мимо, [])
        self.assertEqual(дверь.фоновые, ["typhon-light: уборка пула"])
        self.assertGreater(дверь.calls["sleep"], 1, "такт уборки — не через дверь")
        self.assertGreater(дверь.calls["monotonic"], 0, "часы уборки — не через дверь")


class ПодменаЗапускаПроцессов(unittest.TestCase):
    """`set_process_io` подменяет запуск процессов на обоих путях — синхронный тоже идёт
    через подставленное."""

    def tearDown(self):
        typhon_light.set_process_io(None)
        typhon_light.api._shutdown()

    def test_sync_path_uses_substituted_process_io(self):
        дверь = СчётнаяДверь()                  # как реализация запуска: считает вызовы
        typhon_light.api._shutdown()
        typhon_light.set_process_io(дверь)
        r = typhon_light.run("1 + 1", ЗАПАС)
        self.assertEqual(r.value, 2)
        self.assertGreater(дверь.calls["spawn"], 0, "синхронный запуск мимо подставленного")
        self.assertGreater(дверь.calls["write"], 0)

    def test_default_door_keeps_sync(self):
        self.assertTrue(typhon_light.run("1 + 1", ЗАПАС).ok)


_СВОЯ_ДВЕРЬ = r'''
import asyncio, os, sys, time
sys.path.insert(0, sys.argv[1])
import typhon_light

class СвояДверь(typhon_light.HostMethods):
    """Дверь, написанная с нуля по контракту, без host_default."""
    def __init__(self):
        self.p = {}; self.n = 0; self.вызовы = set()
    async def spawn(self, command, env):
        self.вызовы.add("spawn")
        pr = await asyncio.create_subprocess_exec(*command, stdin=-1, stdout=-1, stderr=-1, env=env)
        self.n += 1; self.p[self.n] = pr; return self.n
    async def write(self, h, data):
        self.p[h].stdin.write(data); await self.p[h].stdin.drain()
    async def read_stdout(self, h, size): return await self.p[h].stdout.read(size)
    async def read_stderr(self, h, size): return await self.p[h].stderr.read(size)
    def is_alive(self, h): return h in self.p and self.p[h].returncode is None
    async def kill(self, h):
        pr = self.p.pop(h, None)
        if pr is not None and pr.returncode is None:
            pr.kill(); await pr.wait()
    def worker_launch(self, launch):
        self.вызовы.add("worker_launch")
        env = dict(os.environ); env.update(launch["env"])
        env["PYTHONPATH"] = launch["package_root"] + os.pathsep + env.get("PYTHONPATH", "")
        env[launch["parent_pid_variable"]] = str(os.getpid())
        return [sys.executable] + launch["python_args"], env
    def monotonic(self): return time.monotonic()
    async def sleep(self, s): await asyncio.sleep(s)
    async def wait_for(self, aw, s):
        self.вызовы.add("wait_for")
        try:
            return await asyncio.wait_for(aw, s)
        except asyncio.TimeoutError:
            raise TimeoutError()
    def start_background(self, coro, name): return asyncio.ensure_future(coro)
    def make_condition(self): return asyncio.Condition()
    def at_exit(self, f): self.вызовы.add("at_exit")

дверь = СвояДверь()
typhon_light.set_host(дверь)

async def main():
    r = await typhon_light.run_async("6 * 7", 1000000)
    await typhon_light.aclose()
    return r
r = asyncio.run(main())
try:
    typhon_light.run("1", 1000000)
    отказ = False
except RuntimeError:
    отказ = True
print(r.ok, r.value, sorted(дверь.вызовы), отказ,
      [m for m in ("typhon_light.host_default", "typhon_light.pool.pool", "typhon_light.pool.process")
       if m in sys.modules])
'''


class СвояДверьБезРеализацийПоУмолчанию(unittest.TestCase):
    """Дверь, написанная с нуля, работает, а реализации по умолчанию не загружаются."""

    def test_own_door_in_clean_process(self):
        import subprocess
        вывод = subprocess.run([sys.executable, "-c", _СВОЯ_ДВЕРЬ, КОРЕНЬ], capture_output=True,
                               text=True, timeout=120)
        self.assertEqual(вывод.returncode, 0, вывод.stderr[-2000:])
        self.assertEqual(вывод.stdout.strip(),
                         "True 42 ['at_exit', 'spawn', 'wait_for', 'worker_launch'] True []")


_ЧУЖОЕ_ИМЯ = r'''
import asyncio, sys
sys.path.insert(0, sys.argv[1])
from modules.typhon_light.lib import typhon_light as T
assert "typhon_light" not in sys.modules, "верхнеуровневый typhon_light в процессе хоста"
итог = [T.run("2 + 40", 10 ** 6).value, sorted(T.analyze("a + b", 10 ** 6).free),
        T.tre.search(r"\d+", "x12")["match"]]

async def асинхронно():
    r = await T.run_async("6 * 7", 10 ** 6)
    a = await T.analyze_async("q", 10 ** 6)
    await T.aclose()
    return [r.value, sorted(a.free)]
итог += asyncio.run(асинхронно())
print(итог, sorted(m for m in sys.modules if m.split(".")[0] == "typhon_light"))
'''


class ЧужоеИмяПакета(unittest.TestCase):
    """Библиотека, вложенная в чужой пакет (`modules.typhon_light.lib.typhon_light`), работает:
    внутри нет импортов по абсолютному имени, а исполнитель загружает только библиотеку —
    пакеты хозяина в процессе-исполнителе не импортируются."""

    def test_nested_package_name(self):
        import shutil
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as корень:
            lib = os.path.join(корень, "modules", "typhon_light", "lib")
            shutil.copytree(ПАКЕТ, os.path.join(lib, "typhon_light"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            # «мина»: пакет хозяина, загруженный в процессе-исполнителе, роняет его
            with open(os.path.join(корень, "modules", "__init__.py"), "w") as ф:
                ф.write("import os\nif os.environ.get('TYPHON_PARENT_PID'):\n"
                        "    raise SystemExit('пакет хозяина загружен в исполнителе')\n")
            for пустой in (os.path.join(корень, "modules", "typhon_light"), lib):
                open(os.path.join(пустой, "__init__.py"), "w").close()
            вывод = subprocess.run([sys.executable, "-I", "-c", _ЧУЖОЕ_ИМЯ, корень],
                                   capture_output=True, text=True, timeout=120)
        self.assertEqual(вывод.returncode, 0, вывод.stderr[-2000:])
        self.assertEqual(вывод.stdout.strip(), "[42, ['a', 'b'], '12', 42, ['q']] []")


class СторожПоТексту(unittest.TestCase):
    """Вне файла реализаций по умолчанию и стороны исполнителя — ни одного прямого обращения."""

    # Пометка «код внешней среды»: строка `# external-environment` в шапке файла, после SPDX.
    # Такие файлы исполняются вне процесса хозяина (исполнитель) или являются самой дверью по
    # умолчанию — им прямой доступ разрешён, и только им.
    ПОМЕЧЕННЫЕ = {os.path.join("typhon_light", "host_default.py"),
                  os.path.join("typhon_light", "pool", "worker.py"),
                  os.path.join("typhon_light", "pool", "limits.py")}

    ИМПОРТ = {"threading", "subprocess", "atexit", "time"}
    АТРИБУТЫ = {"os.environ", "os.getpid", "sys.executable", "os.getcwd", "os.path.abspath",
                "os.path.realpath", "os.path.expanduser"}
    ASYNCIO = {"sleep", "wait_for", "ensure_future", "create_task", "Condition", "Lock",
               "Event", "Semaphore", "create_subprocess_exec", "to_thread"}

    @staticmethod
    def _точечное(узел):
        """`os.path.abspath` → "os.path.abspath"; не цепочка имён — None."""
        части = []
        while isinstance(узел, ast.Attribute):
            части.append(узел.attr)
            узел = узел.value
        if not isinstance(узел, ast.Name):
            return None
        части.append(узел.id)
        return ".".join(reversed(части))

    @staticmethod
    def _помечен(путь):
        with open(путь, encoding="utf-8") as ф:
            шапка = []
            for строка in ф:
                if not строка.startswith("#"):
                    break
                шапка.append(строка.strip())
        return "# external-environment" in шапка[2:]

    def _все_файлы(self):
        for каталог, _, имена in os.walk(ПАКЕТ):
            for имя in имена:
                if имя.endswith(".py"):
                    путь = os.path.join(каталог, имя)
                    yield путь, os.path.relpath(путь, КОРЕНЬ)

    def test_marked_files_are_exactly_the_external_ones(self):
        помечены = {отн for путь, отн in self._все_файлы() if self._помечен(путь)}
        self.assertEqual(помечены, self.ПОМЕЧЕННЫЕ)

    def test_host_side_does_not_import_marked_files_eagerly(self):
        """Хостовый код импортирует помеченные файлы только внутри функций (лениво)."""
        помеченные_модули = {отн[:-3].replace(os.sep, ".") for отн in self.ПОМЕЧЕННЫЕ}
        нарушения = []
        for путь, отн in self._все_файлы():
            if отн in self.ПОМЕЧЕННЫЕ:
                continue
            модуль = отн[:-3].replace(os.sep, ".")
            пакет = модуль[:-len(".__init__")] if модуль.endswith(".__init__") else \
                модуль.rsplit(".", 1)[0]
            with open(путь, encoding="utf-8") as ф:
                дерево = ast.parse(ф.read())
            for у in дерево.body:
                цели = set()
                if isinstance(у, ast.Import):
                    цели = {а.name for а in у.names}
                elif isinstance(у, ast.ImportFrom):
                    if у.level:
                        части = пакет.split(".")
                        основа = ".".join(части[:len(части) - (у.level - 1)])
                        мод = основа + ("." + у.module if у.module else "")
                    else:
                        мод = у.module or ""
                    цели = {мод} | {мод + "." + а.name for а in у.names}
                if цели & помеченные_модули:
                    нарушения.append("%s:%d" % (отн, у.lineno))
        self.assertEqual(нарушения, [], "помеченный файл загружается при импорте: %s" % нарушения)

    def test_no_direct_access_outside_host_default(self):
        нарушения = []
        for путь, отн in self._все_файлы():
            if self._помечен(путь):
                continue
            with open(путь, encoding="utf-8") as ф:
                дерево = ast.parse(ф.read())
            for у in ast.walk(дерево):
                if isinstance(у, ast.Import):
                    for а in у.names:
                        if а.name.split(".")[0] == "typhon_light":
                            нарушения.append("%s:%d import %s — импорт по абсолютному имени"
                                             % (отн, у.lineno, а.name))
                        if а.name.split(".")[0] in self.ИМПОРТ:
                            нарушения.append("%s:%d import %s" % (отн, у.lineno, а.name))
                elif isinstance(у, ast.ImportFrom) and у.level == 0 and у.module:
                    корень = у.module.split(".")[0]
                    if корень == "typhon_light":
                        нарушения.append("%s:%d from typhon_light — импорт по абсолютному имени"
                                         % (отн, у.lineno))
                    if корень in self.ИМПОРТ:
                        нарушения.append("%s:%d from %s" % (отн, у.lineno, у.module))
                    if корень == "asyncio" and any(а.name in self.ASYNCIO for а in у.names):
                        нарушения.append("%s:%d from asyncio import …" % (отн, у.lineno))
                elif isinstance(у, ast.Attribute) and self._точечное(у):
                    имя = self._точечное(у)
                    if имя in self.АТРИБУТЫ or (имя.split(".")[0] == "asyncio"
                                               and у.attr in self.ASYNCIO):
                        нарушения.append("%s:%d %s" % (отн, у.lineno, имя))
                elif isinstance(у, ast.Attribute) and у.attr == "run_in_executor":
                    нарушения.append("%s:%d run_in_executor" % (отн, у.lineno))
        self.assertEqual(нарушения, [], "прямые обращения мимо двери:\n  " + "\n  ".join(нарушения))


if __name__ == "__main__":
    unittest.main()


class КаталогХозяинаНеВПути(unittest.TestCase):
    """Исполнитель не видит модулей из текущего каталога хозяина: без `-P` голый `-m` ставит
    этот каталог первым в путь, и `struct.py` в нём подменил бы стандартный модуль (найдено в
    TyphonHeavy)."""

    def test_python_args_drop_current_directory(self):
        описание = host_mod.describe_worker()
        self.assertEqual(описание["python_args"][:1], ["-P"])
        self.assertEqual(описание["python_args"][-2:], ["-m", описание["module"]])

    def test_planted_module_in_host_directory_is_not_loaded(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as каталог:
            with open(os.path.join(каталог, "struct.py"), "w") as f:
                f.write("raise SystemExit('ПОДМЕНА')\n")
            корень = host_mod.describe_worker()["package_root"]
            окружение = dict(os.environ)
            окружение["PYTHONPATH"] = корень
            итог = subprocess.run(
                [sys.executable, "-P", "-c",
                 "import typhon_light; print(typhon_light.run('6 * 7', 10 ** 6).value)"],
                cwd=каталог, env=окружение, capture_output=True, text=True, timeout=120)
        self.assertEqual(итог.stdout.strip(), "42", итог.stderr[-500:])
