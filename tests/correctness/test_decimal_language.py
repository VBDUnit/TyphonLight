# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Decimal как полноценная фича языка — сквозь весь конвейер: вход, создание из кода, обработка,
выход. Decimal поддержан симметрично (как и обещано архитектурой): настоящий питоновский
decimal.Decimal принимается на входе, превращается в наш безопасный Dec (кап 256, округление к
чётному), точно считается, и на выходе снова становится настоящим питоновским Decimal.

Все двери рождения Dec идут через единый шлюз make_fin (округление до 256). Тут проверяем именно
сквозное поведение через run(), а не внутренности (их проверяет test_decimal_value)."""

import unittest
from decimal import Decimal as Py

import typhon_light

B = 10 ** 7


class _Base(unittest.TestCase):
    def val(self, src, inputs=None, serotonin=B):
        r = typhon_light.run(src, serotonin, inputs)
        self.assertTrue(r.ok, "не выполнилось: %s" % (
            "" if r.ok else (r.error.kind + ": " + r.error.message)))
        return r.value

    def err(self, src, inputs=None, serotonin=B):
        r = typhon_light.run(src, serotonin, inputs)
        self.assertFalse(r.ok, "ожидалась ошибка, а выполнилось")
        return r.error


class TestDecimalConstructor(_Base):
    def test_from_string(self):
        self.assertEqual(self.val('Decimal("1.5")'), Py("1.5"))
        self.assertIsInstance(self.val('Decimal("1.5")'), Py)

    def test_from_int(self):
        self.assertEqual(self.val("Decimal(2)"), Py("2"))

    def test_from_float(self):
        self.assertEqual(self.val("Decimal(1.5)"), Py("1.5"))

    def test_empty_is_zero(self):
        self.assertEqual(self.val("Decimal()"), Py("0"))

    def test_specials(self):
        self.assertTrue(self.val("Decimal('inf')").is_infinite())
        self.assertTrue(self.val("Decimal('nan')").is_nan())

    def test_idempotent_on_decimal(self):
        self.assertEqual(self.val('Decimal(Decimal("3.14"))'), Py("3.14"))

    def test_bad_type_rejected(self):
        e = self.err("Decimal([1, 2])")
        self.assertEqual(e.kind, "type")


class TestDecimalArithmeticExact(_Base):
    def test_exact_sum(self):
        # ровно 0.3, а не двоичный хвост float
        self.assertEqual(self.val('Decimal("0.1") + Decimal("0.2")'), Py("0.3"))
        self.assertNotEqual(self.val("0.1 + 0.2"), 0.3)   # float — нарочно для контраста

    def test_multiply(self):
        self.assertEqual(self.val('Decimal("1.5") * 3'), Py("4.5"))

    def test_mixed_int_decimal(self):
        # int продвигается в Dec в смешанной операции
        self.assertEqual(self.val('2 + Decimal("0.5")'), Py("2.5"))
        self.assertEqual(self.val('Decimal("10") // 3'), Py("3"))

    def test_comparison(self):
        self.assertEqual(self.val('Decimal("0.30") == Decimal("0.3")'), True)


class TestDecimalInputOutputSymmetry(_Base):
    def test_python_decimal_accepted_on_input(self):
        out = self.val("x", {"x": Py("3.14")})
        self.assertIsInstance(out, Py)
        self.assertEqual(out, Py("3.14"))

    def test_round_trip_through_processing(self):
        # вход настоящий Decimal -> обработка -> выход настоящий Decimal
        out = self.val("x * 2", {"x": Py("1.25")})
        self.assertEqual(out, Py("2.50"))

    def test_decimal_inside_container_round_trips(self):
        out = self.val('[Decimal("1.1"), Decimal("2.2")]')
        self.assertEqual(out, [Py("1.1"), Py("2.2")])
        self.assertIsInstance(out[0], Py)


class TestDecimalCap256(_Base):
    def test_long_decimal_rounds_not_rejected(self):
        # >256 значащих цифр на входе округляется до 256, а не отвергается
        out = self.val("Decimal('1.' + '1' * 300)")
        self.assertLessEqual(len(out.as_tuple().digits), 256)

    def test_long_python_decimal_input_rounds(self):
        big = Py("1." + "7" * 300)
        out = self.val("x", {"x": big})
        self.assertLessEqual(len(out.as_tuple().digits), 256)


if __name__ == "__main__":
    unittest.main()
