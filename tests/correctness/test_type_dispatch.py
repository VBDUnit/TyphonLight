# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Диспетчеризация по типам: полнота реестров и поведение хвостов (фаза 3).

Почему это отдельный модуль. Все четыре дефекта, найденные разведкой и починенные в этой
фазе, были невидимы для 78 зелёных модулей по одной причине: корпус проверяет, что
ПРАВИЛЬНОЕ работает правильно. Ни один тест не спрашивал, что будет со значением, которого
код не знает, — а Typhon исполняет недоверенный код, то есть ровно тот, который ходит
куда не надо.

Три группы проверок:

  1. ПОЛНОТА РЕЕСТРОВ — набор типов в `builtins._public_type` и в `ops.type_name` обязан
     совпадать и покрывать все типы языка. Это дисциплина держится структурой.
     Именно здесь ловится ошибка «добавил тип в values/ и забыл точку диспетчеризации» —
     ради неё хвосты и сделаны падающими.

  2. ОБЪЕКТОПОДОБНЫЕ РАВНЫ СЕБЕ — `tre.compile('a') == p` было False, объект не был равен
     самому себе. Регрессия сюда легко возвращается: достаточно добавить тип и забыть
     `is_object_like`.

  3. ХВОСТЫ ПАДАЮТ, А ЗАКОННОЕ — НЕТ. Главная ловушка правки: хвост `_deep_equal`
     достигается и в законных случаях (`1 == "a"`), где падать нельзя.
