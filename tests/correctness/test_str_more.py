# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Новые строковые методы (Фаза 2, под-шаг 2: index/rfind/rsplit/partition/is*/zfill/…) — сверка с настоящим Python + ошибки.

Строку-приёмник подаём входом `s`, чтобы не возиться с экранированием \\n/\\t/не-ASCII в литералах."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from typhon_light.evaluator import __run_internal as run
from typhon_light.errors import ErrorKind

B = 10 ** 9

# (вызов на приёмнике s, значение s, ожидаемое из настоящего Python)
_OK = [
    ("s.index('b')", "abcabc", "abcabc".index("b")),
    ("s.index('b', 2)", "abcabc", "abcabc".index("b", 2)),
    ("s.rfind('b')", "abcabc", "abcabc".rfind("b")),
    ("s.rfind('z')", "abcabc", "abcabc".rfind("z")),
    ("s.rindex('a')", "abcabc", "abcabc".rindex("a")),
    ("s.rsplit(',', 1)", "a,b,c", "a,b,c".rsplit(",", 1)),
    ("s.rsplit()", "a b c", "a b c".rsplit()),
    ("s.splitlines()", "a\nb\nc", "a\nb\nc".splitlines()),
    ("s.splitlines(1)", "a\nb", "a\nb".splitlines(1)),
    ("s.partition('-')", "a-b-c", "a-b-c".partition("-")),
    ("s.rpartition('-')", "a-b-c", "a-b-c".rpartition("-")),
    ("s.isalnum()", "abc123", "abc123".isalnum()),
    ("s.isalnum()", "abc 123", "abc 123".isalnum()),
    ("s.isnumeric()", "123", "123".isnumeric()),
    ("s.isdecimal()", "123", "123".isdecimal()),
    ("s.islower()", "abc", "abc".islower()),
    ("s.isupper()", "ABC", "ABC".isupper()),
    ("s.istitle()", "Hello World", "Hello World".istitle()),
    ("s.isascii()", "abc", "abc".isascii()),
    ("s.isascii()", "café", "café".isascii()),
    ("s.isidentifier()", "foo_1", "foo_1".isidentifier()),
    ("s.isidentifier()", "1foo", "1foo".isidentifier()),
    ("s.isprintable()", "abc", "abc".isprintable()),
    ("s.isprintable()", "a\nb", "a\nb".isprintable()),
    ("s.title()", "hello world", "hello world".title()),
    ("s.capitalize()", "hELLO", "hELLO".capitalize()),
    ("s.swapcase()", "Hello", "Hello".swapcase()),
    ("s.casefold()", "HELLO", "HELLO".casefold()),
    ("s.zfill(5)", "42", "42".zfill(5)),
    ("s.zfill(5)", "-42", "-42".zfill(5)),
    ("s.zfill(2)", "12345", "12345".zfill(2)),
    ("s.ljust(5)", "ab", "ab".ljust(5)),
    ("s.rjust(5)", "ab", "ab".rjust(5)),
    ("s.center(6, '*')", "ab", "ab".center(6, "*")),
    ("s.removeprefix('Test')", "TestHook", "TestHook".removeprefix("Test")),
    ("s.removesuffix('.txt')", "file.txt", "file.txt".removesuffix(".txt")),
    ("s.expandtabs(4)", "a\tb", "a\tb".expandtabs(4)),
    ("s.expandtabs()", "a\tbc", "a\tbc".expandtabs()),
]

_ERR = [
    ("s.index('z')", "abcabc", ErrorKind.VALUE),       # не найдено → как Python ValueError
    ("s.rindex('z')", "abcabc", ErrorKind.VALUE),
    ("s.partition('')", "abc", ErrorKind.VALUE),        # пустой разделитель
    ("s.rsplit('')", "abc", ErrorKind.VALUE),
    ("s.center(5, 'xy')", "ab", ErrorKind.TYPE),        # заполнитель не один символ
    ("s.zfill('x')", "ab", ErrorKind.TYPE),             # ширина не целое
    ("s.title('extra')", "ab", ErrorKind.TYPE),         # лишний аргумент
]


class TestStrMore(unittest.TestCase):
    def test_values(self):
        for src, recv, exp in _OK:
            with self.subTest("%s | %r" % (src, recv)):
                r = run(src, B, inputs={"s": recv})
                self.assertTrue(r.ok, "%s(%r): ошибка %s" % (src, recv, "" if r.ok else r.error.kind))
                self.assertEqual(r.value, exp, "%s(%r): %r != %r" % (src, recv, r.value, exp))

    def test_errors(self):
        for src, recv, kind in _ERR:
            with self.subTest("%s | %r" % (src, recv)):
                r = run(src, B, inputs={"s": recv})
                self.assertFalse(r.ok, "%s(%r): неожиданно ок (%r)" % (src, recv, r.value if r.ok else None))
                self.assertEqual(r.error.kind, kind, "%s: вид %s, ждали %s" % (src, r.error.kind, kind))


class TestStrMoreDoS(unittest.TestCase):
    """Выравнивание/zfill с гигантской шириной заряжают ∝ ширине → выгорают, а не строят огромную строку."""

    SMALL = 100000

    def test_zfill_huge_width_burns(self):
        r = run("s.zfill(100000000)", self.SMALL, inputs={"s": "x"})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_ljust_huge_width_burns(self):
        r = run("s.ljust(100000000)", self.SMALL, inputs={"s": "x"})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_center_huge_width_burns(self):
        r = run("s.center(100000000)", self.SMALL, inputs={"s": "x"})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)


if __name__ == "__main__":
    unittest.main()
