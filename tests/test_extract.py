from __future__ import annotations

import unittest

from sleetforge.color import RGB, hue_distance, is_cool, is_warm
from sleetforge.extract import Cluster, cluster_pixels, derive_palette


class ExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pixels = (
            [RGB.from_hex("#071015")] * 80
            + [RGB.from_hex("#9CD7D2")] * 50
            + [RGB.from_hex("#A8CAE6")] * 35
            + [RGB.from_hex("#EAF4F6")] * 20
            + [RGB.from_hex("#52656D")] * 15
        )

    def test_clustering_is_deterministic(self) -> None:
        first = cluster_pixels(self.pixels, clusters=5)
        second = cluster_pixels(self.pixels, clusters=5)
        self.assertEqual(first, second)
        self.assertEqual(sum(cluster.count for cluster in first), len(self.pixels))

    def test_palette_has_readable_foreground(self) -> None:
        palette = derive_palette("Test Sleet", cluster_pixels(self.pixels, clusters=5))
        self.assertFalse(palette.validate())
        self.assertGreaterEqual(
            palette.color("foreground").contrast(palette.color("background")),
            4.5,
        )
        self.assertGreaterEqual(
            palette.color("muted").contrast(palette.color("surface_highest")), 4.5
        )

    def test_empty_clusters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            derive_palette("Broken", [])

    def test_uniform_images_produce_valid_palettes(self) -> None:
        for color in ("#000000", "#FFFFFF", "#808080", "#FF0000"):
            for temperature in ("cool", "warm", "source"):
                with self.subTest(color=color, temperature=temperature):
                    clusters = cluster_pixels([RGB.from_hex(color)] * 32)
                    self.assertFalse(derive_palette("Solid", clusters, temperature).validate())

    def test_source_grayscale_does_not_invent_red_accents(self) -> None:
        palette = derive_palette("Gray", [Cluster(RGB(128, 128, 128), 10)], "source")
        self.assertEqual(palette.color("primary").chroma, 0)
        self.assertEqual(palette.color("secondary").chroma, 0)

    def test_explicit_seed_controls_primary_hue(self) -> None:
        seed = RGB.from_hex("#70C8CF")
        palette = derive_palette("Seeded", cluster_pixels(self.pixels), seed=seed)
        self.assertLess(hue_distance(palette.color("primary"), seed), 0.01)

    def test_invalid_cluster_count_or_iterations(self) -> None:
        for kwargs in ({"clusters": 1}, {"iterations": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                cluster_pixels(self.pixels, **kwargs)

    def test_nonpositive_weights_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            derive_palette("Broken", [Cluster(RGB(0, 0, 0), 0)])

    def test_cool_bias_ignores_warm_skin_tone_noise(self) -> None:
        clusters = [
            Cluster(RGB.from_hex("#D9D4D3"), 220),
            Cluster(RGB.from_hex("#7B7776"), 180),
            Cluster(RGB.from_hex("#313437"), 120),
            Cluster(RGB.from_hex("#F1EEEE"), 140),
        ]
        cool = derive_palette("Quiet Snow", clusters)
        literal = derive_palette("Quiet Snow", clusters, temperature="source")

        self.assertTrue(is_cool(RGB.from_hex(cool.primary)))
        self.assertTrue(is_warm(RGB.from_hex(literal.primary)))
        self.assertGreaterEqual(
            hue_distance(RGB.from_hex(cool.primary), RGB.from_hex(cool.secondary)),
            0.04,
        )
        self.assertFalse(cool.validate())

    def test_unknown_temperature_is_rejected(self) -> None:
        clusters = cluster_pixels(self.pixels, clusters=5)
        with self.assertRaises(ValueError):
            derive_palette("Broken", clusters, temperature="neon")


if __name__ == "__main__":
    unittest.main()