"""

import unittest

import typhon_light
from typhon_light.builtins import _public_type
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_ops as ops
from typhon_light.values import DANGER_render as render

БОЛЬШОЙ = 10 ** 7


def выполнить(код):
    return typhon_light.run(код, БОЛЬШОЙ, DANGER_run_in_current_process=True)


def значения_всех_типов():
    """По одному живому значению каждого типа языка. Список ведётся вручную и сверяется
    с реестрами — если тип добавили, а сюда не вписали, полнота не докажется."""
    ser = Serotonin(10 ** 9)
    from typhon_light.values import DANGER_dictionary as ddict
    from typhon_light.values import DANGER_set as dset
    from typhon_light.values import DANGER_lazy as lazy
    from typhon_light.values import DANGER_parse_numbers as pn
    from typhon_light.values import DANGER_regex as rx
    from typhon_light.values import DANGER_math as mt
    d = ddict.new(ser)
    ddict.__safe__set__(d, 1, 2)
    s = dset.new(ser)
    dset.add(s, 1)
    пары = [
        ("none", None), ("bool", True), ("int", 5), ("float", 1.5),
        ("str", "a"), ("bytes", b"a"), ("decimal", pn.parse_decimal_text(ser, "1")),
        ("list", [1]), ("tuple", (1,)), ("dict", d), ("set", s),
        ("range", lazy.make_range(0, 3, 1)),
        ("enumerate", lazy.make_enumerate([1], 0)),
        ("zip", lazy.make_zip([[1]])),
        ("reversed", lazy.make_reversed([1])),
        ("tre", rx.ReModule()), ("math", mt.MathModule()),
    ]
    return [(имя, зн) for имя, зн in пары if зн is not None]


class ПолнотаРеестров(unittest.TestCase):
    """`_public_type` и `type_name` — две точки диспетчеризации по типу. Разъедутся —
    поведение станет несогласованным молча."""

    def test_public_type_knows_every_language_type(self):
        # Ровно этот тест поймал бы дефект `bytes`/`set`: они выпали из перечисления, и
        # type(b"x") возвращал '?', а isinstance(b"x", bytes) врал False — в проде.
        for имя, значение in значения_всех_типов():
            self.assertEqual(_public_type(значение), имя,
                             "_public_type не знает тип %s" % имя)

    def test_type_name_knows_every_language_type(self):
        for имя, значение in значения_всех_типов():
            текст = ops.type_name(значение)
            # ⚠ С КОНСТАНТОЙ, а не с литералом. Прежний литерал «неподдерживаемый тип» после
            # перевода type_name перестал совпадать с чем-либо — и тест проходил ВСЕГДА, ничего
            # не проверяя. Сравнение с литералом-заглушкой тихо пустеет при любой её правке.
            self.assertNotEqual(текст, ops.НЕИЗВЕСТНЫЙ_ТИП,
                                "type_name не знает тип %s" % имя)
            self.assertTrue(текст, "type_name отдал пустое имя для %s" % имя)

    def test_registries_agree(self):
        # Обе точки обязаны знать один и тот же набор. Если одна знает, а другая нет —
        # значит тип добавили и забыли половину диспетчеризации.
        for имя, значение in значения_всех_типов():
            знает_первая = _public_type(значение) != "?"
            знает_вторая = ops.type_name(значение) != ops.НЕИЗВЕСТНЫЙ_ТИП
            self.assertEqual(знает_первая, знает_вторая,
                             "реестры разошлись на типе %s" % имя)

    def test_reflection_is_honest_for_every_type(self):
        """Сквозь язык: `type()` и `isinstance()` обязаны отвечать согласованно.

        ⚠ Переписано под типы-значения. Сравнение идёт ВНУТРИ языка: `type(x) == int`.
        Прежняя проверка сверяла возвращённую строку — теперь возвращается тип, и сверка со
        строкой проверяла бы формат перевозки, а не согласованность рефлексии."""
        for значение, имя in (("b'x'", "bytes"), ("{1, 2}", "set"),
                              ("[1]", "list"), ("(1,)", "tuple"),
                              ("{1: 2}", "dict"), ("1", "int"),
                              ("1.5", "float"), ("'a'", "str"),
                              ("None", "none"), ("True", "bool"),
                              ("Decimal('1')", "decimal")):
            r = выполнить("type(%s) == %s" % (значение, имя))
            self.assertTrue(r.ok, "type(%s) упало: %s"
                            % (значение, None if r.ok else r.error.message[:50]))
            self.assertIs(r.value, True, "type(%s) != %s" % (значение, имя))
            проверка = выполнить("isinstance(%s, %s)" % (значение, имя))
            self.assertTrue(проверка.ok and проверка.value is True,
                            "isinstance разошёлся с type на %s" % имя)


class ОбъектоподобныеРавныСебе(unittest.TestCase):
    """Значение без содержательного равенства сравнивается тождеством — как объект без
    `__eq__` в Python. До правки эти значения проваливались в хвост `_deep_equal` и
    получали False: шаблон НЕ БЫЛ РАВЕН САМОМУ СЕБЕ."""

    def test_same_object_is_equal_to_itself(self):
        for код in ("p = tre.compile('a')\np == p",
                    "m = tre.match('a', 'a')\nm == m",
                    "r = range(3)\nr == r",
                    "e = enumerate([1])\ne == e",
                    "tre == tre",
                    "math == math"):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало: %s" % (код, r.error))
            self.assertIs(r.value, True, "объект не равен самому себе: %r" % код)

    def test_distinct_objects_are_not_equal(self):
        for код in ("p = tre.compile('a')\nq = tre.compile('a')\np == q",
                    "range(3) == range(3)",
                    "tre == math"):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало" % код)
            self.assertIs(r.value, False, "разные объекты оказались равны: %r" % код)

    def test_membership_finds_the_object(self):
        for код in ("p = tre.compile('a')\np in [p]",
                    "e = enumerate([1])\ne in [e]",
                    "r = range(3)\n[r].index(r)"):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало" % код)

    def test_object_like_versus_scalar_is_false_not_error(self):
        for код in ("tre == 1", "tre.compile('a') == 1", "range(3) == [0, 1, 2]",
                    "math == None"):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало, а должно дать False" % код)
            self.assertIs(r.value, False, код)


class ЗаконноеСравнениеНеПадает(unittest.TestCase):
    """Главная ловушка правки `_deep_equal`: её хвост достигается и в законных случаях.
    Разнотипное сравнение обязано давать False, а не ошибку."""

    ЗАКОННЫЕ = ("1 == 'a'", "[] == {}", "None == 1", "b'a' == 'a'", "(1, 2) == [1, 2]",
                "{1: 2} == {1, 2}", "1.5 == 'x'", "Decimal('1') == 'x'", "True == 'x'",
                "[1] == (1,)", "{1: 2} == [1]", "None == []")

    def test_cross_type_comparison_returns_false(self):
        for код in self.ЗАКОННЫЕ:
            r = выполнить(код)
            self.assertTrue(r.ok, "законное сравнение упало: %r (%s)" % (код, r.error))
            self.assertIs(r.value, False, код)

    def test_cross_type_inequality_returns_true(self):
        for код in self.ЗАКОННЫЕ:
            r = выполнить(код.replace("==", "!="))
            self.assertTrue(r.ok, "законное != упало: %r" % код)
            self.assertIs(r.value, True, код)

    def test_regression_points_from_the_map(self):
        # Контрольные точки, которые правка `_deep_equal` ломает легче всего.
        for код, ожидание in (("len({1, True, 1.0})", 1),
                              ("len({0.1, Decimal('0.1')})", 2),
                              ("{1: 'a'}[1.0]", "a"),
                              ("1 == 1.0", True),
                              ("{1: 2} == {1: 2}", True),
                              ("{1, 2} == {2, 1}", True),
                              ("[1, [2]] == [1, [2]]", True)):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало" % код)
            self.assertEqual(r.value, ожидание, код)


class ВнутренностиНеТекут(unittest.TestCase):
    """Питоновское имя класса реализации наружу выходить не должно: это прямое раскрытие
    внутреннего устройства. И `internal` не должен быть реакцией на значение."""

    def _сообщения_отказов(self):
        """Тексты всех отказов, до которых можно дотянуться из языка."""
        коды = ("1 + 'a'", "[1] + 'a'", "{1: 2} + 1", "'a' - 'b'", "len(1)",
                "[1][5]", "{1: 2}[9]", "1 / 0", "'a'.nosuch()", "{[1]: 2}",
                "'abc'.strip('a', 'b')", "b'abc'.lstrip(b'a', b'b')",
                "int('zz')", "'a' < 1", "hash([1])", "[1].remove(9)")
        for код in коды:
            r = выполнить(код)
            if not r.ok:
                yield код, r.error

    def test_no_python_class_names_in_messages(self):
        подозрительные = ("TyphonDict", "TyphonSet", "LazySeq", "UnknownTypeSample",
                          "Dec(", "ReModule", "object at 0x", "typhon_light.values")
        for код, ошибка in self._сообщения_отказов():
            for след in подозрительные:
                self.assertNotIn(след, ошибка.message,
                                 "имя питоновского класса в тексте отказа %r: %s"
                                 % (код, ошибка.message))

    def test_no_internal_as_reaction_to_a_value(self):
        for код, ошибка in self._сообщения_отказов():
            self.assertNotEqual(ошибка.kind, ErrorKind.INTERNAL,
                                "internal как реакция на значение: %r" % код)

    def test_render_refuses_unsupported_without_leaking(self):
        # Прямой вызов рендера мимо языка: имитируем значение, которого язык не знает.
        ser = Serotonin(10 ** 6)
        with self.assertRaises(TyphonError) as cm:
            render.to_text(ser, object())
        self.assertEqual(cm.exception.kind, ErrorKind.TYPE)
        self.assertNotIn("object", cm.exception.message)


class КлючиПоБеломуСписку(unittest.TestCase):
    """`check_dict_key` переписан с чёрного списка на белый: неизвестный тип отвергается
    сам собой, а не только три перечисленных."""

    ДОПУСТИМЫЕ = ("{1: 'a'}[1]", "{'k': 1}['k']", "{(1, 2): 3}[(1, 2)]",
                  "{None: 1}[None]", "{True: 1}[True]", "{1.5: 1}[1.5]",
                  "{b'x': 1}[b'x']", "{Decimal('1'): 5}[Decimal('1')]",
                  "len({(1, (2, 3))})", "len(dict.fromkeys([1, 'a', (2,)]))")

    НЕДОПУСТИМЫЕ = ("{[1]: 2}", "{{1: 2}: 3}", "{ {1, 2} }", "{1, 2}.add([3])",
                    "{1: 2}.setdefault([1], 0)", "dict.fromkeys([[1]])", "hash([1])",
                    "{(1, [2]): 3}")

    def test_allowed_keys_still_work(self):
        for код in self.ДОПУСТИМЫЕ:
            r = выполнить(код)
            self.assertTrue(r.ok, "допустимый ключ отвергнут: %r (%s)" % (код, r.error))

    def test_disallowed_keys_are_refused(self):
        for код in self.НЕДОПУСТИМЫЕ:
            r = выполнить(код)
            self.assertFalse(r.ok, "недопустимый ключ прошёл: %r" % код)
            self.assertEqual(r.error.kind, ErrorKind.TYPE, код)


class АрностьSplitИStrip(unittest.TestCase):
    """Семейство strip/split молча глотало лишние аргументы, а `str.split` вдобавок ТЕРЯЛ
    maxsplit — то есть врал и на честном входе."""

    def test_extra_arguments_are_refused(self):
        for код in ("'abc'.strip('a', 'b')", "'abc'.lstrip('a', 'b')",
                    "'abc'.rstrip('a', 'b')", "'abc'.split('a', 1, 2)",
                    "b'abc'.strip(b'a', b'b')", "b'abc'.lstrip(b'a', b'b')",
                    "b'abc'.rstrip(b'a', b'b')"):
            r = выполнить(код)
            self.assertFalse(r.ok, "лишний аргумент проглочен: %r" % код)
            self.assertEqual(r.error.kind, ErrorKind.TYPE, код)

    def test_maxsplit_is_honoured(self):
        for код, ожидание in (("'a,b,c'.split(',', 1)", ["a", "b,c"]),
                              ("'a,b,c'.split(',', 0)", ["a,b,c"]),
                              ("'a,b,c'.split(',', 9)", ["a", "b", "c"]),
                              ("'a,b,c'.split(',')", ["a", "b", "c"]),
                              ("'a,b,c'.rsplit(',', 1)", ["a,b", "c"]),
                              ("b'a,b,c'.split(b',', 1)", [b"a", b"b,c"])):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало" % код)
            self.assertEqual(r.value, ожидание, код)

    def test_normal_use_unchanged(self):
        for код, ожидание in (("'abc'.strip('a')", "bc"), ("'abc'.lstrip()", "abc"),
                              ("'  a '.strip()", "a"), ("b'abc'.strip(b'a')", b"bc"),
                              ("'abc'.rstrip('c')", "ab")):
            r = выполнить(код)
            self.assertTrue(r.ok, "%r упало" % код)
            self.assertEqual(r.value, ожидание, код)


if __name__ == "__main__":
    unittest.main(verbosity=2)
