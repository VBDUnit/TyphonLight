# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
"""Общие языковые сценарии и собственные границы независимого Light."""
import ast
import asyncio
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import typhon_light as ty
from typhon_light.evaluator import Evaluator, run_source
from typhon_light.serotonin import Serotonin
from typhon_light.lang import parse, tokenize
from typhon_light.errors import TyphonError, ErrorKind
from typhon_light.values import DANGER_exceptions as ex, DANGER_introspection as intro
from typhon_light.values import DANGER_imports as imports
from typhon_light.exception_catalog import PARENTS


def run(code, amount=1000000):
    return run_source(Serotonin(amount),code)


class LightBoundaries(unittest.TestCase):
    def test_import_blocks_aliases_and_closed_modules(self):
        for head in ['if True:', 'try:', 'for i in [1]:', 'while True:']:
            code=head+'\n import math as _m_\n from math import sqrt as _root_\n'
            if head=='try:':code+='except ImportError: pass\n'
            if head=='while True:':code+=' break\n'
            self.assertEqual(run(code+'[_m_.sqrt(9),_root_(16)]'),[3.0,4.0])
        self.assertEqual(run('try: import absent\nexcept ModuleNotFoundError as e: x=isinstance(e,ImportError)\nx'),True)
        self.assertEqual(run('try: from math import absent\nexcept ImportError: x=7\nx'),7)
        self.assertEqual(run('m=3\nif False: import math as m\nm'),3)
        self.assertEqual(run('try: from math import pi as p, absent\nexcept ImportError: pass\np==math.pi'),True)
        self.assertEqual(run('from math import sqrt\ndef f(): return sqrt(9)\nf()'),3.0)
        self.assertEqual(run('from math import sqrt\ndef f():\n try: sqrt(9)\n except UnboundLocalError: return 1\n sqrt=3\nf()'),1)

    def test_protective_imports_and_no_host_access(self):
        for code in ['from math import *','from missing import *','from . import x',
                     'from math import _x','from math import x_','import math._x',
                     'getattr([],"append")','open("x")','m=[].append','del float.__class__']:
            s=Serotonin(100000);ev=Evaluator(s)
            with self.subTest(code=code),self.assertRaises(TyphonError) as cm:
                ev.run(parse(s,tokenize(s,'events=[]\ntry:\n '+code+'\nexcept BaseException: events.append(1)\nfinally: events.append(2)')))
            self.assertIsNone(cm.exception.guest_type)
            self.assertEqual(ev.names['events'],[])
        for body in ['import math','if True: import tre','exec("import math")','eval("from math import pi")']:
            with self.subTest(body=body),self.assertRaises(TyphonError) as cm:run('def f():\n '+body+'\nf()')
            self.assertEqual(cm.exception.mismatch,'import-nested')
        for code in ['with x: pass','class C: pass']:
            with self.assertRaises(TyphonError):run(code)
        for module in ['os','sys','pathlib','typhon_heavy']:
            self.assertTrue(run('try: import '+module+'\nexcept ModuleNotFoundError: x=True\nx'))

    def test_introspection_matches_own_tables(self):
        samples=['None','True','1','1.0','"x"','b"x"','[]','()','{}','set()',
                 'Decimal("1")','range(2)','enumerate([])','zip([])','reversed([])',
                 'math','tre','tre.compile("a")','tre.search("a","a")','ValueError("x")','float']
        for value in samples:
            with self.subTest(value=value):
                self.assertTrue(run('v='+value+'\nnames=dir(v)\nall(hasattr(v,n) and not n.startswith("_") and not n.endswith("_") for n in names)'))
        for op in [lambda s:intro.member_names(s,[]),lambda s:intro.has_member(s,[],'append'),
                   lambda s:imports.module(s,'math'),lambda s:imports.member(s,None,'x')]:
            with self.assertRaises(TyphonError) as cm:op(Serotonin(0))
            self.assertEqual(cm.exception.kind,ErrorKind.BURNOUT)

    def test_sticky_stop_and_catalog(self):
        s=Serotonin(1)
        with self.assertRaises(TyphonError):s.stress(1)
        s.remaining=1000
        with self.assertRaises(TyphonError):s.stress(0)
        for name,parent in PARENTS.items():
            with self.subTest(name=name):
                self.assertTrue(run('type('+name+'())=='+name))
                if parent:self.assertTrue(run('isinstance('+name+'(),'+parent+')'))
        for kind in [ErrorKind.BURNOUT,ErrorKind.INTERNAL,ErrorKind.TIMEOUT,ErrorKind.PROTOCOL_VIOLATION]:
            with self.assertRaises(ValueError):TyphonError(kind,'public',guest_type='ValueError')
        self.assertTrue(run('E=ValueError\ndef f(): raise E("x")\ntry: f()\nexcept ValueError: x=True\nx'))

    def test_modes(self):
        cases=[('try: int("x")\nexcept ValueError as e: x=str(e)\nx',True,None),
               ('raise ValueError("x")',False,ErrorKind.VALUE),
               ('def f():\n try:\n  while True: pass\n finally: return 42\nf()',False,ErrorKind.BURNOUT),
               ('try: import missing\nexcept ImportError: x=7\nx',True,None)]
        async def scenario():
            try:return [await ty.run_async(c,100000) for c,_,_ in cases]
            finally:await ty.aclose()
        results=asyncio.run(scenario())
        for (code,ok,kind),ar in zip(cases,results):
            for rr in [ar,ty.run(code,100000),ty.run(code,100000,DANGER_run_in_current_process=True)]:
                self.assertEqual(rr.ok,ok,rr.error)
                if not ok:
                    self.assertEqual(rr.error.kind,kind)
                    self.assertIsNone(rr.error.guest_value)
                else:self.assertEqual(rr.value,ar.value)

    def test_scope_walker_failure_leaves_frame_unchanged(self):
        s=Serotonin(100000);ev=Evaluator(s)
        tree=parse(s,tokenize(s,'def f():\n x=1\nf()'))
        with patch.object(ev,'_имена_присваиваемые',side_effect=TyphonError(ErrorKind.BURNOUT,'stop')):
            with self.assertRaises(TyphonError):ev.run(tree)
        self.assertEqual(ev._кадры,[]);self.assertEqual(ev.depth,0)
        self.assertIs(ev.names,ev._внешние)

    def test_independent_package_and_no_heavy_runtime_branches(self):
        root=pathlib.Path(ty.__file__).parent
        forbidden=('DANGER_files','DANGER_handles','DANGER_registry','DANGER_facade',
                   'DANGER_calls','cortisol','milieu','typhon_heavy')
        for path in root.rglob('*.py'):
            source=path.read_text()
            self.assertNotIn('ErrorKind.FILE',source,path)
            tree=ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node,(ast.Import,ast.ImportFrom)):
                    names=[a.name for a in node.names]+([node.module] if isinstance(node,ast.ImportFrom) and node.module else [])
                    self.assertFalse(any(part in forbidden for name in names for part in name.split('.')),(path,names))
        with tempfile.TemporaryDirectory() as temp:
            shutil.copytree(root,pathlib.Path(temp)/'typhon_light',ignore=shutil.ignore_patterns('__pycache__'))
            code='import sys;sys.path.insert(0,'+repr(temp)+');import typhon_light as t;r=t.run("try: 1/0\\nexcept Exception: x=7\\nx",100000,DANGER_run_in_current_process=True);assert r.ok and r.value==7,r.error'
            subprocess.run([sys.executable,'-I','-S','-c',code],check=True,capture_output=True,text=True,timeout=20)
