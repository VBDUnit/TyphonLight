# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Сообщения о конструкциях Python, которых в Typhon нет.

Все они отсутствуют ПО ПОСТРОЕНИЮ: язык умышленно сужен и лишён побочных эффектов,
и именно на этом держится безопасность. Раньше любая из них падала с «ожидался конец
строки» — сообщением, из которого нельзя понять ни что случилось, ни что делать.

Проверяется обе стороны: подсказка появляется там, где надо, и НЕ появляется там, где не надо.
Вторая половина важнее: эти слова не являются ключевыми для лексера, поэтому `class = 5` и
`def_count` обязаны продолжать работать ровно как работали.
"""

import unittest

from typhon_light import analyze
from typhon_light.errors import ErrorKind

from tests.correctness._langhelp import run_ty

BIG = 10 ** 7


class AbsentConstructMessages(unittest.TestCase):
    """Питоновские конструкции, которых в Typhon нет, обязаны объяснять себя.

    Раньше любая из них падала с «ожидался конец строки»: парсер видел два имени подряд и не
    понимал, что перед ним `def`. Для модели, пишущей код против Typhon, это разница между
    «сломалось непонятно почему» и «понял, пишу иначе»."""

    # ⚠ `del` УБРАН из этого списка (Light 0.6.8): оператор есть, проверяется в
    # `test_del_statement.py`.
    #
    # ⚠ `def`, `return` и `global` УБРАНЫ из этого списка: подпрограммы появились в языке.
    # Их поведение проверяется в `test_functions.py`, а здесь остались только те, которых
    # действительно нет.
    #
    # `return` и `global` вне функции по-прежнему отвергаются — но не как «конструкции нет»,
    # а с объяснением, где они уместны. Это проверяется отдельным тестом ниже.
    WORDS = ("lambda", "class", "import", "from", "try", "except", "finally",
             "raise", "with", "yield", "async", "await", "nonlocal", "assert")

    SAMPLES = ("lambda x: x", "class A:\n    1", "import math",
               "from math import sqrt", "try:\n    1", "except E:\n    1", "finally:\n    1",
               "raise E", "with f() as g:\n    1", "yield 5", "async def f():\n    1", "await x",
               "nonlocal g", "assert 1 == 1")

    def _fail(self, src):
        r = analyze(src, BIG)      # разбор — общая часть analyze и run, ошибка одна и та же
        self.assertFalse(r.ok, "ожидался отказ: %r" % src)
        # Отсутствующие конструкции теперь помечаются отдельным видом PYTHON_MISMATCH:
        # это правильный питоновский код, а не кривой текст. Признак к нему обязателен —
        # ради него вид и заводился.
        self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH,
                         "отсутствующая конструкция должна помечаться как расхождение "
                         "с Python, а не как %s" % r.error.kind)
        self.assertTrue(r.error.mismatch, "нет машинного признака расхождения: %r" % src)
        return r.error.message

    def test_functions_are_no_longer_absent(self):
        """Встречная проверка: `def` больше НЕ отсутствующая конструкция.

        Без неё список выше можно было бы сократить по ошибке, и мы перестали бы замечать,
        что конструкция пропала из языка."""
        r = analyze("def f(x):\n    return x", BIG)
        self.assertTrue(r.ok, "объявление функции снова отвергается")

    def test_return_and_global_outside_function_explain_themselves(self):
        """`return` и `global` вне функции — ошибка, но с ОБЪЯСНЕНИЕМ, где они уместны.

        Прежде это были «отсутствующие конструкции»; теперь они есть, просто не здесь, и
        сообщение обязано об этом сказать."""
        from typhon_light import run
        r = run("return 5", BIG, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIn("last expression", r.error.message)

        r = run("global g", BIG, DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIn("inside a function", r.error.message.lower())

    def test_every_word_explains_itself(self):
        """Каждый отказ называет конструкцию, объясняет причину и даёт замену.

        ⚠ Тексты ПО-АНГЛИЙСКИ, и это не вопрос вкуса: их читает языковая модель, которая
        работает в англоязычном контексте. Русский отказ посреди английского промпта она
        скорее сочтёт сбоем окружения, чем указанием."""
        self.assertEqual(len(self.WORDS), len(self.SAMPLES))
        for word, src in zip(self.WORDS, self.SAMPLES):
            message = self._fail(src)
            self.assertIn("`%s`" % word, message,
                          "сообщение не называет конструкцию: %r" % message)
            # причина названа одной из принятых формулировок
            self.assertTrue(any(mark in message for mark in
                                ("blocked here", "is blocked", "are blocked", "cannot")),
                            "сообщение не объясняет причину: %r" % message)
            self.assertGreater(len(message), 60, "сообщение слишком куцее: %r" % message)

    def test_every_refusal_carries_the_shared_note(self):
        """Приписка про язык — ОДНА И ТА ЖЕ во всех отказах: она сообщает, что это не
        полный Python, и одинакова, чтобы узнаваться с первого взгляда."""
        from typhon_light.lang.parser import _ЭТО_НЕ_PYTHON
        for src in self.SAMPLES:
            message = self._fail(src)
            self.assertIn(_ЭТО_НЕ_PYTHON, message,
                          "в отказе нет общей приписки про язык: %r" % message[:60])

    def test_the_note_is_not_duplicated_as_literal_text(self):
        """Приписка берётся из ОДНОГО места, а не вписывается текстом.

        Найдено при правке формулировки: `%`-форматирование дублировало её строкой, и после
        замены осталось бы со старой редакцией. Ровно то расхождение, ради предотвращения
        которого приписку и сделали общей."""
        import os
        корень = os.path.join(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))), "typhon_light")
        виноватые = []
        for каталог, папки, имена in os.walk(корень):
            папки[:] = [п for п in папки if п != "__pycache__"]
            for имя in имена:
                if not имя.endswith(".py"):
                    continue
                путь = os.path.join(каталог, имя)
                with open(путь, encoding="utf-8") as ф:
                    текст = ф.read()
                # объявление самой приписки — единственное законное место
                for кусок in ("Only what is listed", "Everything else is blocked"):
                    if кусок in текст and "_ЭТО_НЕ_PYTHON = (" not in текст:
                        виноватые.append(os.path.relpath(путь, корень))
                        break
        self.assertEqual(виноватые, [],
                         "приписка вписана текстом в %s — при правке формулировки эти "
                         "отказы останутся со старой" % виноватые)

    def test_the_reason_is_still_named(self):
        """Отказ по перерасходу называет причину и даёт рецепт: без причины агент чинит
        не то."""
        from typhon_light import run
        r = run("i=0\nwhile i<10**9:\n    i=i+1", 200_000,
                DANGER_run_in_current_process=True)
        self.assertFalse(r.ok)
        self.assertIn("too much work", r.error.message)
        self.assertTrue(any(м in r.error.message for м in ("Reduce", "reduce")),
                        "нет рецепта: %s" % r.error.message)

    def test_a_typo_is_still_a_typo(self):
        """Настоящая опечатка остаётся «not defined» — её нет и в Python.

        ⚠ ИЗМЕНЕНО эталоном, п. 8. Прежде здесь стояло и `getattr` — с доводом «пусть агент не
        отличает фильтр от опечатки». Решение отменено: о `getattr` или `next` сказать
        «name is not defined» — ЛОЖЬ, выдающая подмену, каждый питонист знает, что они
        определены. Встроенные имена Python теперь `blocked` — это проверяет
        `test_error_text_agent.ВстроенныеPython`. Здесь остаются только настоящие опечатки."""
        from typhon_light import run
        for исходник in ("нетТакогоИмени", "someUnknownName", "lenn"):
            r = run(исходник, BIG, DANGER_run_in_current_process=True)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.NAME,
                             "%r помечено как расхождение — опечатка должна остаться "
                             "опечаткой" % исходник)
            self.assertNotIn("blocked", r.error.message)

    def test_the_note_is_short_enough_to_be_read(self):
        """Приписка повторяется в КАЖДОМ отказе. Длинную модель начнёт пролистывать —
        ровно как блок «differs from PIL» в промптах фасадов."""
        from typhon_light.lang.parser import _ЭТО_НЕ_PYTHON
        self.assertLess(len(_ЭТО_НЕ_PYTHON), 220,
                        "приписка разрослась (%d символов) — её перестанут читать"
                        % len(_ЭТО_НЕ_PYTHON))

    def test_real_errors_are_not_blamed_on_the_language(self):
        """⚠ ОБРАТНАЯ СТОРОНА: настоящая ошибка НЕ должна помечаться расхождением.

        Пометить `python_mismatch` на код, неверный и в Python, хуже, чем не пометить
        вовсе: автор прочитает «в этом языке такого нет», пойдёт искать замену конструкции
        и не догадается, что просто не дописал имя параметра.

        Критерий однозначный и проверяемый: **если код неверен и в Python — это обычная
        ошибка.** Все случаи ниже дают в Python `SyntaxError`.

        Найдено проверкой уже после того, как я счёл часть Б готовой: я проверял только
        одну сторону — что расхождения помечаются, — и не проверял, что НЕ помечается
        лишнее."""
        неверно_и_в_python = [
            ("def f(*):\n    1", "звёздочка без имени параметра"),
            ("def f(**):\n    1", "двойная звёздочка без имени"),
            ("def f() ->:\n    1", "стрелка без типа"),
            ("x: = 1", "двоеточие без типа"),
            ("sum(x for)", "генератор без источника"),
            ("sum([1, 2)", "скобка не закрыта"),
            ("if 1\n    x = 1", "пропущено двоеточие"),
            ("f(1,,2)", "лишняя запятая"),
            ("x = 'abc", "незакрытая строка"),
            ("if 1:\nx = 1", "потерян отступ"),
        ]
        for исходник, что in неверно_и_в_python:
            # сначала убеждаемся, что оно ДЕЙСТВИТЕЛЬНО неверно в Python
            with self.assertRaises(SyntaxError, msg="%s: в Python это верно?" % что):
                compile(исходник, "<t>", "exec")
            r = analyze(исходник, BIG)
            self.assertFalse(r.ok, "%s: принято" % что)
            self.assertNotEqual(
                r.error.kind, ErrorKind.PYTHON_MISMATCH,
                "%s: настоящая ошибка помечена расхождением с Python. Автор пойдёт искать "
                "замену конструкции вместо того, чтобы дописать пропущенное" % что)

    def test_the_valid_python_form_next_to_it_IS_marked(self):
        """Встречная проверка к предыдущей.

        Без неё предыдущий тест можно было бы «починить», перестав помечать вообще всё.
        Здесь те же конструкции в ПРАВИЛЬНОЙ питоновской форме — они обязаны помечаться."""
        верно_в_python = [
            ("def f(*a):\n    1", "star-args"),
            ("def f() -> int:\n    1", "annotation"),
            ("x: int = 1", "annotation"),
        ]
        for исходник, признак in верно_в_python:
            compile(исходник, "<t>", "exec")      # в Python это верно
            r = analyze(исходник, BIG)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.PYTHON_MISMATCH,
                             "%r — верный питоновский код, обязан помечаться" % исходник)
            self.assertEqual(r.error.mismatch, признак)

    def test_missing_construct_is_marked_even_when_the_form_is_broken(self):
        """⚠ ВТОРАЯ ПОЛОВИНА КРИТЕРИЯ, и она обратна первой.

        Первый заход исходил из «помечаем то, что верно в Python». Перебор ВСЕХ признаков
        показал, что для половины конструкций это неверно.

        `class A` без двоеточия неверно и в Python — но классов здесь нет ВООБЩЕ. Сказав
        «допиши двоеточие», мы отправим автора дописывать то, что всё равно не заработает.

        Правильный критерий — **заработает ли код, если дописать пропущенное**:

            конструкции нет вообще        → пометка, даже если форма обрублена
            конструкция есть, форма кривая → обычная ошибка

        Для `def` работает вторая ветка (функции есть), для `class`/`with`/`try` — первая."""
        нет_вообще = [
            ("class A", "class"), ("class A:", "class"),
            ("with a", "with"), ("with a as", "with"),
            ("try:", "try"),
            ("from os import", "import"),
            ("async def", "async"),
            ("nonlocal 5", "nonlocal"),
            ("f = lambda x", "lambda"), ("f = lambda :", "lambda"),
        ]
        for исходник, признак in нет_вообще:
            # каждый из них НЕВЕРЕН и в Python — то есть первый критерий сказал бы «не
            # помечать», и это было бы ошибкой
            with self.assertRaises(SyntaxError, msg="%r: в Python это верно?" % исходник):
                compile(исходник, "<t>", "exec")
            r = analyze(исходник, BIG)
            self.assertFalse(r.ok)
            self.assertEqual(
                r.error.kind, ErrorKind.PYTHON_MISMATCH,
                "%r: конструкции нет вообще, дописывать синтаксис бессмысленно — "
                "обязана быть пометка, а не %s" % (исходник, r.error.kind))
            self.assertEqual(r.error.mismatch, признак)

    def test_type_names_are_now_ordinary_values(self):
        """⚠ Тест ПЕРЕВЁРНУТ: имена типов стали законными значениями.

        Раньше здесь проверялись ОТКАЗЫ: `x = none` отвергался с признаком `type-as-value`,
        и текст объяснял, что пустое значение зовётся `None`. Теперь типы — обычные
        значения, отказывать не в чем, и `x = none` присваивает ТИП.

        Путаница при этом никуда не делась — `none` по-прежнему легко перепутать с `None`.
        Отказа больше нет, поэтому предупреждение переехало в промпт языка; что оно там
        есть, сторожит `test_language_prompt.py`.

        Тест сохранён перевёрнутым, а не удалён: он следит, чтобы отказ не вернулся."""
        from typhon_light import run
        for имя in ("none", "decimal", "int", "list", "str", "bool", "range", "Pattern"):
            r = run("x = %s\nstr(x)" % имя, BIG, DANGER_run_in_current_process=True)
            self.assertTrue(r.ok, "`%s` в позиции значения отвергнуто: %s"
                            % (имя, None if r.ok else r.error.message[:70]))
            self.assertEqual(r.value, "<class '%s'>" % имя)

    def test_the_capitalised_names_still_work(self):
        """Значения, с которыми путают `none` и `decimal`, на месте."""
        from typhon_light import run
        self.assertIsNone(run("None", BIG, DANGER_run_in_current_process=True).value)
        self.assertEqual(run("str(Decimal('1.5'))", BIG,
                             DANGER_run_in_current_process=True).value, "1.5")
        # и они РАЗНЫЕ: тип не равен значению
        self.assertIs(run("none == None", BIG,
                          DANGER_run_in_current_process=True).value, False)

    def test_python_words_inside_data_do_not_trigger(self):
        """Ключевое слово внутри строки, комментария или имени — не конструкция."""
        безобидное = ["x = 'lambda'", "# lambda\nx = 1", "lambda_x = 5",
                      "class_name = 'a'", "d = {'try': 1}\nd['try']",
                      "x = 'import os'", "yield_value = 1"]
        for исходник in безобидное:
            r = analyze(исходник, BIG)
            self.assertTrue(r.ok, "%r отвергнуто, хотя это обычный код: %s"
                            % (исходник, None if r.ok else r.error.message[:60]))

    def test_no_text_claims_functions_do_not_exist(self):
        """⚠ Тексты писались ДО появления `def` и утверждали, что функций нет.

        Модель, объявившая `def`, увидевшая что он работает, и потом прочитавшая «функций
        нет», получила бы прямое противоречие — после чего перестала бы доверять отказам
        вообще. Правильно теперь так: функции есть, но они не значения."""
        from typhon_light.lang.parser import _ABSENT_CONSTRUCTS
        for ключ, (_, текст) in _ABSENT_CONSTRUCTS.items():
            низкий = текст.lower()
            self.assertNotIn("there are no functions", низкий,
                             "текст `%s` утверждает, что функций нет" % ключ)
            self.assertNotIn("functions do not exist", низкий,
                             "текст `%s` утверждает, что функций нет" % ключ)

    def test_messages_are_distinct_per_topic(self):
        # Разные конструкции — разные объяснения (у синонимов вроде import/from они совпадают
        # по существу, поэтому сверяем не поштучно, а по числу тем).
        messages = {self._fail(src).split(":", 1)[1].strip() for src in self.SAMPLES}
        self.assertGreaterEqual(len(messages), 10)

    def test_word_as_ordinary_name_still_works(self):
        # Главная опасность подсказки — ложные срабатывания. Эти слова НЕ являются ключевыми
        # для лексера, и код, который их так использует, обязан продолжать работать.
        for src, expected in (("class = 5\nclass", 5),
                              ("del = 7\ndel", 7),
                              ("try = 1\ntry + 1", 2),
                              ("lambda = 2\nlambda * 3", 6),
                              ("import = 4\nimport - 1", 3),
                              ("assert = 1\nassert if assert else 0", 1),
                              ("d = {'class': 3}\nd['class']", 3),
                              ("def_count = 5\ndef_count", 5),
                              ("lambda_x = 1\nlambda_x", 1)):
            self.assertEqual(run_ty(src), expected, "ложное срабатывание подсказки: %r" % src)

    def test_attribute_named_like_construct_is_untouched(self):
        self.assertEqual(run_ty("'abc'.upper()"), "ABC")
        self.assertEqual(run_ty("x = [3, 1]\nx.sort()\nx"), [1, 3])

    def test_ordinary_syntax_errors_unchanged(self):
        # Подсказка не должна перехватывать обычный синтаксический мусор.
        for src in ("1 +", "(1, 2", "x ===== 3", "if:\n    1"):
            r = analyze(src, BIG)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.SYNTAX)


if __name__ == "__main__":
    unittest.main(verbosity=2)
