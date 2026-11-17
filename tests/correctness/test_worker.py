# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты слоя 8: процесс-исполнитель (typhon_light.pool.worker).

Гоняем настоящий подпроцесс `python -m typhon_light.pool.worker`, общаемся с ним кадрами: успешный запуск,
входные данные, ошибка гостя, повторное использование одним исполнителем, выход по закрытию входа.
Плюс — функция проверки живости родителя."""

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.serotonin import Serotonin
from typhon_light.errors import ErrorKind
from typhon_light.pool import frame, message, worker

BIG = 50_000_000


class _Worker:
    """Запущенный процесс-исполнитель, с которым общаемся кадрами."""

    def __init__(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = ROOT
        env["TYPHON_PARENT_PID"] = str(os.getpid())
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "typhon_light.pool.worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, cwd=ROOT)
        frame.read_ready(self.proc.stdout)        # дожидаемся сигнала готовности

    def send_task(self, source, inputs=None, budget=BIG):
        s = Serotonin(budget)
        body = message.pack_task(s, source, inputs)        # хозяин упаковал, потратил
        frame.write_frame(self.proc.stdin, s.remaining, body)

    def recv_result(self):
        amount, size = frame.read_header(self.proc.stdout)
        body = frame.read_body(self.proc.stdout, size)
        # Кадр результата расширен до ПЯТЁРКИ: пятое поле — вывод скрипта.
        # Он едет вместе с результатом, хотя по ходу работы уже ушёл потоком через stderr.
        ok, value, error, _input_reads, _output = message.unpack_result(Serotonin(BIG), body)
        return amount, ok, value, error

    def close_and_wait(self, timeout=10):
        self.proc.stdin.close()
        code = self.proc.wait(timeout=timeout)
        self._close_streams()
        return code

    def kill(self):
        try:
            self.proc.kill()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass
        self._close_streams()

    def _close_streams(self):
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except Exception:
                pass


class TestWorkerHappyPath(unittest.TestCase):
    def test_simple_expression(self):
        w = _Worker()
        try:
            w.send_task("2 + 3")
            amount, ok, value, error = w.recv_result()
            self.assertTrue(ok)
            self.assertEqual(value, 5)
            self.assertIsNone(error)
            self.assertLess(amount, BIG)              # серотонин потрачен
        finally:
            w.kill()

    def test_with_inputs(self):
        w = _Worker()
        try:
            w.send_task("x + y", inputs={"x": 10, "y": 32})
            _, ok, value, error = w.recv_result()
            self.assertTrue(ok)
            self.assertEqual(value, 42)
        finally:
            w.kill()

    def test_container_result_with_topology(self):
        w = _Worker()
        try:
            # программа строит список с общим вложенным списком
            w.send_task("a = [1, 2]\n[a, a]")
            _, ok, value, error = w.recv_result()
            self.assertTrue(ok)
            self.assertEqual(value, [[1, 2], [1, 2]])
            self.assertIs(value[0], value[1])         # общая ссылка пережила процесс
        finally:
            w.kill()

    def test_guest_error(self):
        w = _Worker()
        try:
            w.send_task("undefined_name")
            _, ok, value, error = w.recv_result()
            self.assertFalse(ok)
            self.assertIsNotNone(error)
            self.assertEqual(error.kind, ErrorKind.NAME)
        finally:
            w.kill()

    def test_reuse_for_several_tasks(self):
        w = _Worker()
        try:
            for src, expected in (("1 + 1", 2), ("10 * 10", 100), ("'a' + 'b'", "ab")):
                w.send_task(src)
                _, ok, value, error = w.recv_result()
                self.assertTrue(ok)
                self.assertEqual(value, expected)
        finally:
            w.kill()


class TestWorkerLifecycle(unittest.TestCase):
    def test_exits_on_input_close(self):
        w = _Worker()
        try:
            w.send_task("1 + 1")
            w.recv_result()
            code = w.close_and_wait()             # вход закрыли → исполнитель должен выйти
            self.assertEqual(code, 0)
        finally:
            w.kill()


class TestParentAlive(unittest.TestCase):
    def test_self_alive(self):
        self.assertTrue(worker.parent_alive(os.getpid()))

    def test_dead_pid(self):
        # запускаем тривиальный процесс, дожидаемся смерти, проверяем что считается мёртвым
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(worker.parent_alive(p.pid))


if __name__ == "__main__":
    unittest.main()
