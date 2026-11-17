# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Промпт языка не может отстать от кода.

Суть проверяемого свойства: списки имён в промпте собираются из ТЕХ ЖЕ белых списков, по
которым язык решает, что существует. Отсюда двусторонняя гарантия — имя в промпте значит,
что оно вызывается; вызывается значит, что оно в промпте.

Проверяется это не чтением текста, а **подсовыванием фиктивных имён в реестры**: если
промпт собирается машинно, фиктивный модуль появится в нём без единой правки текста. Если
кто-то однажды заменит сборку на рукописный список, эти тесты покраснеют — а тихо разойтись
с кодом, как было с `math`, промпт больше не сможет.
"""

import re
import unittest

import typhon_light
from typhon_light import builtins as B
from typhon_light.values import DANGER_math as M
from typhon_light.values import DANGER_regex as R


def _блок_встроенных(текст):
    """Только блок со списком встроенных: `hash` встречается и в прозе про синусный хеш,
    поэтому искать по всему тексту нельзя — проверка ложно зеленела бы."""
    начало = текст.index("## BUILT-IN")
    конец = текст.index("MODULES:")
    return текст[начало:конец]


def _есть_имя(блок, имя):
    return re.search(r"(?<![\w.])" + re.escape(имя) + r"(?![\w])", блок) is not None


class ПромптСобираетсяИзБелыхСписков(unittest.TestCase):

    def test_every_builtin_is_listed(self):
        блок = _блок_встроенных(typhon_light.get_language_prompt())
        пропало = sorted(и for и in B._REGISTRY if not _есть_имя(блок, и))
        self.assertEqual(пропало, [], "встроенные, которых нет в промпте: %s" % пропало)

    def test_every_module_member_is_listed(self):
        текст = typhon_light.get_language_prompt()
        пропало = []
        for имя in list(M._DISPATCH) + list(M._CONSTS):
            if "math." + имя not in текст:
                пропало.append("math." + имя)
        for имя in R._RE_DISPATCH:
            if "tre." + имя not in текст:
                пропало.append("tre." + имя)
        self.assertEqual(пропало, [], "члены модулей, которых нет в промпте: %s" % пропало)

    def test_every_static_is_listed(self):
        текст = typhon_light.get_language_prompt()
        пропало = ["%s.%s" % (т, м) for т in B._STATICS for м in B._STATICS[т]
                   if "%s.%s" % (т, м) not in текст]
        self.assertEqual(пропало, [], "статики, которых нет в промпте: %s" % пропало)


class ПромптНеМожетОтстать(unittest.TestCase):
    """Ключевые тесты задачи. Каждый добавляет фиктивное имя в реестр и требует, чтобы оно
    появилось в промпте БЕЗ правки текста промпта."""

    def test_fake_module_appears(self):
        B._MODULES["фиктивныймодуль"] = object()
        try:
            текст = typhon_light.get_language_prompt()
            self.assertIn("фиктивныймодуль", текст,
                          "модуль добавлен в _MODULES, но не появился в промпте — "
                          "значит список модулей где-то зашит текстом")
            # Модуль, устройство которого неизвестно, обязан попасть с ПОМЕТКОЙ, а не молча:
            # пишущий хотя бы узнает, что модуль есть, а мы увидим пометку и допишем разбор.
            #
            # Ищем в строке ПРО ЭТОТ модуль, схлопнув переносы: текст переносится по ширине,
            # и фраза может разорваться в любом месте. Первая версия проверки жонглировала
            # заменами пробелов и проходила случайно.
            одной_строкой = " ".join(текст.split())
            место = одной_строкой.index("`фиктивныймодуль`**")
            про_него = одной_строкой[место:место + 200]
            self.assertIn("does not yet list its members", про_него,
                          "неизвестный модуль попал в промпт без пометки")
        finally:
            del B._MODULES["фиктивныймодуль"]

    def test_fake_builtin_appears(self):
        B._REGISTRY["фиктивнаяВстройка"] = lambda *a: None
        try:
            self.assertIn("фиктивнаяВстройка", typhon_light.get_language_prompt())
        finally:
            del B._REGISTRY["фиктивнаяВстройка"]

    def test_fake_math_function_appears(self):
        M._DISPATCH["фиктивнаяМатФункция"] = lambda *a: None
        try:
            self.assertIn("math.фиктивнаяМатФункция", typhon_light.get_language_prompt())
        finally:
            del M._DISPATCH["фиктивнаяМатФункция"]

    def test_fake_static_appears(self):
        B._STATICS["фиктивныйТип"] = {"фиктивныйМетод": lambda *a: None}
        try:
            self.assertIn("фиктивныйТип.фиктивныйМетод", typhon_light.get_language_prompt())
        finally:
            del B._STATICS["фиктивныйТип"]

    def test_removed_builtin_disappears(self):
        """Обратная сторона: убрали из реестра — исчезло из промпта."""
        убранное = B._REGISTRY.pop("hash")
        try:
            блок = _блок_встроенных(typhon_light.get_language_prompt())
            self.assertFalse(_есть_имя(блок, "hash"),
                             "`hash` убран из _REGISTRY, но остался в списке промпта")
        finally:
            B._REGISTRY["hash"] = убранное


class ТекстСодержитТоЧтоНужно(unittest.TestCase):
    """Проверки на рукописную часть. Они грубые — по наличию ключевых фраз, — но ловят
    главное: удаление врезки про модули или предупреждения про hash."""

    def setUp(self):
        self.текст = typhon_light.get_language_prompt()

    def test_modules_warning_is_present_and_early(self):
        # Врезка стоит СРАЗУ после списка модулей, а не в конце: цепочка «импорта нет →
        # значит модулей нет» выглядит безупречно, пока кто-нибудь не скажет обратное
        # прямым текстом. В конце длинного текста она проскальзывает.
        self.assertIn("built-in virtual modules", self.текст)
        доля = self.текст.index("built-in virtual modules") / len(self.текст)
        self.assertLess(доля, 0.5,
                        "врезка про модули уехала во вторую половину текста (%.2f)" % доля)

    def test_hash_warning_and_working_constant(self):
        # И предупреждение, и рабочая замена: без константы совет бесполезен.
        self.assertIn("will NOT do", self.текст)
        self.assertIn("12.9898", self.текст)

    def test_types_section_exists_and_warns_about_lowercase_names(self):
        """Типы — значения, и промпт обязан это сказать.

        Отдельно — предупреждение про `none` и `decimal`. Раньше про них говорил ОТКАЗ:
        `x = none` отвергался, и текст объяснял, что пустое значение зовётся `None`. Теперь
        это законное значение (тип), отказывать не в чем — а спутать по-прежнему легко.

        Предупреждение переехало сюда, и это единственное место, где о нём скажут."""
        self.assertIn("TYPES ARE VALUES", self.текст)
        self.assertIn("isinstance(x, int)", self.текст)
        self.assertIn("type(x) == int", self.текст)
        # строковой формы в промпте больше нет
        self.assertNotIn('isinstance(x, "int")', self.текст)
        self.assertNotIn("isinstance(x, 'int')", self.текст)
        # предупреждение про строчные имена
        self.assertIn("capital N", self.текст, "нет предупреждения про `none` и `None`")
        self.assertIn("capital D", self.текст, "нет предупреждения про `decimal`")
        # Как тип едет наружу, промпт НЕ говорит: префикс — дело хоста.
        self.assertNotIn("typhon_int", self.текст)

    def test_every_type_name_is_listed_in_the_prompt(self):
        """Список имён типов в промпте — полный.

        Собран из кода: имя, которого там нет, пишущий не угадает."""
        from typhon_light.values.DANGER_types import ИМЕНА
        # `tre` и `math` заняты модулями — они в промпте как модули, а не как типы
        for имя in ИМЕНА:
            if имя in ("tre", "math"):
                continue
            self.assertIn(имя, self.текст, "тип `%s` не назван в промпте" % имя)

    def test_prompt_keeps_all_three_consequences(self):
        """Три следствия остаются: они и есть то, что нужно пишущему. С 0.6.10 — как советы
        по скорости, без слов о цене (письмо модулей 12.11)."""
        self.assertIn("Deep nesting is slow", self.текст)
        self.assertIn("Size matters too", self.текст)
        self.assertIn("nothing done before it comes back", self.текст)

    def test_prompt_says_ordinary_work_has_room(self):
        """⚠ Оговорка ОБЯЗАТЕЛЬНА, иначе получим обратный эффект.

        Модель, прочитавшая «работа ограничена» без неё, начнёт микрооптимизировать обычный
        код: сокращать циклы, лепить всё в одно выражение, избегать промежуточных
        переменных. Выйдет код хуже и вложенность больше — ровно то, что дорого."""
        self.assertIn("plenty to spare", self.текст)
        self.assertIn("Do not", self.текст)
        self.assertIn("micro-optimise", self.текст)

    def test_tre_is_not_described_as_plain_re(self):
        # «behaves like Python's re» — преуменьшение: у tre есть атомарные группы и
        # притяжательные кванторы, то есть защита от катастрофического бэктрекинга.
        self.assertIn("MORE THAN THE STANDARD `RE`", self.текст.upper())
        for конструкция in ("(?>", "a++", "(?R)", "(?1)"):
            self.assertIn(конструкция, self.текст,
                          "конструкция %s не описана" % конструкция)

    def test_no_heavy_only_concepts(self):
        # В Light нет фасадов, кастомных объектов и трассировки — упоминать их нельзя.
        низкий = self.текст.lower()
        for чужое in ("facade", "handle", "custom object", "trace", "picture.to_png"):
            self.assertNotIn(чужое, низкий,
                             "в промпте Light упомянуто чужое понятие: %s" % чужое)

    def test_decimal_cap_comes_from_config(self):
        from typhon_light.values import DANGER_decimal as D
        self.assertIn(str(D.CAP), self.текст,
                      "предел точности Decimal должен браться из кода, а не вписываться")


from typhon_light.evaluator import __run_internal as прогон


class ПодачаКакУHeavy(unittest.TestCase):
    """Письмо модулей 12.11, норма канона v26.195: «это Python, запрещено всё, кроме».

    Природу языка агенту не называют, с Python не противопоставляют, о цене, пределе и
    счётчике не говорят — из этого агент выводит расходуемый счётчик. Про предел — одна фраза
    про общий сервер. Тот же список слов стоит в сторожe текстов ошибок (`error_text_lint`)."""

    ЗАПРЕТНЫЕ = ("small language", "subset of python", "this language", "the language",
                 "typhon", "as in python", "python's", "language prompt", "language description",
                 "cost", "price", "pay", "limit", "budget", "expensive")

    def setUp(self):
        self.текст = typhon_light.get_language_prompt()

    def test_opens_as_python(self):
        self.assertTrue(self.текст.startswith("# PYTHON IN THIS ENVIRONMENT"))
        self.assertIn("You are writing a Python script. In this environment everything is "
                      "forbidden except what is", self.текст.replace("\n", " "))

    def test_one_phrase_about_the_bound(self):
        self.assertIn("As on any shared server", self.текст)

    def test_no_forbidden_words(self):
        низкий = self.текст.lower()
        for слово in self.ЗАПРЕТНЫЕ:
            with self.subTest(слово=слово):
                self.assertNotIn(слово, низкий)

    def test_error_texts_from_letter(self):
        from typhon_light.lang.parser import _ЭТО_НЕ_PYTHON
        self.assertEqual(_ЭТО_НЕ_PYTHON, "Only what is listed in your instructions is allowed "
                                         "here; everything else is blocked in this environment.")
        r = прогон("x = true", 1_000_000)
        self.assertFalse(r.ok)
        self.assertIn("name 'true' is not defined: the constant is spelled `True`", r.error.message)

    def test_blocked_texts_carry_no_forbidden_words(self):
        # Отказы, которые агент получает чаще всего, — через тот же список слов.
        for код in ("import os", "lambda: 1", "raise 1", "for x in []:\n    pass\nelse:\n    pass",
                    "x = true", "x = null", "Decimal('NaN5')", "isinstance(1, 'int')"):
            with self.subTest(код=код):
                r = прогон(код, 1_000_000)
                self.assertFalse(r.ok)
                низкий = r.error.message.lower()
                for слово in self.ЗАПРЕТНЫЕ:
                    self.assertNotIn(слово, низкий)


class ОбещанноеРаботает(unittest.TestCase):
    """Обещать несуществующее хуже, чем промолчать: читатель напишет по обещанию и получит
    отказ на середине скрипта. Поэтому каждая конструкция, вписанная в текст руками,
    проверяется ЗАПУСКОМ."""

    ЗАПАС = 3_000_000

    def _значение(self, исходник):
        r = typhon_light.run(исходник, self.ЗАПАС, DANGER_run_in_current_process=True)
        self.assertTrue(r.ok, "обещанное в промпте не работает: %r → %s"
                        % (исходник, None if r.ok else r.error.message[:60]))
        return r.value

    def test_pcre_constructs_run(self):
        self.assertEqual(self._значение('tre.findall("(?>a+)b", "aaab")'), ["aaab"])
        self.assertEqual(self._значение('tre.findall("a++b", "aaab")'), ["aaab"])
        self.assertEqual(self._значение('tre.findall("a*+b", "aaab")'), ["aaab"])
        self.assertEqual(self._значение('tre.findall("a?+b", "ab")'), ["ab"])
        self.assertEqual(self._значение('tre.findall("(a)?(?(1)b|c)", "ab")'), ["a"])
        self.assertTrue(self._значение('tre.match("a(?R)?z", "aazz") is not None'))
        self.assertTrue(self._значение('tre.match("(a)(?1)", "aa") is not None'))

    def test_re_level_constructs_run(self):
        self.assertEqual(self._значение('tre.match("(?P<x>a)", "a").group("x")'), "a")
        self.assertEqual(self._значение('tre.findall("a(?=b)", "ab ac")'), ["a"])
        self.assertEqual(self._значение('tre.findall("(?<=a)b", "ab")'), ["b"])
        self.assertEqual(self._значение('tre.findall("(?i)A", "aA")'), ["a", "A"])
        self.assertEqual(self._значение('tre.findall("a{2,3}", "aaaa")'), ["aaa"])

    def test_sine_hash_actually_scatters(self):
        # Ровно тот пример, что стоит в промпте, с тем же ожидаемым выводом.
        ровно = self._значение("[hash(i) % 100 for i in range(6)]")
        self.assertEqual(ровно, [0, 1, 2, 3, 4, 5], "пример про бесполезность hash устарел")
        разбросано = self._значение(
            "[int(math.sin(i * 12.9898) * 43758.5453) % 100 for i in range(6)]")
        self.assertEqual(разбросано, [0, 79, 84, 97, 28, 88],
                         "пример синусного хеша в промпте не воспроизводится")

    def test_language_features_run(self):
        self.assertTrue(self._значение("0 < 5 < 10"))                     # цепочка
        self.assertEqual(self._значение("'abcdef'[::-1]"), "fedcba")      # срез с шагом
        self.assertEqual(self._значение("{k: k*2 for k in range(3)}"), {0: 0, 1: 2, 2: 4})
        self.assertEqual(self._значение("x=5\nf'{x:>6}'"), "     5")
        self.assertEqual(self._значение("счёт = 5\nсчёт * 2"), 10)        # кириллица
        self.assertEqual(self._значение("if (n := 5) > 3:\n    y = n\ny"), 5)  # walrus
        self.assertEqual(self._значение("5 & 3"), 1)                      # битовые
        self.assertEqual(self._значение("eval('2+3')"), 5)

    def test_possessive_really_defends_against_backtracking(self):
        """Главное обещание раздела про `tre`, и его нельзя оставить непроверенным.

        Промпт советует притяжательную форму как защиту от катастрофического бэктрекинга.
        Если бы совет был неверен, читатель написал бы уязвимую регулярку, будучи уверен в
        обратном — хуже, чем не советовать вовсе."""
        злой = typhon_light.run('tre.findall("(a+)+b", "a"*24)', self.ЗАПАС,
                                DANGER_run_in_current_process=True)
        self.assertFalse(злой.ok, "`(a+)+b` перестал взрываться — совет потерял смысл")

        for безопасный in ('tre.findall("(?>a+)+b", "a"*24)', 'tre.findall("a++b", "a"*24)'):
            r = typhon_light.run(безопасный, self.ЗАПАС, DANGER_run_in_current_process=True)
            self.assertTrue(r.ok, "обещанная защита не работает: %s" % безопасный)

    def test_absent_constructs_explain_themselves(self):
        # Промпт обещает, что сообщения об отсутствующем подсказывают замену. Проверяем на
        # тех конструкциях, которые он перечисляет как отсутствующие.
        # `def` из списка УБРАН: подпрограммы появились в языке, и отвергать их больше
        # незачем. Их поведение проверяется в `test_functions.py`.
        for исходник, слово in (("f = lambda x: x", "lambda"),
                                ("with x:\n    pass", "with"),
                                ("class A:\n    pass", "class")):
            r = typhon_light.run(исходник, self.ЗАПАС, DANGER_run_in_current_process=True)
            self.assertFalse(r.ok)
            self.assertIn(слово, r.error.message,
                          "сообщение не называет конструкцию: %s" % r.error.message[:50])

    def test_statics_run(self):
        self.assertEqual(self._значение("float.fromhex('0x1.8p+0')"), 1.5)
        self.assertEqual(self._значение("dict.fromkeys([1,2])"), {1: None, 2: None})
        self.assertTrue(self._значение("str.maketrans('a','z') is not None"))
        self.assertTrue(self._значение("bytes.maketrans(b'a',b'z') is not None"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
