# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Байты: значение, литерал, операторы, конструктор, методы, str.encode, шлюз преобразования
и граница процесса.

Печать проверяется напрямую: нативные питоновские байты подаются в функции печати и
классификации и сверяются с настоящим Python repr/str/ascii (поведение должно совпадать один
в один)."""

import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from typhon_light.evaluator import __run_internal as run_proc
from typhon_light.values import DANGER_render as R
from typhon_light.values import DANGER_ops as O
from typhon_light.values import DANGER_convert as CONV


def S():
    return Serotonin(10 ** 9)


def run(src, serotonin=10 ** 7):
    return run_source(Serotonin(serotonin), src)


class TestBytesReprB1(unittest.TestCase):

    def test_repr_matches_python(self):
        cases = [
            b"", b"hi", b"a'b", b'a"b', b"a'b\"c",
            b"\x00\xff\x7f", b"line\ntab\tend\r", b"\\slash",
            b" !~", bytes(range(256)),
        ]
        for b in cases:
            self.assertEqual(R.to_repr(S(), b), repr(b))

    def test_str_equals_repr(self):
        # str(bytes) совпадает с repr(bytes)
        for b in [b"", b"hi", b"\xff", bytes(range(256))]:
            self.assertEqual(R.to_text(S(), b), repr(b))

    def test_ascii_equals_repr(self):
        # repr байтов и так весь ASCII, ascii() ничего не добавляет
        for b in [b"\xff\x80", b"\x00", b"abc"]:
            self.assertEqual(R.to_ascii(S(), b), repr(b))

    def test_classification(self):
        self.assertEqual(O.type_name(b"x"), "bytes")
        self.assertFalse(O.is_container(b"x"))
        self.assertTrue(O.is_scalar(b"x"))
        self.assertTrue(O.is_typhon_value(b"x"))

    def test_is_by_value(self):
        self.assertTrue(O.is_(S(), b"ab", b"ab"))      # равные байты — тождественны
        self.assertFalse(O.is_(S(), b"ab", b"ac"))     # разные байты
        self.assertFalse(O.is_(S(), b"ab", "ab"))      # байты против строки — разные типы

    def test_repr_charges_serotonin(self):
        s = Serotonin(5)                               # запас крошечный
        with self.assertRaises(TyphonError) as cm:
            R.to_repr(s, bytes(1000))                  # печать длинных байтов обязана выгореть
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestBytesLiteralB2(unittest.TestCase):
    """Литерал b'...' в лексере. Значения сверены с настоящим Python."""

    def test_basic_and_quotes(self):
        self.assertEqual(run(r'b"hi"'), b"hi")
        self.assertEqual(run(r"b'hi'"), b"hi")
        self.assertEqual(run(r'b"a\'b"'), b"a'b")
        self.assertEqual(run(r'b""'), b"")
        self.assertIs(type(run(r'b"hi"')), bytes)

    def test_hex_and_simple_escapes(self):
        self.assertEqual(run(r'b"\x41\xff"'), b"\x41\xff")
        self.assertEqual(run(r'b"\n\t\r"'), b"\n\t\r")
        self.assertEqual(run(r'b"\\"'), b"\\")

    def test_octal_mod_256(self):
        self.assertEqual(run(r'b"\101"'), b"A")
        self.assertEqual(run(r'b"\0"'), b"\x00")
        self.assertEqual(run(r'b"\400"'), b"\x00")        # 256 → 0 (по модулю 256)
        self.assertEqual(run(r'b"\777"'), b"\xff")        # 511 → 255

    def test_u_and_named_are_literal_in_bytes(self):
        self.assertEqual(run(r'b"\u0041"'), b"\\u0041")   # \u в байтах не escape
        self.assertEqual(run(r'b"\N{BULLET}"'), b"\\N{BULLET}")

    def test_raw_and_triple(self):
        self.assertEqual(run(r'rb"\x41"'), b"\\x41")
        self.assertEqual(run(r'br"\x41"'), b"\\x41")
        self.assertEqual(run(r'b"""ab\nc"""'), b"ab\nc")

    def test_full_byte_range_via_hex(self):
        src = 'b"' + "".join("\\x%02x" % i for i in range(256)) + '"'
        self.assertEqual(run(src), bytes(range(256)))

    def test_non_ascii_source_is_error(self):
        with self.assertRaises(TyphonError) as cm:
            run('b"\u044f"')                              # буква «я» прямо в исходнике
        self.assertEqual(cm.exception.kind, ErrorKind.SYNTAX)

    def test_str_of_literal_prints_b_form(self):
        self.assertEqual(run(r'str(b"\xff")'), repr(b"\xff"))


class TestBytesOperatorsB3(unittest.TestCase):
    """Операторы и доступ для байтов. Значения и ошибки сверены с настоящим Python."""

    def test_equality(self):
        self.assertTrue(run(r'b"ab" == b"ab"'))
        self.assertFalse(run(r'b"ab" == b"ac"'))
        self.assertFalse(run(r'b"a" == "a"'))          # байты ≠ строка
        self.assertFalse(run(r'b"a" == 97'))           # байты ≠ число

    def test_ordering_lexicographic(self):
        self.assertTrue(run(r'b"a" < b"b"'))
        self.assertTrue(run(r'b"ab" < b"abc"'))
        self.assertTrue(run(r'b"b" > b"a"'))
        for src in (r'b"a" < "a"', r'b"a" < 1'):       # с не-байтами порядок запрещён
            with self.assertRaises(TyphonError) as cm:
                run(src)
            self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_concat_and_repeat(self):
        self.assertEqual(run(r'b"ab" + b"cd"'), b"abcd")
        self.assertEqual(run(r'b"ab" * 3'), b"ababab")
        self.assertEqual(run(r'3 * b"ab"'), b"ababab")
        self.assertEqual(run(r'b"ab" * 0'), b"")
        with self.assertRaises(TyphonError) as cm:
            run(r'b"a" + "b"')                          # байты + строка нельзя
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_len_index_slice(self):
        self.assertEqual(run(r'len(b"abc")'), 3)
        self.assertEqual(run(r'b"abc"[0]'), 97)         # индекс → число
        self.assertIs(type(run(r'b"abc"[0]')), int)
        self.assertEqual(run(r'b"abc"[-1]'), 99)
        self.assertEqual(run(r'b"abcde"[1:4]'), b"bcd")  # срез → байты
        self.assertIs(type(run(r'b"abcde"[1:4]')), bytes)
        self.assertEqual(run(r'b"abc"[::-1]'), b"cba")
        with self.assertRaises(TyphonError) as cm:
            run(r'b"abc"[9]')
        self.assertEqual(cm.exception.kind, ErrorKind.INDEX)

    def test_iteration_yields_ints(self):
        self.assertEqual(run(r'[x for x in b"AB"]'), [65, 66])

    def test_in_overloaded(self):
        self.assertTrue(run(r'5 in b"\x05"'))           # членство одного байта-числа
        self.assertTrue(run(r'99 in b"abc"'))
        self.assertFalse(run(r'7 in b"abc"'))
        self.assertTrue(run(r'b"bc" in b"abc"'))        # подпоследовательность
        self.assertFalse(run(r'b"x" in b"abc"'))
        with self.assertRaises(TyphonError) as cm:
            run(r'300 in b"abc"')                        # байт-число вне 0..255
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)
        with self.assertRaises(TyphonError) as cm:
            run(r'"a" in b"abc"')                         # строка против байтов
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_truthiness(self):
        self.assertEqual(run(r'1 if b"" else 0'), 0)
        self.assertEqual(run(r'1 if b"x" else 0'), 1)

    def test_immutable_no_index_assign(self):
        with self.assertRaises(TyphonError) as cm:
            run('x = b"abc"\nx[0] = 65')                  # байты неизменяемы
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestBytesConstructorB4(unittest.TestCase):
    """Конструктор bytes(...). Значения и ошибки сверены с настоящим Python."""

    def test_length_form(self):
        self.assertEqual(run(r'bytes()'), b"")
        self.assertEqual(run(r'bytes(3)'), b"\x00\x00\x00")
        self.assertEqual(run(r'bytes(0)'), b"")
        with self.assertRaises(TyphonError) as cm:
            run(r'bytes(-1)')
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_from_iterable(self):
        self.assertEqual(run(r'bytes([65, 66, 67])'), b"ABC")
        self.assertEqual(run(r'bytes((104, 105))'), b"hi")
        self.assertEqual(run(r'bytes(range(3))'), b"\x00\x01\x02")
        with self.assertRaises(TyphonError) as cm:
            run(r'bytes([256])')
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)
        with self.assertRaises(TyphonError) as cm:
            run(r'bytes([1.5])')
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_from_string_with_encoding(self):
        self.assertEqual(run(r'bytes("hello", "ascii")'), b"hello")
        self.assertEqual(run(r'bytes("я", "cp1251")'), "я".encode("cp1251"))
        self.assertEqual(run(r'bytes("é", "utf-8")'), "é".encode("utf-8"))
        self.assertEqual(run(r'bytes("я", "ascii", "replace")'), b"?")
        self.assertEqual(run(r'bytes("я", "ascii", "ignore")'), b"")

    def test_string_errors(self):
        for src in (r'bytes("я", "ascii")', r'bytes("abc", "несуществующая")'):
            with self.assertRaises(TyphonError) as cm:
                run(src)
            self.assertEqual(cm.exception.kind, ErrorKind.VALUE)
        with self.assertRaises(TyphonError) as cm:
            run(r'bytes("abc")')                       # строка без кодировки
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_copy_and_bool(self):
        self.assertEqual(run(r'bytes(b"hi")'), b"hi")
        self.assertEqual(run(r'bytes(True)'), b"\x00")
        self.assertEqual(run(r'bytes([True, False])'), b"\x01\x00")

    def test_encoding_name_normalized(self):
        self.assertEqual(run(r'bytes("AB", "UTF-8")'), b"AB")     # регистр
        self.assertEqual(run(r'bytes("AB", "latin_1")'), b"AB")   # '_' → '-'

    def test_huge_length_burns(self):
        with self.assertRaises(TyphonError) as cm:
            run(r'bytes(10**9)')                        # предоплата n до построения
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)


class TestBytesMethodsB5a(unittest.TestCase):
    """Методы байтов (ядро): decode/hex + ходовые строкоподобные. Сверено с Python."""

    def test_case_and_strip(self):
        self.assertEqual(run(r'b"AbC".upper()'), b"ABC")
        self.assertEqual(run(r'b"AbC".lower()'), b"abc")
        self.assertEqual(run(r'b"  hi  ".strip()'), b"hi")
        self.assertEqual(run(r'b"xxhixx".strip(b"x")'), b"hi")
        self.assertEqual(run(r'b"  hi".lstrip()'), b"hi")
        self.assertEqual(run(r'b"hi  ".rstrip()'), b"hi")

    def test_split_join_replace(self):
        self.assertEqual(run(r'b"a,b,c".split(b",")'), [b"a", b"b", b"c"])
        self.assertEqual(run(r'b"a b  c".split()'), [b"a", b"b", b"c"])
        self.assertEqual(run(r'b"a,b,c".rsplit(b",", 1)'), [b"a,b", b"c"])
        self.assertEqual(run(r'b",".join([b"a", b"b", b"c"])'), b"a,b,c")
        self.assertEqual(run(r'b"abcabc".replace(b"a", b"X")'), b"XbcXbc")
        self.assertEqual(run(r'b"aaa".replace(b"a", b"b", 2)'), b"bba")

    def test_startswith_endswith(self):
        self.assertTrue(run(r'b"abc".startswith(b"ab")'))
        self.assertTrue(run(r'b"abc".endswith(b"bc")'))
        self.assertFalse(run(r'b"abc".startswith(b"x")'))

    def test_search_bytes_or_int(self):
        self.assertEqual(run(r'b"abcabc".find(b"b")'), 1)
        self.assertEqual(run(r'b"abcabc".find(98)'), 1)        # число-байт
        self.assertEqual(run(r'b"abcabc".rfind(b"b")'), 4)
        self.assertEqual(run(r'b"abcabc".count(b"a")'), 2)
        self.assertEqual(run(r'b"abcabc".count(97)'), 2)
        self.assertEqual(run(r'b"abc".index(b"c")'), 2)
        with self.assertRaises(TyphonError) as cm:
            run(r'b"abc".index(b"z")')                          # не найдено
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)
        with self.assertRaises(TyphonError) as cm:
            run(r'b"abc".find(300)')                            # байт вне 0..255
        self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_decode(self):
        self.assertEqual(run(r'b"\xc3\xa9".decode("utf-8")'), "é")
        self.assertEqual(run(r'b"\xff".decode("cp1251")'), "я")
        self.assertEqual(run(r'b"abc".decode()'), "abc")        # по умолчанию utf-8
        self.assertEqual(run(r'b"\xff".decode("ascii", "ignore")'), "")
        self.assertIs(type(run(r'b"hi".decode("utf-8")')), str)
        for src in (r'b"\xff".decode("ascii")', r'b"abc".decode("несуществующая")'):
            with self.assertRaises(TyphonError) as cm:
                run(src)
            self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_hex(self):
        self.assertEqual(run(r'b"\x00\xff\x10".hex()'), "00ff10")
        self.assertEqual(run(r'b"".hex()'), "")


class TestBytesMethodsB5b(unittest.TestCase):
    """Остальные методы байтов: предикаты, регистр, выравнивание, partition/splitlines,
    remove*, expandtabs, translate/maketrans. Сверено с Python."""

    def test_predicates(self):
        self.assertTrue(run(r'b"abc".isalpha()'))
        self.assertTrue(run(r'b"123".isdigit()'))
        self.assertTrue(run(r'b"  ".isspace()'))
        self.assertTrue(run(r'b"a1".isalnum()'))
        self.assertTrue(run(r'b"ABC".isupper()'))
        self.assertTrue(run(r'b"abc".islower()'))
        self.assertTrue(run(r'b"Ab Cd".istitle()'))
        self.assertTrue(run(r'b"abc".isascii()'))
        self.assertFalse(run(r'b"\xff".isascii()'))

    def test_case_methods(self):
        self.assertEqual(run(r'b"hello world".title()'), b"Hello World")
        self.assertEqual(run(r'b"hello".capitalize()'), b"Hello")
        self.assertEqual(run(r'b"aBc".swapcase()'), b"AbC")

    def test_padding(self):
        self.assertEqual(run(r'b"42".zfill(5)'), b"00042")
        self.assertEqual(run(r'b"x".ljust(4)'), b"x   ")
        self.assertEqual(run(r'b"x".rjust(4, b".")'), b"...x")
        self.assertEqual(run(r'b"x".center(5, b"-")'), b"--x--")

    def test_partition_splitlines(self):
        self.assertEqual(run(r'b"a=b=c".partition(b"=")'), (b"a", b"=", b"b=c"))
        self.assertEqual(run(r'b"a=b=c".rpartition(b"=")'), (b"a=b", b"=", b"c"))
        self.assertEqual(run(r'b"a\nb\nc".splitlines()'), [b"a", b"b", b"c"])
        self.assertEqual(run(r'b"a\nb".splitlines(True)'), [b"a\n", b"b"])

    def test_remove_and_expandtabs(self):
        self.assertEqual(run(r'b"abcdef".removeprefix(b"abc")'), b"def")
        self.assertEqual(run(r'b"abcdef".removesuffix(b"def")'), b"abc")
        self.assertEqual(run(r'b"a\tb".expandtabs(4)'), b"a   b")

    def test_translate_and_maketrans(self):
        self.assertEqual(run(r'b"abcabc".translate(None, b"b")'), b"acac")
        self.assertEqual(run(r'b"abc".translate(bytes.maketrans(b"abc", b"xyz"))'), b"xyz")
        self.assertEqual(run(r'bytes.maketrans(b"ab", b"xy")'), bytes.maketrans(b"ab", b"xy"))
        with self.assertRaises(TyphonError) as cm:
            run(r'b"abc".translate(b"short")')            # таблица не длины 256
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)


class TestStrEncodeB6(unittest.TestCase):
    """str.encode(...) — обратная к bytes.decode. Сверено с Python."""

    def test_encode_basic(self):
        self.assertEqual(run(r'"hello".encode("ascii")'), b"hello")
        self.assertEqual(run(r'"é".encode("utf-8")'), "é".encode("utf-8"))
        self.assertEqual(run(r'"я".encode("cp1251")'), b"\xff")
        self.assertEqual(run(r'"abc".encode()'), b"abc")               # по умолчанию utf-8
        self.assertEqual(run(r'"AB".encode("utf-16-le")'), b"A\x00B\x00")
        self.assertIs(type(run(r'"hi".encode("utf-8")')), bytes)

    def test_encode_errors(self):
        self.assertEqual(run(r'"я".encode("ascii", "replace")'), b"?")
        self.assertEqual(run(r'"я".encode("ascii", "ignore")'), b"")
        for src in (r'"я".encode("ascii")', r'"abc".encode("несуществующая")'):
            with self.assertRaises(TyphonError) as cm:
                run(src)
            self.assertEqual(cm.exception.kind, ErrorKind.VALUE)

    def test_round_trip(self):
        self.assertEqual(run(r'"héllo привет".encode("utf-8").decode("utf-8")'), "héllo привет")
        self.assertEqual(run(r'"я".encode("cp1251").decode("cp1251")'), "я")


class TestBytesConvertB7(unittest.TestCase):
    """Ворота преобразования для байтов: байты допустимы (лист-значение, как строка),
    bytearray отвергается, байты годятся ключом словаря."""

    def test_bytes_pass_in_and_out(self):
        inside = CONV.to_typhon(S(), b"hi")
        self.assertEqual(inside, b"hi")
        self.assertIs(type(inside), bytes)
        out = CONV.from_typhon(S(), b"hi")
        self.assertEqual(out, b"hi")
        self.assertIs(type(out), bytes)

    def test_bytearray_rejected(self):
        with self.assertRaises(TyphonError) as cm:
            CONV.to_typhon(S(), bytearray(b"x"))
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)

    def test_round_trip_nested(self):
        native = {"k": [b"a", b"b"], "n": (b"c",)}
        back = CONV.from_typhon(S(), CONV.to_typhon(S(), native))
        self.assertEqual(back, native)

    def test_shared_bytes_same_object(self):
        shared = b"xy"
        out = CONV.to_typhon(S(), [shared, shared])
        self.assertIs(out[0], out[1])            # лист-значение — тождество сохраняется само

    def test_bytes_as_dict_key(self):
        self.assertEqual(run('d = {b"k": 1, b"m": 2}\nd[b"k"]'), 1)
        self.assertTrue(run(r'b"k" in {b"k": 1}'))
        # байты отличны от строки и числа как ключи (разные ключи, не сливаются)
        self.assertEqual(run('d = {b"x": 1, "x": 2, 120: 3}\n[d[b"x"], d["x"], d[120]]'), [1, 2, 3])


class TestBytesProcessB8(unittest.TestCase):
    """Байты через настоящую границу процесса (упаковка/распаковка). bytearray отвергается там же."""

    BIG = 10 ** 8

    def test_result_bytes_from_process(self):
        r = run_proc('b"hi" + b"!"', self.BIG)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, b"hi!")
        self.assertIs(type(r.value), bytes)

    def test_input_bytes_through_process(self):
        r = run_proc("x", self.BIG, inputs={"x": b"\x00\xff binary"})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, b"\x00\xff binary")

    def test_nested_bytes_through_process(self):
        r = run_proc("d", self.BIG, inputs={"d": {"k": [b"a", b"b"]}})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, {"k": [b"a", b"b"]})

    def test_bytearray_rejected_at_process(self):
        r = run_proc("x", self.BIG, inputs={"x": bytearray(b"x")})
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.TYPE)


def _pat(n):
    """Детерминированный непростой бинарь длины ровно n (покрывает все 256 значений)."""
    return bytes((i * 73 + 19) & 0xFF for i in range(n))


class TestBytesProcessSizesB8(unittest.TestCase):
    """Разноразмерные байты и КБ-объёмы через настоящую границу процесса (упаковка/распаковка)."""

    BIG = 10 ** 8
    SIZES = [1, 3, 7, 17, 63, 127, 129, 255, 257, 511, 1023, 2048, 3000, 5000]

    def test_nonround_sizes_through_process(self):
        for n in self.SIZES:
            b = _pat(n)
            r = run_proc("x", self.BIG, inputs={"x": b})
            self.assertTrue(r.ok, "длина %d" % n)
            self.assertEqual(r.value, b, "длина %d" % n)

    def test_many_records_different_sizes_through_process(self):
        mixed = [_pat(n) for n in self.SIZES]          # ~16 КБ суммарно, записи разного размера
        r = run_proc("x", self.BIG, inputs={"x": mixed})
        self.assertTrue(r.ok)
        self.assertEqual(r.value, mixed)

    def test_multi_kilobyte_result_from_process(self):
        # 2-5 КБ собираются в дочернем процессе и едут наружу через упаковку
        r = run_proc('b"ab" * 2500', self.BIG)         # 5000 байт
        self.assertTrue(r.ok)
        self.assertEqual(r.value, b"ab" * 2500)
        self.assertEqual(len(r.value), 5000)


if __name__ == "__main__":
    unittest.main()
