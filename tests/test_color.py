from __future__ import annotations

import unittest

from sleetforge.color import RGB, ensure_contrast, hue_distance


class RGBTests(unittest.TestCase):
    def test_hex_round_trip(self) -> None:
        self.assertEqual(RGB.from_hex("#9cd7d2").hex, "#9CD7D2")

    def test_invalid_hex_is_rejected(self) -> None:
        for value in ("#1234", "+1FFFF", "FF-1FF", None, 123456):
            with self.subTest(value=value), self.assertRaises(ValueError):
                RGB.from_hex(value)

    def test_rgb_requires_integer_channels(self) -> None:
        for value in (-1, 256, 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                RGB(value, 0, 0)

    def test_wcag_contrast(self) -> None:
        self.assertAlmostEqual(RGB(255, 255, 255).contrast(RGB(0, 0, 0)), 21.0, places=2)

    def test_blend(self) -> None:
        self.assertEqual(RGB(0, 0, 0).blend(RGB(255, 255, 255), 0.5), RGB(128, 128, 128))

    def test_ensure_contrast_lightens_foreground(self) -> None:
        background = RGB.from_hex("#10191E")
        adjusted = ensure_contrast(RGB.from_hex("#52656D"), background)
        self.assertGreaterEqual(adjusted.contrast(background), 4.5)

    def test_hue_distance_wraps(self) -> None:
        red = RGB.from_hex("#FF0000")
        near_red = RGB.from_hex("#FF0020")
        self.assertLess(hue_distance(red, near_red), 0.1)


if __name__ == "__main__":
    unittest.main()
