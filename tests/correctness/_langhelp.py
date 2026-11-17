# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Общие хелперы дифференциала Typhon против эталона Python (как _rehelp для regex).

  run_ty(src)        — выполнить исходник Typhon, вернуть натив-нормализованный результат.
  py_oracle(src)     — выполнить ТО ЖЕ в Python ('последнее выражение — результат', как у Typhon).
  diff_py(tc, src)   — сверить Typhon с Python; падает при расхождении (PY_DIFF).
  rejects(tc, src)   — утверждать, что Typhon отвергает исходник (omit_* и пр.; истина — наш отказ).
  raises_kind(tc, src, kind) — то же, но с конкретным видом ошибки.
  both_reject_py(tc) — паритет отказа: и Typhon, и Python отвергают (PY_REJECT).
  serotonin_burnout_ty   — исходник при малом серотонине → BURNOUT (стресс; истина зашита).

Нормализация _norm: кортежи→списки, чтобы снять неоднозначность кортеж↔список при сверке.
"""

import ast as _pyast
import warnings as _warnings

from typhon_light.serotonin import Serotonin
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.evaluator import run_source
from tests.correctness._dicthelp import dnat_deep

BIG = 10 ** 7


def _norm(x):
    if isinstance(x, (tuple, list)):
        return [_norm(e) for e in x]
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    return x


def run_ty(src, b=BIG):
    return _norm(dnat_deep(run_source(Serotonin(b), src)))


def py_oracle(src, extra_ns=None):
    ns = dict(extra_ns or {})
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore", SyntaxWarning)
        tree = _pyast.parse(src)
        if tree.body and isinstance(tree.body[-1], _pyast.Expr):
            last = _pyast.Expression(tree.body[-1].value)
            _pyast.fix_missing_locations(last)
            mod = _pyast.Module(tree.body[:-1], type_ignores=[])
            _pyast.fix_missing_locations(mod)
            exec(compile(mod, "<oracle>", "exec"), ns)
            return _norm(eval(compile(last, "<oracle>", "eval"), ns))
        exec(compile(tree, "<oracle>", "exec"), ns)
        return None


def diff_py(tc, src, extra_ns=None):
    tc.assertEqual(run_ty(src), py_oracle(src, extra_ns), "расхождение с Python: %r" % src)


def rejects(tc, src):
    with tc.assertRaises(TyphonError):
        run_source(Serotonin(BIG), src)


def raises_kind(tc, src, kind):
    """Утверждать, что Typhon отвергает исходник с КОНКРЕТНЫМ видом ошибки (это и есть возможность err_*)."""
    with tc.assertRaises(TyphonError) as cm:
        run_source(Serotonin(BIG), src)
    tc.assertEqual(cm.exception.kind, kind, "ожидался %s: %r" % (getattr(kind, "name", kind), src))


def both_reject_py(tc, src):
    rejects(tc, src)
    raised = False
    try:
        py_oracle(src)
    except Exception:
        raised = True
    tc.assertTrue(raised, "Python должен отвергать (паритет отказа): %r" % src)


def serotonin_burnout_ty(tc, src, serotonin):
    with tc.assertRaises(TyphonError) as cm:
        run_source(Serotonin(serotonin), src)
    tc.assertEqual(cm.exception.kind, ErrorKind.BURNOUT, "ожидался BURNOUT: %r" % (src,))
