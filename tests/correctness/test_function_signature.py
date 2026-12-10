# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
from unittest.mock import patch

import typhon_light as typhon
from typhon_light.errors import ErrorKind, TyphonError
from typhon_light.lang.lexer import tokenize
from typhon_light.lang.parser import parse
from typhon_light.serotonin import Serotonin
from typhon_light.values import DANGER_argbind as argbind


def run(source, budget=1_000_000):
    return typhon.run(source, budget, DANGER_run_in_current_process=True)


class SignatureTests(unittest.TestCase):
    def parity(self, source, answer):
        namespace = {}
        exec(source, namespace)
        expected = eval(answer, namespace)
        result = run(source + "\n" + answer)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(repr(result.value), repr(expected))

    def test_collection_order_aliases_and_defaults(self):
        self.parity("""events=[]
def mark(x):
    events.append(x)
    return x
def draw(x=mark(1), *points, width=mark(2), color, **options,):
    return [x,points,width,color,list(options.items())]
a=draw(color='red')
b=draw(3,4,5, color='blue', **{'a-b':6,'points':7}, options=8, width=9)
def remember(*, items=[], **extras):
    items.append(len(extras))
    return [items, extras]
u=remember(x=2)
v=remember()
v[1]['y']=3""", "[a,b,events,u,v]")
        self.parity("""def f(*, left=2,right,): return [left,right]
def g(**kw,): return list(kw.items())
def h(*args,): return args
def pair(**kw): return kw
x=[]
pair(x=x)['x'].append(3)""", "[f(right=4),g(**{'':5,'a b':3,'class':4}),h(1,2),x]")
        self.parity("""def f(x, *rest, after, **kw):
    if x: return f(x-1,*rest,after=after,**kw)
    return [rest,after,list(kw.items())]""", "f(2,1,after=7,z=8)")

    def test_forward_call_and_nested_source(self):
        result = run("v=f(1,2,k=3,z=4)\ndef f(x,*r,k=9,**kw): return [x,r,k,kw['z']]\nv")
        self.assertEqual(result.value, [1,(2,),3,4], result.error)
        result = run("f()\ndef f(*, k=1): return k")
        self.assertEqual(result.error.kind, ErrorKind.NAME)
        result = run('exec("def f(*, k=3, **opts): return k+len(opts)")\nf(x=0)')
        self.assertEqual(result.value, 4, result.error)

    def test_binding_errors_are_catchable_after_argument_evaluation(self):
        definition = "def f(x=1, *, y, **kw): return 1\n"
        for call in ("f()", "f(1,2,y=3)", "f(1,x=2,y=0)", "f(y=1,**{'y':2})",
                     "f(**{'z':1},**{'z':2},y=1)", "f(**{3:1},y=1)"):
            with self.subTest(call=call):
                with self.assertRaises(TypeError):
                    exec(definition+call, {})
                result = run(definition+"try: "+call+"\nexcept TypeError: caught=True\ncaught")
                self.assertIs(result.value, True, result.error)
        self.parity("""events=[]
def mark(x): events.append(x); return x
def f(*, y): return y
try: f(mark(1), y=mark(2))
except TypeError: pass""", "events")

    def test_invalid_declarations_point_to_token(self):
        for signature, bad_token in (("x, *, x", "x"), ("*x, **x", "x"), ("*,", ")"),
                                    ("*, **kw", "**"), ("**kw, x", "x"), ("*x,*y", "*"),
                                    ("*x=1", "="), ("**kw=1", "="), ("**", ")"),
                                    ("x=2,y", "y"), ("**kw,**other", "**")):
            source = "def f("+signature+"): pass"
            with self.subTest(signature=signature):
                with self.assertRaises(SyntaxError):
                    compile(source,"<test>","exec")
                result = run(source)
                self.assertEqual(result.error.kind, ErrorKind.SYNTAX)
                self.assertEqual(result.error.position,(1,source.rindex(bad_token)+1))

    def test_ast_and_static_scopes(self):
        source = "def f(x,*points,width=external,color=None,**options): return [x,points,width,color,options]"
        budget = Serotonin(100000)
        fn = parse(budget, tokenize(budget, source)).body[0]
        self.assertEqual((fn.params, fn.positional_count, fn.vararg, fn.kwarg),
                         (['x', 'width', 'color'], 1, 'points', 'options'))
        result = typhon.analyze(source, 100000, DANGER_run_in_current_process=True)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(set(result.free), {'external'})
        self.assertTrue({'x', 'points', 'width', 'color', 'options'} <= set(result.locals))
        self.assertEqual(result.functions['f'], 3)
        result = typhon.analyze('exec("def f(*, k=outer, **options): return options")', 100000,
                                DANGER_run_in_current_process=True)
        self.assertIn('outer', result.free)
        self.assertNotIn('options', result.free)

    def test_cost_and_terminal_stop(self):
        short = run("def f(**options): return len(options)\nf(x=1)")
        names = ','.join('k%d=1' % i for i in range(60))
        long = run("def f(**options): return len(options)\nf(" + names + ")")
        self.assertEqual(long.value, 60, long.error)
        self.assertGreater(short.serotonin_remaining, long.serotonin_remaining)
        many = "def f(*, " + names + ", **kw): return kw"
        tokens = tokenize(Serotonin(100000), many)
        with self.assertRaises(TyphonError) as failure:
            parse(Serotonin(30), tokens)
        self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)
        source = "def f(**kw): return kw"
        budget = Serotonin(10000)
        fn = parse(budget, tokenize(budget, source)).body[0]
        with patch.object(argbind.ddict, '__safe__set__', side_effect=AssertionError("unpaid insertion")):
            with self.assertRaises(TyphonError) as failure:
                argbind.bind_function(Serotonin(50), fn, [], [], {'a' * 100: 1})
        self.assertEqual(failure.exception.kind, ErrorKind.BURNOUT)
        stopped = typhon.run("def f(*, x, **kw): return x\ntry:\n    while True: f(x=3,z=0)\nfinally: print(999)",
                             10000)
        self.assertEqual(stopped.error.kind, ErrorKind.BURNOUT)
        self.assertFalse(stopped.output)
        self.assertEqual(typhon.run("def f(*,x): return x\nf(x=7)", 10000).value, 7)
