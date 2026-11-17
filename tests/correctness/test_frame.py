# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты слоя 8: кадр на каналах (typhon_light.pool.frame).

Проверяем запись/чтение кадра через настоящую трубу и через BytesIO, добор коротких чтений, ранний
страж серотонина, заряд за приём, поведение на обрыве и чистом конце потока, и стыковку с упаковщиком.
"""

import io
import os
import unittest

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.pool import frame
from typhon_light.values import DANGER_serialize as S

BIG = 100_000_000


class _Chunky:
    """Поток для чтения, отдающий не больше `chunk` байт за раз — имитирует короткие чтения трубы."""

    def __init__(self, data, chunk=1):
        self.data = data
        self.pos = 0
        self.chunk = chunk

    def read(self, n):
        take = min(n, self.chunk, len(self.data) - self.pos)
        out = self.data[self.pos:self.pos + take]
        self.pos += take
        return out


class TestFrameRoundTrip(unittest.TestCase):
    def test_bytesio_roundtrip(self):
        buf = io.BytesIO()
        frame.write_frame(buf, 1234, b"hello")
        buf.seek(0)
        amount, size = frame.read_header(buf)
        self.assertEqual(amount, 1234)
        self.assertEqual(size, 5)
        self.assertEqual(frame.read_body(buf, size), b"hello")

    def test_real_pipe_roundtrip(self):
        rfd, wfd = os.pipe()
        r = os.fdopen(rfd, "rb")
        w = os.fdopen(wfd, "wb")
        try:
            frame.write_frame(w, 777, b"data-over-pipe")
            w.close()                       # конец потока после кадра
            amount, size = frame.read_header(r)
            self.assertEqual(amount, 777)
            self.assertEqual(frame.read_body(r, size), b"data-over-pipe")
        finally:
            r.close()

    def test_short_reads_assembled(self):
        # тело собирается из односимвольных кусков (короткие чтения трубы)
        buf = io.BytesIO()
        frame.write_frame(buf, 1, b"x" * 5000)
        chunky = _Chunky(buf.getvalue(), chunk=1)
        amount, size = frame.read_header(chunky)
        self.assertEqual(size, 5000)
        self.assertEqual(frame.read_body(chunky, size), b"x" * 5000)


class TestFrameErrors(unittest.TestCase):
    def test_clean_eof_is_channel_closed(self):
        rfd, wfd = os.pipe()
        r = os.fdopen(rfd, "rb")
        w = os.fdopen(wfd, "wb")
        w.close()                           # пусто и закрыто
        try:
            with self.assertRaises(frame.ChannelClosed):
                frame.read_header(r)
        finally:
            r.close()

    def test_truncated_header_is_violation(self):
        buf = io.BytesIO(b"\x00\x00\x00")   # 3 байта вместо 8
        with self.assertRaises(TyphonError) as cm:
            frame.read_header(buf)
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_truncated_body_is_violation(self):
        buf = io.BytesIO()
        frame.write_frame(buf, 1, b"0123456789")
        raw = buf.getvalue()[:-3]           # отрезаем хвост тела
        src = io.BytesIO(raw)
        amount, size = frame.read_header(src)
        with self.assertRaises(TyphonError) as cm:
            frame.read_body(src, size)
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_write_rejects_serotonin_over_32_bits(self):
        buf = io.BytesIO()
        with self.assertRaises(ValueError):
            frame.write_frame(buf, (1 << 32), b"x")


class TestGuardNotGrown(unittest.TestCase):
    def test_allows_less_or_equal(self):
        frame.guard_not_grown(900, 1000)    # меньше — ок
        frame.guard_not_grown(1000, 1000)   # равно — ок (граница)

    def test_rejects_grown(self):
        with self.assertRaises(TyphonError) as cm:
            frame.guard_not_grown(1001, 1000)
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)


class TestChargeReceive(unittest.TestCase):
    def test_spends(self):
        s = Serotonin(BIG)
        frame.charge_receive(s, 1000)
        self.assertLess(s.remaining, BIG)
        self.assertLessEqual(s.remaining, BIG - 1000)   # минимум размер тела

    def test_burnout_when_cannot_afford(self):
        s = Serotonin(100)
        with self.assertRaises(TyphonError) as cm:
            frame.charge_receive(s, 100000)
        self.assertEqual(cm.exception.kind, ErrorKind.BURNOUT)

    def test_zero_size_still_charges_one(self):
        s = Serotonin(BIG)
        frame.charge_receive(s, 0)          # не падает на stress(0)
        self.assertLess(s.remaining, BIG)


class TestFrameWithSerializer(unittest.TestCase):
    """Полная стыковка приёмной стороны: заголовок → страж → заряд → тело → распаковка."""

    def _receive(self, stream, sent_amount):
        amount, size = frame.read_header(stream)
        frame.guard_not_grown(amount, sent_amount)
        serotonin = Serotonin(amount)
        frame.charge_receive(serotonin, size)
        body = frame.read_body(stream, size)
        return serotonin, S.unpack(serotonin, body)

    def test_value_survives_frame(self):
        value = {"list": [1, 2, [3, 4]], "tuple": (5, (6, 7)), "n": 10 ** 50}
        body = S.pack(Serotonin(BIG), value)
        buf = io.BytesIO()
        frame.write_frame(buf, BIG, body)   # как будто исполнитель прислал остаток BIG
        buf.seek(0)
        _, got = self._receive(buf, sent_amount=BIG)
        self.assertEqual(got, value)

    def test_topology_survives_frame(self):
        inner = [1, 2]
        value = [inner, inner]
        body = S.pack(Serotonin(BIG), value)
        buf = io.BytesIO()
        frame.write_frame(buf, BIG, body)
        buf.seek(0)
        _, got = self._receive(buf, sent_amount=BIG)
        self.assertIs(got[0], got[1])       # общая ссылка пережила границу

    def test_grown_serotonin_rejected_before_decode(self):
        body = S.pack(Serotonin(BIG), [1, 2, 3])
        buf = io.BytesIO()
        frame.write_frame(buf, 1000, body)  # «прислали» остаток 1000
        buf.seek(0)
        with self.assertRaises(TyphonError) as cm:
            self._receive(buf, sent_amount=500)   # а послали всего 500 — невозможно
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)


class TestReady(unittest.TestCase):
    def test_roundtrip(self):
        buf = io.BytesIO()
        frame.write_ready(buf)
        buf.seek(0)
        frame.read_ready(buf)               # не бросает — сигнал на месте

    def test_eof_is_channel_closed(self):
        with self.assertRaises(frame.ChannelClosed):
            frame.read_ready(io.BytesIO(b""))

    def test_wrong_magic_is_violation(self):
        with self.assertRaises(TyphonError) as cm:
            frame.read_ready(io.BytesIO(b"junk"))
        self.assertEqual(cm.exception.kind, ErrorKind.PROTOCOL_VIOLATION)


if __name__ == "__main__":
    unittest.main()
