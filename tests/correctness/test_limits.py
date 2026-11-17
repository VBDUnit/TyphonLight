# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Потолок памяти на воркер (typhon_light.pool.limits + config).

Эффект-тесты (реальное выставление лимита и убийство процесса) гоняются в ПОДПРОЦЕССАХ, чтобы не
прибить сам тест-раннер. Логика порога/измерения/конфига — в текущем процессе (она безопасна).

Жёсткая стена RLIMIT_AS проверяется реально на Linux. Мягкий монитор — на Unix. Windows Job Object
здесь не проверяется (нет винды) — проверяется архитектором на его машине.
"""

import os
import subprocess
import sys
import textwrap
import unittest

import typhon_light
from typhon_light import config
from typhon_light.pool import limits

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(typhon_light.__file__)))
IS_LINUX = sys.platform.startswith("linux")
IS_UNIX = sys.platform in ("linux", "darwin") or sys.platform.startswith("linux")


def _run_child(body, timeout=15):
    """Прогнать кусок кода в свежем интерпретаторе с доступом к typhon_light. Вернуть CompletedProcess."""
    code = "import sys\nsys.path.insert(0, %r)\n" % ROOT + textwrap.dedent(body)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=timeout)


class TestMemoryConfig(unittest.TestCase):

    def test_defaults_in_mb(self):
        self.assertEqual(config.memory_cap_mb(), 2048)
        self.assertEqual(config.memory_hard_cap_mb(), 3072)          # 2048 + 1024

    def test_hard_is_cap_plus_headroom(self):
        self.assertEqual(config.memory_hard_cap_mb(),
                         config.MEMORY_CAP_MB + config.MEMORY_HARD_HEADROOM_MB)

    def test_interval_is_per_os(self):
        self.assertEqual(config.MEMORY_CHECK_INTERVAL_SEC["darwin"], 3.0)
        self.assertEqual(config.MEMORY_CHECK_INTERVAL_SEC["linux"], 5.0)
        self.assertIsInstance(config.memory_check_interval_sec(sys.platform), float)
        self.assertEqual(config.memory_check_interval_sec("plan9"), 5.0)

    def test_disabled_when_zero(self):
        saved = config.MEMORY_CAP_MB
        try:
            config.MEMORY_CAP_MB = 0
            self.assertIsNone(config.memory_cap_mb())
            self.assertIsNone(config.memory_hard_cap_mb())
        finally:
            config.MEMORY_CAP_MB = saved


class TestMeasurement(unittest.TestCase):

    def test_over_cap_predicate(self):
        self.assertTrue(limits.over_cap(2049, 2048))
        self.assertFalse(limits.over_cap(2048, 2048))
        self.assertFalse(limits.over_cap(10, 2048))

    @unittest.skipUnless(IS_UNIX, "getrusage только на Unix")
    def test_rss_mb_plausible_and_unit_correct(self):
        # выделим ~120 МБ и убедимся, что прирост ~120 МБ (а не ~120*1024 — это поймало бы путаницу КБ/МБ)
        before = limits.rss_mb()
        blob = bytearray(120 * 1024 * 1024)
        blob[::4096] = b"\x01" * (len(blob) // 4096)
        after = limits.rss_mb()
        delta = after - before
        self.assertGreater(delta, 90)        # выросло примерно на 120, не на 0
        self.assertLess(delta, 300)          # и НЕ на 120*1024 (тогда было бы десятки тысяч)
        del blob


@unittest.skipUnless(IS_LINUX, "RLIMIT_AS реально режет на Linux")
class TestHardCapLinux(unittest.TestCase):

    def test_apply_sets_rlimit(self):
        r = _run_child("""
            import resource
            from typhon_light.pool import limits
            limits.apply_hard_cap_linux(3072)
            soft, _ = resource.getrlimit(resource.RLIMIT_AS)
            print(soft // (1024 * 1024))
        """)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "3072")

    def test_hard_cap_blocks_over_allocation(self):
        r = _run_child("""
            from typhon_light.pool import limits
            limits.apply_hard_cap_linux(256)          # 256 МБ
            try:
                x = bytearray(512 * 1024 * 1024)      # 512 МБ > лимита
                x[::4096] = b"\\x01" * (len(x) // 4096)
                print("ALLOC_OK")
            except MemoryError:
                print("KILLED_BY_LIMIT")
        """)
        # либо чистый MemoryError, либо процесс прибит ОС
        self.assertTrue("KILLED_BY_LIMIT" in r.stdout or r.returncode != 0,
                        "ожидали отказ аллокации; stdout=%r rc=%s" % (r.stdout, r.returncode))
        self.assertNotIn("ALLOC_OK", r.stdout)

    def test_install_in_worker_applies_on_linux(self):
        # с дефолтным капом install_in_worker ставит RLIMIT_AS = 3072 и заводит монитор-поток
        r = _run_child("""
            import resource, threading
            from typhon_light.pool import limits
            limits.install_in_worker()
            soft, _ = resource.getrlimit(resource.RLIMIT_AS)
            names = [t.name for t in threading.enumerate()]
            print(soft // (1024 * 1024), "typhon_light-mem-monitor" in names)
        """)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "3072 True")

    def test_install_disabled_does_nothing(self):
        r = _run_child("""
            import resource, threading
            from typhon_light import config
            from typhon_light.pool import limits
            config.MEMORY_CAP_MB = 0                  # выключено
            limits.install_in_worker()
            soft, _ = resource.getrlimit(resource.RLIMIT_AS)
            names = [t.name for t in threading.enumerate()]
            print(soft, "typhon_light-mem-monitor" in names)
        """)
        self.assertEqual(r.returncode, 0, r.stderr)
        # лимит не тронут (RLIM_INFINITY = -1), монитор не заведён
        self.assertEqual(r.stdout.strip(), "-1 False")


@unittest.skipUnless(IS_UNIX, "мягкий монитор на getrusage — Unix")
class TestSoftMonitor(unittest.TestCase):

    def test_monitor_kills_over_cap(self):
        # кап 150 МБ, опрос 0.3 c; держим 300 МБ и спим — монитор обязан прибить раньше
        r = _run_child("""
            import time
            from typhon_light.pool import limits
            limits.start_soft_monitor(150, 0.3)
            blob = bytearray(300 * 1024 * 1024)
            blob[::4096] = b"\\x01" * (len(blob) // 4096)
            time.sleep(6)
            print("SURVIVED")
        """, timeout=15)
        self.assertNotIn("SURVIVED", r.stdout)            # не должен дожить
        self.assertEqual(r.returncode, 137)               # os._exit(137) от монитора

    def test_monitor_lets_small_live(self):
        # под капом — монитор не трогает
        r = _run_child("""
            import time
            from typhon_light.pool import limits
            limits.start_soft_monitor(1024, 0.3)          # кап 1 ГБ
            blob = bytearray(50 * 1024 * 1024)            # 50 МБ
            blob[::4096] = b"\\x01" * (len(blob) // 4096)
            time.sleep(1.5)
            print("SURVIVED")
        """, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SURVIVED", r.stdout)


if __name__ == "__main__":
    unittest.main()
