# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)
import unittest
import typhon_light
from typhon_light.errors import ErrorKind


def run(code, **kw):
    return typhon_light.run(code, 1000000, DANGER_run_in_current_process=True, **kw)


class StaticTypeValues(unittest.TestCase):
    def test_aliases(self):
        for code, expected in (
            ('T=float\nT.fromhex("0x1.8p+1")', 3.0),
            ('T=dict\nT.fromkeys(["a"],2)=={"a":2}', True),
            ('T=str\nT.maketrans("a","b")[97]', 98),
            ('T=bytes\nT.maketrans(b"a",b"b")[97]', 98),
            ('type(1.0).fromhex("0x1.8p+1")', 3.0),
            ('def f(T): return T.fromhex("0x1.8p+1")\nf(float)', 3.0),
            ('types=[float]\ntypes[0].fromhex("0x1.8p+1")', 3.0)):
            with self.subTest(code=code):
                r=run(code)
                self.assertTrue(r.ok, r.error)
                self.assertEqual(r.value, expected)

    def test_shadowing(self):
        for code, kind in (
            ('def f(float): return float.fromhex("1")\nf(7)', ErrorKind.TYPE),
            ('def f():\n    x=float.fromhex("1")\n    float=7\n    return x\nf()', ErrorKind.NAME),
            ('def float(): return 7\nfloat.fromhex("1")', ErrorKind.PYTHON_MISMATCH),
            ('float=7\nfloat.fromhex("1")', ErrorKind.TYPE)):
            with self.subTest(code=code):
                r=run(code)
                self.assertFalse(r.ok)
                self.assertEqual(r.error.kind,kind)

    def test_no_other_capabilities(self):
        for code in ('T=float\nT("1")', 'T=float\nm=T.fromhex',
                     'T=float\nT.__class__', 'T=float\nT.fromhex=1',
                     'T=float\ndel T.fromhex', '(1.0).fromhex("1")'):
            with self.subTest(code=code):
                self.assertFalse(run(code).ok)

    def test_same_interface(self):
        r=run('T=float\n[dir(T),hasattr(T,"fromhex"),hasattr(T,"__class__")]')
        self.assertTrue(r.ok,r.error)
        self.assertEqual(r.value,[['fromhex'],True,False])

    def test_receiver_once_and_before_arguments(self):
        r=run('def receiver():\n    print("receiver")\n    return float\n'
              'def arg():\n    print("arg")\n    return "1"\nreceiver().fromhex(arg())')
        self.assertTrue(r.ok,r.error)
        self.assertEqual(r.output,['receiver\n','arg\n'])
        r=run('def arg():\n    print("wrong")\n    return "1"\nfloat.missing(arg())')
        self.assertFalse(r.ok)
        self.assertEqual(r.output,[])
