# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Тесты корректности единого типа ошибки Typhon (слой 1). Безобидные."""

import unittest

from typhon_light.errors import (
    TyphonError, ErrorKind, Position, burnout,
    worker_crashed, timed_out, protocol_violation,
)


class TestTyphonError(unittest.TestCase):

    def test_fields_stored(self):
        e = TyphonError(ErrorKind.BURNOUT, "серотонин исчерпан")
        self.assertEqual(e.kind, "burnout")
        self.assertEqual(e.message, "серотонин исчерпан")
        self.assertIsNone(e.position)

    def test_is_exception(self):
        # Это исключение — его можно бросать и ловить как обычно.
        with self.assertRaises(TyphonError):
            raise TyphonError(ErrorKind.INTERNAL, "что-то пошло не так")

    def test_str_is_the_public_text(self):
        """`str(ошибки)` = PUBLIC-текст, и ничего сверх.

        ⚠ Прежний формат дописывал « (строка N, столбец M)» по-русски — то есть `str` был
        вторым каналом с кириллицей к тому, кто его напечатает. Теперь позиция уже впереди
        public-текста («line N: …»), а `str` его просто возвращает."""
        e = TyphonError(ErrorKind.INTERNAL, "internal error")
        self.assertEqual(str(e), "internal error")
        e = TyphonError("syntax", "invalid syntax", Position(3, 7))
        self.assertEqual(str(e), "line 3: invalid syntax")

    def test_str_never_carries_debug(self):
        """⚠ debug НЕ попадает в `str`: иначе `str` стал бы вторым каналом к агенту, который
        пришлось бы стеречь отдельно. Сокрытие держится на структуре, а не на аккуратности."""
        e = TyphonError(ErrorKind.INTERNAL, "internal error", debug="СЕКРЕТ серотонин")
        self.assertNotIn("СЕКРЕТ", str(e))
        self.assertNotIn("серотонин", str(e))
        self.assertNotIn("СЕКРЕТ", repr(e.to_dict()))
        self.assertEqual(e.debug, "СЕКРЕТ серотонин")

    def test_debug_defaults_to_public(self):
        """Нет отдельного debug — его роль играет public: рассказывать больше нечего."""
        e = TyphonError(ErrorKind.ZERO_DIVISION, "division by zero")
        self.assertEqual(e.debug, "division by zero")

    def test_to_dict_without_position(self):
        e = TyphonError(ErrorKind.BURNOUT, "серотонин исчерпан")
        self.assertEqual(
            e.to_dict(),
            # `mismatch` есть у КАЖДОЙ ошибки, но заполнен только у python_mismatch: хост
            # читает его безусловно, и отсутствие ключа заставляло бы его гадать.
            {"kind": "burnout", "message": "серотонин исчерпан", "position": None,
             "mismatch": None},
        )

    def test_to_dict_with_position(self):
        e = TyphonError("name", "имя не найдено", Position(2, 5))
        self.assertEqual(
            e.to_dict(),
            # ⚠ Позиция вписана В ТЕКСТ: `line 2: ...`. Раньше она лежала только отдельным
            # полем, и `.message` — то, что читают и скрипт, и хост, — шёл без неё. Для
            # синтаксической ошибки позиция главное, что нужно.
            #
            # Разобранное поле `position` осталось: оно для тех, кому нужна не строка, а
            # число.
            {"kind": "name", "message": "line 2: имя не найдено",
             "position": {"line": 2, "column": 5}, "mismatch": None},
        )

    def test_position_goes_into_the_message_itself(self):
        """Позиция впереди текста, а не в хвосте.

        Текст отказа с припиской про язык занимает несколько строк, и позиция в конце
        теряется. Сначала где, потом что."""
        e = TyphonError("syntax", "неожиданный токен", Position(7, 3))
        self.assertTrue(e.message.startswith("line 7: "),
                        "позиция не в начале текста: %r" % e.message)

    def test_position_is_not_doubled(self):
        """Повторное оборачивание не должно давать `line 7: line 7: ...`.

        Ошибка проходит через границу процессов: там она разбирается и собирается заново,
        уже с позицией в тексте."""
        e = TyphonError("syntax", "line 7: неожиданный токен", Position(7, 3))
        self.assertEqual(e.message.count("line 7:"), 1, "позиция удвоилась: %r" % e.message)

    def test_no_position_no_prefix(self):
        """У выгорания позиции нет — и приписывать её неоткуда."""
        e = TyphonError(ErrorKind.BURNOUT, "the script did too much work")
        self.assertFalse(e.message.startswith("line "))

    def test_to_dict_carries_the_mismatch_key(self):
        """Признак расхождения доезжает до хоста — ради него вид и заводился."""
        e = TyphonError(ErrorKind.PYTHON_MISMATCH, "no lambdas here", None, "lambda")
        self.assertEqual(e.to_dict()["mismatch"], "lambda")
        self.assertEqual(e.to_dict()["kind"], "python_mismatch")

    def test_mismatch_only_with_its_own_kind(self):
        """Признак к чужому виду — ошибка в нашем коде, а не данные от гостя.

        Без запрета кто-нибудь пометил бы им обычную ошибку, и персональная памятка у
        хоста забилась бы мусором."""
        with self.assertRaises(ValueError):
            TyphonError(ErrorKind.NAME, "имя не найдено", None, "lambda")
        for плохой in ("", 5, [], True):
            with self.assertRaises(ValueError):
                TyphonError(ErrorKind.PYTHON_MISMATCH, "x", None, плохой)

    def test_kinds_exist(self):
        self.assertEqual(ErrorKind.BURNOUT, "burnout")
        self.assertEqual(ErrorKind.INTERNAL, "internal")

    def test_out_of_serotonin_helper(self):
        e = burnout()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.BURNOUT)

    def test_bad_kind_rejected(self):
        with self.assertRaises(ValueError):
            TyphonError("", "пусто")
        with self.assertRaises(ValueError):
            TyphonError(123, "не строка")

    def test_bad_position_rejected(self):
        with self.assertRaises(ValueError):
            TyphonError("syntax", "x", position=(3, 7))  # должен быть Position, не кортеж


