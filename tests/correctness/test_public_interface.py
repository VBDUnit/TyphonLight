# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Публичный интерфейс: подстановка запуска процессов и объект параметров.

Оба механизма существуют ради ВЫЗЫВАЮЩЕГО, а не ради нас, поэтому и проверяются с его
стороны: только через то, что экспортировано, без единого импорта внутренних подмодулей.
Тест, лезущий в `typhon_light.pool.*`, доказывал бы, что механика есть, — но не то, что ею
можно пользоваться, не зная внутренностей.
"""

import asyncio
import unittest

import typhon_light
from typhon_light import TyphonLightRunParameters

ЗАПАС = 1_000_000


def _прогнать(корутина, таймаут=30.0):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


class ПодстановкаЗапускаДоступнаСнаружи(unittest.TestCase):

    def test_exported(self):
        for имя in ("set_process_io", "get_process_io", "ProcessIOMethods"):
            self.assertTrue(hasattr(typhon_light, имя), "%s не выведен наружу" % имя)
            self.assertIn(имя, typhon_light.__all__, "%s не в __all__" % имя)

    def test_own_implementation_works_through_public_api_only(self):
        """Суть первой правки: не «функция появилась», а «ею можно пользоваться».

        Здесь НЕТ ни одного импорта из `typhon_light.pool` — только то, что экспортировано.
        Раньше подставить свою реализацию можно было лишь импортом внутреннего подмодуля, а
        лезть во внутренности чужой библиотеки вызывающий справедливо не хочет: они могут
        поменяться без предупреждения."""

        class МойЗапуск(typhon_light.ProcessIOMethods):
            def __init__(self, настоящий):
                self.журнал = []
                self._н = настоящий

            async def spawn(self, command, env):
                self.журнал.append("spawn")
                return await self._н.spawn(command, env)

            async def write(self, h, data):
                self.журнал.append("write")
                return await self._н.write(h, data)

            async def read_stdout(self, h, n):
                return await self._н.read_stdout(h, n)

            async def read_stderr(self, h, n):
                return await self._н.read_stderr(h, n)

            def is_alive(self, h):
                return self._н.is_alive(h)

            async def kill(self, h):
                self.журнал.append("kill")
                return await self._н.kill(h)

        мой = МойЗапуск(typhon_light.get_process_io())
        typhon_light.set_process_io(мой)
        try:
            async def сценарий():
                r = await typhon_light.run_async("2 + 40", ЗАПАС)
                await typhon_light.aclose()
                return r
            r = _прогнать(сценарий(), 60)
            self.assertTrue(r.ok, "прогон через свою реализацию не удался")
            self.assertEqual(r.value, 42)
            self.assertIn("spawn", мой.журнал, "запуск пошёл мимо подставленной реализации")
            self.assertIn("write", мой.журнал, "передача задачи пошла мимо")
        finally:
            typhon_light.set_process_io(None)

    def test_none_restores_default(self):
        typhon_light.set_process_io(None)
        по_умолчанию = typhon_light.get_process_io()
        self.assertIsNotNone(по_умолчанию)
        self.assertTrue(typhon_light.run("1 + 1", ЗАПАС).ok)


class ПараметрыЗапуска(unittest.TestCase):

    def test_exported(self):
        self.assertIn("TyphonLightRunParameters", typhon_light.__all__)

    def test_run_accepts_object(self):
        p = TyphonLightRunParameters(source="40 + 2", serotonin=ЗАПАС)
        r = typhon_light.run(p)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_old_call_still_works(self):
        """Россыпь аргументов оставлена: у Light их четыре, и `run("2+2", 1_000_000)`
        читается лучше сборки объекта ради двух значений."""
        r = typhon_light.run("2 + 3", ЗАПАС)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 5)

    def test_object_is_immutable(self):
        p = TyphonLightRunParameters(source="1", serotonin=ЗАПАС)
        with self.assertRaises(AttributeError):
            p.source = "2"
        with self.assertRaises(AttributeError):
            p._serotonin = 5
        with self.assertRaises(AttributeError):
            del p._source

    def test_with_source_does_not_touch_original(self):
        первый = TyphonLightRunParameters(source="1 + 1", serotonin=ЗАПАС, timeout=42)
        второй = первый.with_source("40 + 2")
        self.assertEqual(первый.source, "1 + 1", "исходный объект испорчен")
        self.assertEqual(второй.source, "40 + 2")
        self.assertEqual(второй.serotonin, ЗАПАС, "настройки не перенеслись")
        self.assertEqual(второй.timeout, 42)
        self.assertEqual(typhon_light.run(второй).value, 42)

    def test_with_inputs_does_not_touch_original(self):
        первый = TyphonLightRunParameters(source="x", serotonin=ЗАПАС, inputs={"x": 1})
        второй = первый.with_inputs({"x": 2})
        self.assertEqual(первый.inputs, {"x": 1})
        self.assertEqual(второй.inputs, {"x": 2})

    def test_inputs_are_copied_in_and_out(self):
        """Без копии вызывающий, поправив свой словарь после сборки, изменил бы параметры
        задним числом — та самая беда, ради которой объект неизменяемый."""
        снаружи = {"x": 1}
        p = TyphonLightRunParameters(source="x", serotonin=ЗАПАС, inputs=снаружи)
        снаружи["x"] = 999
        self.assertEqual(p.inputs, {"x": 1}, "внешняя правка словаря изменила параметры")
        полученные = p.inputs
        полученные["x"] = 777
        self.assertEqual(p.inputs, {"x": 1}, "правка полученного словаря изменила параметры")


class КонструкторОтвергаетНесогласованное(unittest.TestCase):
    """Главное в классе: ошибка вылезает при СБОРКЕ, а не в середине прогона, когда воркер
    запущен и часть запаса потрачена."""

    def test_source_must_be_text(self):
        for плохой in (None, 42, [], {"a": 1}):
            with self.assertRaises(TypeError, msg="принят source=%r" % (плохой,)):
                TyphonLightRunParameters(source=плохой, serotonin=ЗАПАС)

    def test_zero_serotonin_is_allowed_like_in_run(self):
        """Класс не строже библиотеки: что принимает прямой вызов, принимает и объект."""
        p = TyphonLightRunParameters(source="2 + 3", serotonin=0)
        r = typhon_light.run(p)
        self.assertFalse(r.ok)
        self.assertEqual(str(r.error.kind), str(typhon_light.run("2 + 3", 0).error.kind),
                         "объект и россыпь дали разный исход на одном и том же запасе")

    def test_serotonin_is_checked_like_in_run(self):
        # Тем же кодом, что и при прямом вызове: иначе объект принял бы значение, которое
        # потом отвергнет транспорт, — и ошибка вылезла бы там, где мы её не ждём.
        # Ноль в список НЕ входит: он законен. `run("2+3", 0)` даёт честное выгорание, а не
        # отказ, и класс параметров не вправе быть строже самой библиотеки — иначе объект
        # отвергнет то, что прямой вызов принимает, и два пути разойдутся.
        for плохой in (-1, 2 ** 40, 1.5, "много"):
            with self.assertRaises((ValueError, TypeError),
                                   msg="принят serotonin=%r" % (плохой,)):
                TyphonLightRunParameters(source="1", serotonin=плохой)

    def test_inputs_must_be_mapping(self):
        for плохой in (42, "x", [1, 2]):
            with self.assertRaises(TypeError, msg="принят inputs=%r" % (плохой,)):
                TyphonLightRunParameters(source="1", serotonin=ЗАПАС, inputs=плохой)

    def test_timeout_must_be_positive_number(self):
        for плохой in (0, -1, "5", True):
            with self.assertRaises((TypeError, ValueError),
                                   msg="принят timeout=%r" % (плохой,)):
                TyphonLightRunParameters(source="1", serotonin=ЗАПАС, timeout=плохой)

    def test_timeout_with_in_process_is_rejected(self):
        """Несогласованное СОЧЕТАНИЕ, а не отдельное значение.

        Таймаут — сторож пула: снять зависшую задачу можно только убив процесс, а в текущем
        процессе убивать нечего. Молча проигнорировать нельзя — вызывающий будет уверен, что
        сторож стоит."""
        with self.assertRaises(ValueError) as cm:
            TyphonLightRunParameters(source="1", serotonin=ЗАПАС, timeout=5,
                                     DANGER_run_in_current_process=True)
        self.assertIn("timeout", str(cm.exception))

    def test_object_plus_loose_arguments_is_rejected(self):
        """Объект и россыпь одновременно — почти наверняка недосмотр: собрал параметры и по
        привычке дописал запас. Молча проигнорировать нельзя."""
        p = TyphonLightRunParameters(source="1", serotonin=ЗАПАС)
        with self.assertRaises(TypeError):
            typhon_light.run(p, ЗАПАС)

    def test_missing_serotonin_is_rejected(self):
        with self.assertRaises(TypeError):
            typhon_light.run("2 + 2")


class ОбъектВРаботе(unittest.TestCase):

    def test_in_current_process_via_object(self):
        p = TyphonLightRunParameters(source="2 + 3", serotonin=ЗАПАС,
                                     DANGER_run_in_current_process=True)
        self.assertEqual(typhon_light.run(p).value, 5)

    def test_inputs_via_object(self):
        p = TyphonLightRunParameters(source="x + 1", serotonin=ЗАПАС, inputs={"x": 41})
        r = typhon_light.run(p)
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, 42)

    def test_async_accepts_object(self):
        p = TyphonLightRunParameters(source="6 * 7", serotonin=ЗАПАС)

        async def сценарий():
            r = await typhon_light.run_async(p)
            await typhon_light.aclose()
            return r
        r = _прогнать(сценарий(), 60)
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)

    def test_async_rejects_in_process_flag(self):
        p = TyphonLightRunParameters(source="1", serotonin=ЗАПАС,
                                     DANGER_run_in_current_process=True)

        async def сценарий():
            return await typhon_light.run_async(p)
        with self.assertRaises(ValueError):
            _прогнать(сценарий(), 30)

    def test_repr_hides_inputs_and_trims_source(self):
        """В сообщении об ошибке нужен признак, а не весь текст. Входные данные не
        печатаются вовсе: там могут быть чужие секреты."""
        p = TyphonLightRunParameters(source="x = 1\n" * 50, serotonin=ЗАПАС,
                                     inputs={"пароль": "секрет"})
        текст = repr(p)
        self.assertNotIn("секрет", текст, "входные данные попали в repr")
        self.assertLess(len(текст), 200, "repr не обрезал длинный исходник")

    def test_equality_and_hash(self):
        a = TyphonLightRunParameters(source="1", serotonin=ЗАПАС)
        b = TyphonLightRunParameters(source="1", serotonin=ЗАПАС)
        c = a.with_source("2")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len({a, b}), 1, "равные объекты не схлопнулись в множестве")


if __name__ == "__main__":
    unittest.main(verbosity=2)
