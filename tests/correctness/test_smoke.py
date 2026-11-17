# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Dmitry Moskvin (VBDUnit)

"""Дымовой тест корректности: доказывает, что конвейер запускается и пакет импортируется.
Реальные тесты корректности появятся вместе со слоями."""

import unittest


class SmokeCorrectness(unittest.TestCase):

    def test_python_sane(self):
        self.assertEqual(1 + 1, 2)

    def test_typhon_package_imports(self):
        import typhon_light  # должно подхватиться из корня проекта
        self.assertTrue(hasattr(typhon_light, "__version__"))


if __name__ == "__main__":
    unittest.main()