class TestLayer8Kinds(unittest.TestCase):
    """Виды ошибок слоя 8 (исполнение в отдельном процессе) и их фабрики."""

    def test_kind_values(self):
        self.assertEqual(ErrorKind.WORKER_CRASHED, "worker_crashed")
        self.assertEqual(ErrorKind.TIMEOUT, "timeout")
        self.assertEqual(ErrorKind.PROTOCOL_VIOLATION, "protocol_violation")

    def test_kinds_distinct(self):
        kinds = {ErrorKind.WORKER_CRASHED, ErrorKind.TIMEOUT, ErrorKind.PROTOCOL_VIOLATION,
                 ErrorKind.BURNOUT, ErrorKind.INTERNAL}
        self.assertEqual(len(kinds), 5)   # все пять различны

    def test_worker_crashed_factory(self):
        e = worker_crashed()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.WORKER_CRASHED)
        # public не называет устройство — ни процесса, ни исполнителя (эталон, п. 2)
        self.assertEqual(e.message, "the script stopped unexpectedly")
        self.assertIn("исполнитель", e.debug)

    def test_worker_crashed_detail_appended(self):
        e = worker_crashed("код выхода 139")
        self.assertEqual(e.kind, ErrorKind.WORKER_CRASHED)
        # подробность — нам, в debug; агенту — только что скрипт остановился
        self.assertIn("код выхода 139", e.debug)
        self.assertEqual(e.message, "the script stopped unexpectedly")

    def test_timed_out_factory(self):
        e = timed_out()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.TIMEOUT)
        self.assertIn("did not finish in time", e.message)
        self.assertIn("сторож", e.debug)

    def test_protocol_violation_factory(self):
        e = protocol_violation()
        self.assertIsInstance(e, TyphonError)
        self.assertEqual(e.kind, ErrorKind.PROTOCOL_VIOLATION)

    def test_protocol_violation_detail_appended(self):
        e = protocol_violation("остаток серотонина больше посланного")
        self.assertEqual(e.kind, ErrorKind.PROTOCOL_VIOLATION)
        # «серотонин» — внутреннее слово: только в debug, public его не несёт
        self.assertIn("остаток серотонина больше посланного", e.debug)
        self.assertNotIn("серотонин", e.message)

    def test_layer8_errors_are_catchable(self):
        for factory in (worker_crashed, timed_out, protocol_violation):
            with self.assertRaises(TyphonError):
                raise factory()


if __name__ == "__main__":
    unittest.main()
