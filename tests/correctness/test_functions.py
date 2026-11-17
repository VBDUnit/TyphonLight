# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Подпрограммы и наблюдение: тринадцать пунктов приёмки.

Ключевых три, и они помечены в коде:

**Пятый** — рекурсия с вложенным выражением в теле. Из-за него работа откладывалась: две
глубины, ограниченные порознь, а питоновский стек платит за их произведение. Четвёртый
пункт проверяет глубину при плоском теле и прошёл бы даже при неверной формуле; пятый не
пройдёт.

**Оба брать вплотную к порогу, а не с запасом.** Тест с запасом переживёт добавление кадров
при будущем рефакторинге и промолчит — будет выглядеть работающим, ничего не проверяя. Это
и есть замена дисциплины структурой: фраза в документации живёт до первого невнимательного
чтения, падающий тест — до починки.

**Десятый** отличает поток от накопления: если вывод приезжает только в конце, тест
провалится, а без него это незаметно — снаружи и то, и другое выглядит как «вывод пришёл».
"""

import asyncio
import time
import unittest

import typhon_light
from typhon_light import ErrorKind

ЗАПАС = 10_000_000


def _прогнать(корутина, таймаут=60.0):
    цикл = asyncio.new_event_loop()
    try:
        return цикл.run_until_complete(asyncio.wait_for(корутина, таймаут))
    finally:
        цикл.close()


def _выполнить(исходник, запас=ЗАПАС):
    return typhon_light.run(исходник, запас, DANGER_run_in_current_process=True)


class Подпрограммы(unittest.TestCase):

    def test_1_return_and_last_expression(self):
        """Пункт 1: возврат через `return` и без него.

        Без `return` значением становится последнее ВЫРАЖЕНИЕ — это уже конвенция языка
        (так же устроен скрипт целиком), и функция ей следует."""
        self.assertEqual(_выполнить("def f(x):\n    return x + 1\nf(41)").value, 42)
        self.assertEqual(_выполнить("def g():\n    7 * 6\ng()").value, 42)
        # `return` без значения даёт «ничего», как в Python
        self.assertIsNone(_выполнить("def h():\n    return\nh()").value)

    def test_2_calls_function_declared_below(self):
        """Пункт 2: функции собираются при разборе, ДО исполнения.

        Снимает целый класс ошибок «объявил внизу, позвал вверху»."""
        r = _выполнить("def a():\n    return b()\ndef b():\n    return 42\na()")
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, 42)

    def test_3_mutual_recursion(self):
        r = _выполнить("def a(n):\n    if n <= 0:\n        return 0\n    return b(n-1)\n"
                       "def b(n):\n    return a(n-1) + 1\na(6)")
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, 3)

    def test_4_recursion_at_the_edge_burns_out(self):
        """Пункт 4: у самого порога — ВЫГОРАНИЕ, а не питоновское исключение про рекурсию.

        Глубина берётся вплотную к пределу и НЕ зашита числом: предел зависит от цены
        уровня, и зашитое число пережило бы её изменение молча. Здесь порог ищется, а
        проверяется исход ЗА ним."""
        шаблон = ("def f(n):\n    if n <= 0:\n        return 0\n    return f(n-1)\nf(%d)")
        порог = _найти_порог(шаблон)
        self.assertGreater(порог, 5, "рекурсия не работает вовсе: порог %d" % порог)
        r = _выполнить(шаблон % (порог + 1))
        self.assertFalse(r.ok, "за порогом рекурсия обязана умирать")
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                         "умерло не выгоранием, а %s — значит пробит стек Python, и защита "
                         "по глубине не сработала" % r.error.kind)

    def test_5_recursion_with_nested_expression_burns_out(self):
        """⚠ ПУНКТ 5 — КЛЮЧЕВОЙ. То, из-за чего работа откладывалась.

        Две глубины ограничены порознь, а стек Python платит за их ПРОИЗВЕДЕНИЕ. Четвёртый
        пункт этого не поймает: при плоском теле произведения нет.

        Здесь тело содержит выражение вложенности двенадцать. Если бы глубины считались
        раздельно, каждая видела бы свою половину и обе сказали бы «дорого, но живём», —
        а стек бы пробило."""
        # ⚠ Вложенность даёт АРИФМЕТИКА, а не скобки: `((x))` парсер схлопывает, узлов от
        # группировки не остаётся, и проверка была бы пустой. Проверено замером: со
        # скобками предел тот же 22, с арифметикой падает до 11.
        шаблон = ("def f(n):\n    if n <= 0:\n        return 0\n    return "
                  + "1 + " * 12 + "f(n-1)" + "\nf(%d)")
        порог = _найти_порог(шаблон)
        self.assertGreater(порог, 2, "рекурсия с вложенным телом не работает вовсе")
        r = _выполнить(шаблон % (порог + 1))
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                         "рекурсия с вложенным выражением пробила стек вместо выгорания — "
                         "это ровно та беда, ради которой считается ОДНА глубина")

    def test_5b_deeper_nesting_lowers_the_limit(self):
        """Следствие одной глубины, принятое осознанно: чем тяжелее тело, тем ниже предел.

        Это правильно — рекурсия с тяжёлым телом опаснее рекурсии с лёгким, и раздельные
        счётчики как раз эту разницу скрывали бы."""
        плоское = "def f(n):\n    if n <= 0:\n        return 0\n    return f(n-1)\nf(%d)"
        # Арифметика, а не скобки — см. пояснение в пункте 5.
        тяжёлое = ("def f(n):\n    if n <= 0:\n        return 0\n    return "
                   + "1 + " * 25 + "f(n-1)" + "\nf(%d)")
        self.assertLess(_найти_порог(тяжёлое), _найти_порог(плоское),
                        "вложенность в теле не снижает предел рекурсии — значит глубины "
                        "снова считаются порознь")

    def test_6_assignment_is_local_unless_global(self):
        self.assertEqual(_выполнить("n = 1\ndef f():\n    n = 99\nf()\nn").value, 1)
        self.assertEqual(_выполнить("n = 1\ndef f():\n    global n\n    n = 99\nf()\nn").value, 99)

    def test_7_reading_local_before_assignment_gives_the_recipe(self):
        """Пункт 7: частая ошибка — снаружи `n = 0`, внутри `n = n + 1`.

        В Python это ловится `print`ом за секунды, здесь — никак, поэтому сообщение обязано
        давать РЕЦЕПТ, а не просто называть проблему."""
        r = _выполнить("n = 0\ndef f():\n    n = n + 1\n    return n\nf()")
        self.assertFalse(r.ok, "чтение локальной до присваивания молча вернуло значение")
        self.assertEqual(r.error.kind, ErrorKind.NAME)
        self.assertIn("global n", r.error.message, "в сообщении нет рецепта")
        self.assertIn("local variable", r.error.message)

    def test_8_function_name_without_parens(self):
        r = _выполнить("def f():\n    1\nf")
        self.assertFalse(r.ok)
        # Текст по-английски: отказы читает языковая модель. Плюс машинный признак —
        # `func-as-value`: хост по нему поймёт, что агент путает функцию со значением.
        self.assertIn("not a value", r.error.message)
        self.assertIn("f(...)", r.error.message, "в сообщении нет подсказки со скобками")
        self.assertEqual(r.error.mismatch, "func-as-value")

    def test_9_exec_def_goes_into_the_shared_table(self):
        """Пункт 9: функции только нулевого уровня, значит таблица ОДНА на прогон."""
        r = _выполнить('def f():\n    exec("def g():\\n    7")\n    return 1\nf()\ng()')
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, 7)


class ГраницыЯзыка(unittest.TestCase):
    """Правила из свода, которые легко потерять при правках."""

    def test_nested_def_is_rejected(self):
        r = _выполнить("def f():\n    def g():\n        1\n    1\nf()")
        self.assertFalse(r.ok, "вложенное объявление принято — а функции только нулевого уровня")

    def test_no_default_values_or_stars(self):
        for исходник in ("def f(x=1):\n    x", "def f(*a):\n    1", "def f(**k):\n    1"):
            r = _выполнить(исходник + "\n1")
            self.assertFalse(r.ok, "принято: %r" % исходник)
            # PYTHON_MISMATCH, а не SYNTAX: это правильный питоновский код, просто здесь
            # его нет. Хост по этому виду копит опыт агента.
            self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH)
            self.assertTrue(r.error.mismatch, "нет признака расхождения")

    def test_duplicate_parameter_is_rejected(self):
        # Иначе второй параметр молча затёр бы первый, и ошибка вылезла бы внутри тела,
        # далеко от причины.
        r = _выполнить("def f(a, a):\n    a\n1")
        self.assertFalse(r.ok)
        self.assertIn("duplicate argument", r.error.message)

    def test_return_annotation_explains_itself(self):
        r = _выполнить("def f() -> int:\n    1\n1")
        self.assertFalse(r.ok)
        self.assertIn("annotation", r.error.message.lower())
        self.assertEqual(r.error.mismatch, "annotation")

    def test_wrong_argument_count(self):
        r = _выполнить("def f(a, b):\n    a\nf(1)")
        self.assertFalse(r.ok)
        self.assertIn("takes 2 positional", r.error.message)

    def test_arguments_are_passed_by_reference(self):
        """Передача по ссылке, как в Python: копирование сделало бы функции бесполезными
        для списков. Оговорка «всё передаётся по значению» — про границу с вызывающим."""
        r = _выполнить("x = [1]\ndef f(a):\n    a.append(2)\nf(x)\nlen(x)")
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, 2)

    def test_exit_from_inside_function_ends_the_script(self):
        """`exit` завершает ВЕСЬ скрипт, `return` — только вызов. Разница неочевидна и
        проговорена в промпте языка."""
        self.assertEqual(_выполнить("def f():\n    exit(7)\nf()\n999").value, 7)


class Наблюдение(unittest.TestCase):

    def test_print_collects_into_result(self):
        r = _выполнить('print("шаг 1")\nprint("шаг 2")\n42')
        self.assertTrue(r.ok)
        self.assertEqual(r.value, 42)
        self.assertEqual(r.output, ["шаг 1\n", "шаг 2\n"])

    def test_output_survives_an_error(self):
        """Печать до точки сбоя отдаётся и при ошибке — именно тогда она нужнее всего."""
        r = _выполнить('print("до падения")\n1 // 0')
        self.assertFalse(r.ok)
        self.assertEqual(r.output, ["до падения\n"])

    def test_10_output_arrives_while_the_script_is_still_running(self):
        """⚠ ПУНКТ 10 — КЛЮЧЕВОЙ. Отличает поток от накопления.

        Если вывод приезжает только в конце, тест провалится. Без этой проверки разницу не
        увидеть: снаружи и то, и другое выглядит как «вывод пришёл»."""
        исходник = ('i = 0\nwhile i < 3:\n    print("шаг " + str(i))\n'
                    '    j = 0\n    while j < 40000:\n        j = j + 1\n    i = i + 1\n42')

        async def сценарий():
            начало = time.monotonic()
            метки = []
            r = await typhon_light.run_async(
                исходник, ЗАПАС,
                on_output=lambda т: метки.append(time.monotonic() - начало))
            await typhon_light.aclose()
            return r, метки, time.monotonic() - начало

        r, метки, всего = _прогнать(сценарий(), 90)
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(len(метки), 3, "пришло не три куска вывода: %r" % метки)
        self.assertLess(метки[0], всего * 0.6,
                        "первый вывод пришёл в конце прогона (%.2f из %.2f с) — это "
                        "накопление, а не поток" % (метки[0], всего))
        self.assertLess(метки[0], метки[-1],
                        "все куски пришли одновременно — значит накопились и приехали разом")
        self.assertEqual(r.output, ["шаг 0\n", "шаг 1\n", "шаг 2\n"],
                         "накопленное не доехало в результате")

    def test_11_script_output_is_distinguishable_from_diagnostics(self):
        """Пункт 11: рамки на месте — вывод скрипта не смешивается с диагностикой воркера.

        Проверяется на самом разборщике: он обязан отделить кадры от постороннего текста,
        что бы в этом тексте ни было."""
        from typhon_light.pool import output as вывод_мод
        поток = (b"traceback line\n" + вывод_мод.упаковать("печать скрипта\n")
                 + b"MemoryError\n" + вывод_мод.упаковать("вторая\n"))
        куски, диагностика, остаток = вывод_мод.разобрать(поток)
        self.assertEqual(куски, ["печать скрипта\n", "вторая\n"])
        self.assertIn(b"traceback line", диагностика)
        self.assertIn(b"MemoryError", диагностика)
        self.assertEqual(остаток, b"")

    def test_11b_frame_survives_a_forged_marker_inside_output(self):
        """Скрипт может напечатать что угодно, включая сам маркер: читатель берёт ровно
        заявленное число байт и содержимое не разбирает."""
        from typhon_light.pool import output as вывод_мод
        коварное = "\x1eTYPO00000005\x1eобман\n"
        куски, _, остаток = вывод_мод.разобрать(вывод_мод.упаковать(коварное))
        self.assertEqual(куски, [коварное], "подделанный маркер разорвал кадр")
        self.assertEqual(остаток, b"")

    def test_11c_torn_frame_waits_for_the_rest(self):
        """Кадр может прийти разорванным: остаток надо оставить до следующего чтения."""
        from typhon_light.pool import output as вывод_мод
        целый = вывод_мод.упаковать("сообщение\n")
        куски, _, остаток = вывод_мод.разобрать(целый[:10])
        self.assertEqual(куски, [], "неполный кадр принят за целый")
        куски, _, остаток = вывод_мод.разобрать(остаток + целый[10:])
        self.assertEqual(куски, ["сообщение\n"])

    def test_12_printing_is_cheap_in_small_doses_and_deadly_in_bulk(self):
        """Пункт 12: печатать точечно можно, залить мегабайтами нельзя."""
        self.assertTrue(_выполнить('print("x" * 1000)\n1').ok, "тысяча символов не прошла")
        r = _выполнить('print("x" * 900000)\n1')
        self.assertFalse(r.ok, "почти мегабайт печати прошёл — цена слишком мягкая")
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_12b_many_small_prints_cost_like_one_big(self):
        """Цена берётся от НАКОПЛЕННОГО объёма: иначе тысяча мелких печатей обошлась бы
        дешевле одной большой того же размера, и предел обходился бы дроблением."""
        одна = _выполнить('print("x" * 3000)\n1')
        много = _выполнить('i = 0\nwhile i < 100:\n    print("x" * 30)\n    i = i + 1\n1')
        self.assertTrue(одна.ok and много.ok)
        цена_одной = ЗАПАС - одна.serotonin_remaining
        цена_многих = ЗАПАС - много.serotonin_remaining
        # Дробление не должно давать выигрыша в разы; цикл добавляет своё, поэтому сверху
        # сравнение свободное, а снизу — строгое.
        self.assertGreater(цена_многих, цена_одной * 0.5,
                           "дробление печати обошлось вдвое дешевле — предел обходится")


class ВозвратЗначений(unittest.TestCase):
    """Пункт 13: на регрессию. Работало и раньше — следим, чтобы не сломалось."""

    def test_bytes_tuple_list_come_back(self):
        for исходник, ждём in (('b"abc"', b"abc"),
                               ('(b"abc", "png")', (b"abc", "png")),
                               ('[b"a", b"b"]', [b"a", b"b"])):
            r = _выполнить(исходник)
            self.assertTrue(r.ok, "%s: %s" % (исходник, None if r.ok else r.error.message))
            self.assertEqual(r.value, ждём)

    def test_function_can_return_bytes(self):
        # Литерал байтов только из ASCII — таково правило языка; кириллица требует \xHH.
        r = _выполнить('def f():\n    return b"data"\nf()')
        self.assertTrue(r.ok, None if r.ok else r.error.message)
        self.assertEqual(r.value, b"data")


class ЗаписьНаружу(unittest.TestCase):
    """`+=` и моржовый оператор пишут так же, как обычное присваивание: под `global` — во
    внешнюю переменную, без него — в локальную. Ожидания сверяются с Python."""

    СЛУЧАИ = [
        "n = 0\ndef bump():\n    global n\n    n += 1\nbump()\nbump()\nрезультат = n",
        "n = 0\ndef g():\n    global n\n    (n := 7)\ng()\nрезультат = n",
        "s = 'a'\ndef g():\n    global s\n    s *= 3\ng()\nрезультат = s",
        "def g():\n    (m := 7)\n    return m\nрезультат = g()",
        "def g():\n    r = [y for y in range(3) if (last := y) > 0]\n    return last\nрезультат = g()",
        "n = 10\ndef g():\n    k = 1\n    k += n\n    return k\nрезультат = g()",
        # из письма TyphonHeavy: локальная, параметр — внешняя не тронута
        "x = 100\ndef f():\n    x = 1\n    x += 1\n    return x\nрезультат = [f(), x]",
        "x = 5\ndef f(x):\n    x *= 3\n    return x\nрезультат = [f(2), x]",
    ]

    def test_matches_python(self):
        for исходник in self.СЛУЧАИ:
            with self.subTest(исходник=исходник):
                пространство = {}
                exec(исходник, пространство)
                r = _выполнить(исходник + "\nрезультат")
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, пространство["результат"])

    ЛОКАЛЬНЫЕ = [
        # имя присваивается ниже по телу — значит, оно локальное, и чтение до присваивания
        # даёт ошибку, а не тихо читает внешнее
        "n = 5\ndef g():\n    n += 1\n    return n\ng()",
        "a = 1\ndef g():\n    x = a\n    a, b = 2, 3\n    return x\ng()",
        "a = 1\ndef g():\n    x = a\n    for a, b in [(1, 2)]:\n        pass\n    return x\ng()",
        "a = 1\ndef g():\n    x = a\n    if (a := 5):\n        pass\n    return x\ng()",
    ]

    def test_assigned_below_is_local(self):
        for исходник in self.ЛОКАЛЬНЫЕ:
            with self.subTest(исходник=исходник):
                with self.assertRaises(UnboundLocalError):
                    exec(исходник, {})
                r = _выполнить(исходник)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind, ErrorKind.NAME)
                self.assertIn("global", r.error.message)


class ПлатаЗаТелоФункции(unittest.TestCase):
    """Работа, которую вызов делает над ТЕЛОМ функции, оплачивается на каждом повторе.

    Два пути, где размер работы задан телом, а не тем, что вызов исполняет:
    сбор имён, которым тело присваивает (повторяется для каждой новой функции, а `def` в
    цикле создаёт новую на каждом проходе), и множество локальных, которое собирается на
    каждый вызов. Без платы функция с тысячами присваиваний после `return` в первой строке
    молотила бы тысячи шагов за копейки на повтор.

    Проверяется разность расхода на двух размерах тела: она обязана расти с числом повторов,
    а не только с длиной исходника (длину оплачивает разбор один раз)."""

    ПОВТОРОВ = 40

    def _расход(self, исходник):
        r = _выполнить(исходник, 200_000_000)
        self.assertTrue(r.ok, r.error)
        return 200_000_000 - r.serotonin_remaining

    def _тело(self, n, отступ):
        return "\n".join("%sa%d = 1" % (отступ, i) for i in range(n))

    def test_redefinition_in_loop_pays_for_body(self):
        def исходник(n):
            return ("i = 0\nwhile i < %d:\n    def f():\n        return 1\n%s\n    f()\n    i += 1\n"
                    % (self.ПОВТОРОВ, self._тело(n, "        ")))
        мало, много = 50, 550
        разница = self._расход(исходник(много)) - self._расход(исходник(мало))
        self.assertGreaterEqual(разница, (много - мало) * self.ПОВТОРОВ)

    def test_each_call_pays_for_locals(self):
        def исходник(n):
            return ("def f():\n    return 1\n%s\ni = 0\nwhile i < %d:\n    f()\n    i += 1\n"
                    % (self._тело(n, "    "), self.ПОВТОРОВ))
        мало, много = 50, 550
        разница = self._расход(исходник(много)) - self._расход(исходник(мало))
        self.assertGreaterEqual(разница, (много - мало) * self.ПОВТОРОВ)


def _найти_порог(шаблон, верх=200):
    """Наибольшая глубина рекурсии, которая ещё проходит.

    Ищется, а не зашивается числом: предел зависит от цены уровня, и зашитое число пережило
    бы её изменение молча — тест выглядел бы работающим, ничего не проверяя."""
    низ = 0
    while низ < верх:
        n = (низ + верх + 1) // 2
        if _выполнить(шаблон % n).ok:
            низ = n
        else:
            верх = n - 1
    return низ


if __name__ == "__main__":
    unittest.main(verbosity=2)
