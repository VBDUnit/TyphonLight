# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Статический анализ имён: typhon_light.analyze (здесь — в текущем процессе, ядро _analyze_internal).

Проверяем: чтения/записи, исключение присвоенных и локальных из free, вычет встроенных/модулей,
рекурсию в литеральный eval/exec, флаг uses_dynamic на вычисляемой строке, ошибки разбора.
Проброс через настоящий процесс — в test_integration_process.
"""

import unittest

import typhon_light

from typhon_light.analyze import _analyze_internal as analyze
from typhon_light.errors import ErrorKind

BIG = 10 ** 7


class TestAnalyze(unittest.TestCase):

    def _r(self, src):
        r = analyze(src, BIG)
        self.assertTrue(r.ok, "ожидался успешный анализ: %r" % (r.error and r.error.kind))
        return r

    def test_basic_free(self):
        r = self._r("x + y")
        self.assertEqual(r.free, frozenset({"x", "y"}))
        self.assertEqual(r.reads, frozenset({"x", "y"}))
        self.assertFalse(r.uses_dynamic)

    def test_assigned_excluded_from_free(self):
        r = self._r("a = 5\na + b")
        self.assertEqual(r.free, frozenset({"b"}))
        self.assertEqual(r.assigns, frozenset({"a"}))
        self.assertEqual(r.reads, frozenset({"a", "b"}))

    def test_comprehension_target_is_local(self):
        r = self._r("[i * k for i in data]")
        self.assertEqual(r.free, frozenset({"data", "k"}))   # i — локальная переменная включения

    def test_for_target_local_iter_read(self):
        r = self._r("s = 0\nfor v in items:\n    s = s + v\ns")
        self.assertEqual(r.free, frozenset({"items"}))       # s, v — присвоены/локальны

    def test_subscript_store_reads_container_and_index(self):
        r = self._r("d[key] = 1\nlen(d)")
        self.assertEqual(r.free, frozenset({"d", "key"}))    # len — встроенное, исключено

    def test_attribute_store_reads_object(self):
        # x.attr = ... читает x (хотя записываемых членов в проде нет, путь разбирается)
        r = self._r("obj.member = 5")
        self.assertIn("obj", r.reads)

    def test_augmented_reads_and_assigns(self):
        r = self._r("counter += 1")
        self.assertIn("counter", r.reads)
        self.assertIn("counter", r.assigns)
        self.assertEqual(r.free, frozenset())                # counter и присвоен, и прочитан -> не внешний

    def test_tuple_unpacking_assigns(self):
        r = self._r("a, b = pair\na + b")
        self.assertEqual(r.assigns, frozenset({"a", "b"}))
        self.assertEqual(r.free, frozenset({"pair"}))

    def test_builtins_and_modules_excluded(self):
        r = self._r("len(s) + int(t) + tre.escape(u) + math.sqrt(w)")
        self.assertEqual(r.free, frozenset({"s", "t", "u", "w"}))
        self.assertNotIn("len", r.free)
        self.assertNotIn("tre", r.free)
        self.assertNotIn("math", r.free)

    def test_eval_literal_is_recursed(self):
        r = self._r('eval("secret + 1")')
        self.assertIn("secret", r.free)                      # имя из литерального eval вытащено
        self.assertFalse(r.uses_dynamic)

    def test_exec_literal_recursed_assigns(self):
        r = self._r('exec("y = z")\ny')
        self.assertIn("z", r.free)                           # z читается внутри exec
        self.assertIn("y", r.assigns)                        # y присваивается внутри exec
        self.assertFalse(r.uses_dynamic)

    def test_nested_literal_eval(self):
        r = self._r('eval("eval(\\"deep + 1\\")")')
        self.assertIn("deep", r.free)
        self.assertFalse(r.uses_dynamic)

    def test_dynamic_eval_sets_flag(self):
        r = self._r("eval(varname)")
        self.assertTrue(r.uses_dynamic)
        self.assertIn("varname", r.free)                     # само имя строки видно, но её содержимое — нет

    def test_dynamic_eval_concatenation(self):
        r = self._r('eval("x" + suffix)')
        self.assertTrue(r.uses_dynamic)

    def test_static_eval_flag_false_when_no_eval(self):
        r = self._r("a + b + c")
        self.assertFalse(r.uses_dynamic)

    def test_results_are_frozensets(self):
        r = self._r("x")
        self.assertIsInstance(r.reads, frozenset)
        self.assertIsInstance(r.assigns, frozenset)
        self.assertIsInstance(r.free, frozenset)

    def test_syntax_error(self):
        r = analyze("x +", BIG)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.SYNTAX)

    def test_burnout_on_tiny_budget(self):
        # анализ парсит, парс берёт стресс — на нулевом запасе выгорает
        r = analyze("a + b + c + d", 1)
        self.assertFalse(r.ok)
        self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_name_read_once_appears(self):
        r = self._r("data[0] + data[1] + len(data)")
        self.assertEqual(r.free, frozenset({"data"}))


class TestNestedEvalErrorKinds(unittest.TestCase):
    """Разбор литеральной строки внутри eval/exec ловит ТОЛЬКО синтаксическую ошибку.

    Выгорание оттуда обязано лететь наружу: «серотонин исчерпан» по договору мгновенно и
    необратимо, а до правки этот единственный в библиотеке внутренний `except TyphonError`
    глотал все виды подряд, и анализ спокойно досчитывался на исчерпанном запасе.
    """

    # Внутренняя строка нарочно длинная: её разбор дороже разбора внешнего кода, поэтому
    # существует зазор бюджета, в котором выгорание случается ИМЕННО внутри неё.
    NESTED = "y = 1\nx = eval(\"" + "a + " * 300 + "a\")\nx + y"

    def test_broken_code_inside_eval_is_swallowed(self):
        # Ради этого блок и написан: кривой код внутри строки — непрозрачность, не ошибка.
        r = analyze("x = eval(\"1 +++ )(\")\nx", BIG)
        self.assertTrue(r.ok, "кривой код внутри eval не должен ронять анализ")
        self.assertTrue(r.uses_dynamic)
        self.assertIsNone(r.error)

    def test_burnout_inside_nested_parse_propagates(self):
        # Запас: хватает на внешний разбор, не хватает на внутренний.
        outer = BIG - analyze(self.NESTED, BIG).serotonin_remaining
        for budget in range(2, outer + 1, max(1, outer // 20)):
            r = analyze(self.NESTED, budget)
            self.assertFalse(r.ok, "анализ не имеет права завершиться успешно при запасе %d"
                                   % budget)
            self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                             "ожидалось выгорание при запасе %d, получено %s"
                             % (budget, r.error.kind))

    def test_no_success_with_exhausted_serotonin(self):
        # Обобщение: успешный анализ обязан оставить положительный остаток. Нулевой остаток
        # при ok=True — симптом проглоченной ошибки.
        total = BIG - analyze(self.NESTED, BIG).serotonin_remaining
        for budget in range(2, total + 2, max(1, total // 150)):
            r = analyze(self.NESTED, budget)
            if r.ok:
                self.assertGreater(r.serotonin_remaining, 0,
                                   "успех на исчерпанном серотонине, запас %d" % budget)


class TestWalkerChargesItself(unittest.TestCase):
    """Обход дерева анализатором платит сам (слой не полагается на то, что за
    него уже заплатил вызывающий).

    До правки `_NameWalker.walk` не списывал ничего — ни за узел, ни за глубину. Дерево к
    этому моменту оплачено разбором, поэтому неограниченной дыры не было, но два следствия
    были реальны: проглоченное выгорание давало полный успешный анализ на нулевом остатке,
    а глубокая левоассоциативная цепочка роняла анализ в переполнение стека Python."""

    def test_each_node_costs(self):
        # Голодный запас: анализ обязан выгореть, а не досчитаться бесплатно.
        for budget in (2, 5, 20, 60):
            r = analyze("a + b * c - d / e", budget)
            self.assertFalse(r.ok, "анализ прошёл на запасе %d" % budget)
            self.assertEqual(r.error.kind, ErrorKind.BURNOUT)

    def test_deeper_tree_costs_more_than_flat_one(self):
        # Одинаковое число узлов, разная глубина: цепочка `x0 + x1 + ...` левоассоциативна
        # и вложена на всю длину, список — плоский.
        плоский = "[" + ", ".join(str(i) for i in range(100)) + "]"
        глубокий = " + ".join("x%d" % i for i in range(100))
        стоимость = lambda src: BIG - analyze(src, BIG).serotonin_remaining
        self.assertGreater(стоимость(глубокий), стоимость(плоский))

    def test_deep_chain_burns_instead_of_crashing(self):
        # Раньше цепочка такой длины упиралась в стек Python и давала internal —
        # неинформативную внутреннюю ошибку. Теперь приходит честное выгорание.
        for N in (600, 1200, 2000):
            src = " + ".join("x%d" % i for i in range(N))
            r = analyze(src, BIG)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                             "цепочка из %d слагаемых дала %s" % (N, r.error.kind))

    def test_honest_code_stays_cheap(self):
        # Плата за обход не должна съедать заметную часть запаса на обычном коде.
        for src in ("a + b * 2",
                    "total = 0\nfor row in rows:\n    total = total + row['qty']\ntotal",
                    "[{k: v for k, v in pairs if v} for pairs in groups]"):
            потрачено = BIG - analyze(src, BIG).serotonin_remaining
            self.assertLess(потрачено, 1000, "анализ обычного кода стоит %d" % потрачено)

    def test_successful_analysis_leaves_positive_remainder(self):
        # Успешный анализ оставляет положительный остаток и с платой за обход.
        src = "y = 1\nx = eval(\"" + "a + " * 50 + "a\")\nx + y"
        total = BIG - analyze(src, BIG).serotonin_remaining
        for budget in range(2, total + 2, max(1, total // 120)):
            r = analyze(src, budget)
            if r.ok:
                self.assertGreater(r.serotonin_remaining, 0,
                                   "успех на исчерпанном серотонине, запас %d" % budget)


class TestWalkerBurnsBeforeTheStackWall(unittest.TestCase):
    """Проверяется СВЯЗЬ, а не число.

    Плата за глубину в обходчике (`analyze._DEEP_LEVEL`) откалибрована так, чтобы запас
    выгорал РАНЬШЕ, чем рекурсия обхода упрётся в стек Python. Обе величины зависят от
    стоимости узла: подешевеет узел — точка выгорания уедет вправо и однажды окажется за
    стеной, и вместо честного `burnout` вернётся `internal` (именно так вело себя до правки
    фазы 2: цепочка из 1200 слагаемых роняла анализ).

    Поэтому тест не сверяет `_DEEP_LEVEL` с 384 и не сверяет глубину с 483. Он измеряет ОБЕ
    границы на текущем коде и требует, чтобы между ними оставался кратный запас. Исчезнет
    запас — тест покраснеет, даже если оба числа изменились «разумно»."""

    ЗАПАС_КРАТНОСТИ = 1.5      # выгорание обязано наступать хотя бы в полтора раза раньше стены

    @staticmethod
    def _цепочка(длина):
        return " + ".join("x%d" % i for i in range(длина))

    def _глубина_выгорания(self, budget):
        """Самая длинная цепочка, которую анализ ещё осиливает при данном запасе."""
        низ, верх = 1, 4000
        while низ + 1 < верх:
            середина = (низ + верх) // 2
            r = analyze(self._цепочка(середина), budget)
            if r.ok:
                низ = середина
            else:
                self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                                 "на длине %d пришло %s вместо выгорания — значит стена стека "
                                 "ближе, чем точка выгорания" % (середина, r.error.kind))
                верх = середина
        return низ

    def _стена_стека(self):
        """Самая длинная цепочка, которую обход осиливает БЕЗ платы — то есть чистая стена
        рекурсии Python. Серотонин подменяется на бездонный, иначе измерялась бы плата."""
        import sys as _sys
        from typhon_light.lang import tokenize
        from typhon_light.lang.parser import parse
        from typhon_light.analyze import _NameWalker

        class Бездонный:
            remaining = 10 ** 18

            def stress(self, n):
                pass

            def stress_magnitude(self, value, floor_bits):
                pass

        прежний = _sys.getrecursionlimit()

        def влезает(длина):
            _sys.setrecursionlimit(100000)          # разбор не должен мешать замеру обхода
            дерево = parse(Бездонный(), tokenize(Бездонный(), self._цепочка(длина)))
            _sys.setrecursionlimit(прежний)
            try:
                _NameWalker(Бездонный()).walk(дерево)
                return True
            except RecursionError:
                return False

        try:
            низ, верх = 1, 4000
            while низ + 1 < верх:
                середина = (низ + верх) // 2
                if влезает(середина):
                    низ = середина
                else:
                    верх = середина
            return низ
        finally:
            _sys.setrecursionlimit(прежний)

    def test_burnout_comes_before_recursion_error(self):
        стена = self._стена_стека()
        for имя, budget in (("потолок", 10 ** 9), ("по умолчанию", 5_000_000)):
            выгорание = self._глубина_выгорания(budget)
            self.assertLess(выгорание * self.ЗАПАС_КРАТНОСТИ, стена,
                            "запас между выгоранием и стеной стека исчез: при запасе «%s» "
                            "анализ осиливает цепочку из %d, а стек держит только %d. "
                            "Надо пересчитать analyze._DEEP_LEVEL." % (имя, выгорание, стена))

    def test_beyond_the_wall_still_burns_not_crashes(self):
        # Прямая проверка следствия: за стеной стека приходит выгорание, а не internal.
        for длина in (1200, 2000, 3000):
            r = analyze(self._цепочка(длина), 10 ** 9)
            self.assertFalse(r.ok)
            self.assertEqual(r.error.kind, ErrorKind.BURNOUT,
                             "цепочка из %d дала %s" % (длина, r.error.kind))


class TestAnalyzeAgreesWithRun(unittest.TestCase):
    """`analyze` не имеет права быть МЯГЧЕ, чем `run`.

    Найдено аудитом защиты. В фазе 2 плата за обход была сделана пологой ради
    левоассоциативных цепочек — и `analyze` начал принимать код, который `run` отвергает.
    Само по себе это не дыра (анализ лишь предсказывает имена), но правило защиты требует при
    прочих равных выбирать более пугливый закон, а прочие были равны: экспонента выгорает
    к 70-му уровню при стене стека около 994-го.

    Тест сторожит СОГЛАСИЕ двух входов, а не конкретные глубины: если однажды плата за
    обход снова разойдётся с платой за исполнение, он это назовёт."""

    ГЛУБИНЫ = (30, 60, 100, 200, 600, 1200)

    def test_analyze_never_accepts_what_run_refuses(self):
        расхождения = []
        for длина in self.ГЛУБИНЫ:
            src = " + ".join("%d" % i for i in range(длина))
            прогон = typhon_light.run(src, BIG, DANGER_run_in_current_process=True)
            анализ = analyze(src, BIG)
            if анализ.ok and not прогон.ok:
                расхождения.append("цепочка из %d: analyze принял, run отверг (%s)"
                                   % (длина, прогон.error.kind))
        self.assertEqual(расхождения, [], "\n".join(расхождения))

    def test_analyze_stays_cheaper_than_run(self):
        # Обратная сторона: анализ — предварительная прикидка, он не должен быть дороже
        # самого исполнения, иначе ленивый сценарий «проанализировал → запустил» бессмыслен.
        for src in ("a + b * 2",
                    "s = 0\nfor x in rows:\n    s = s + x\ns",
                    "[{k: v for k, v in pairs if v} for pairs in groups]"):
            анализ = BIG - analyze(src, BIG).serotonin_remaining
            прогон = BIG - typhon_light.run(src, BIG,
                                      DANGER_run_in_current_process=True).serotonin_remaining
            self.assertLess(анализ, прогон * 2,
                            "анализ %r стоит %d против %d у исполнения" % (src, анализ, прогон))


if __name__ == "__main__":
    unittest.main()
