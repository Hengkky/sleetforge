from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import xml.etree.ElementTree as ET

from sleetforge.model import Palette
from sleetforge.render import render_theme, slugify
from sleetforge.validate import validate_bundle


PALETTE = Palette(
    name="Avoiex Test",
    background="#071015",
    background_deep="#05090C",
    surface="#10191E",
    surface_raised="#172329",
    surface_highest="#203038",
    primary="#9CD7D2",
    secondary="#A8CAE6",
    accent="#70C8CF",
    foreground="#EAF4F6",
    foreground_bright="#F4FAFB",
    muted="#71868E",
    muted_dark="#52656D",
    error="#FF8296",
    warning="#E7C786",
    success="#A8D3A7",
)


class RenderTests(unittest.TestCase):
    def test_slugify(self) -> None:
        self.assertEqual(slugify("Avoiex // Sleetbound"), "avoiex-sleetbound")

    def test_bundle_renders_and_validates(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            files = render_theme(PALETTE, output, "wallpaper.jpg")
            self.assertGreaterEqual(len(files), 9)
            self.assertEqual(validate_bundle(output), [])

            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["source"], "wallpaper.jpg")
            self.assertEqual(manifest["slug"], "avoiex-test")
            self.assertTrue((output / "preview.svg").is_file())
            svg = ET.parse(output / "preview.svg").getroot()
            self.assertEqual((svg.get("width"), svg.get("height")), ("1600", "900"))
            self.assertTrue((output / "fastfetch/config.json").is_file())

    def test_validator_finds_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            render_theme(PALETTE, output, "wallpaper.jpg")
            (output / "kitty" / "avoiex-test.conf").unlink()
            errors = validate_bundle(output)
            self.assertTrue(any("missing generated file" in error for error in errors))

    def test_palette_types_and_names_are_validated(self) -> None:
        for name in ("", " ", "line\nbreak", "x" * 65, None):
            with self.subTest(name=name):
                self.assertTrue(replace(PALETTE, name=name).validate())
        self.assertTrue(replace(PALETTE, primary=None).validate())
        for data in ([], None, "bad"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                Palette.from_dict(data)

    def test_invalid_palette_is_rejected_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "bad"
            with self.assertRaises(ValueError):
                render_theme(replace(PALETTE, name=""), output, "image.jpg")
            self.assertFalse(output.exists())

    def test_validator_rejects_bad_manifest_types(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            render_theme(PALETTE, output, "image.jpg")
            manifest_path = output / "manifest.json"
            original = json.loads(manifest_path.read_text())
            for manifest in ([], None, {**original, "files": [None]}, {**original, "slug": "../../bad"}):
                with self.subTest(manifest=manifest):
                    manifest_path.write_text(json.dumps(manifest))
                    self.assertTrue(validate_bundle(output))

    def test_validator_detects_tampering_and_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            render_theme(PALETTE, output, "image.jpg")
            (output / "kitty/avoiex-test.conf").write_text("tampered")
            self.assertTrue(any("checksum mismatch" in error for error in validate_bundle(output)))
            manifest_path = output / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["files"].append("../outside")
            manifest_path.write_text(json.dumps(manifest))
            self.assertTrue(any("unsafe manifest path" in error for error in validate_bundle(output)))

    def test_validator_rejects_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            render_theme(PALETTE, output, "image.jpg")
            target = output / "palette.json"
            (output / "link").symlink_to(target)
            self.assertTrue(any("symlink" in error for error in validate_bundle(output)))

    def test_preview_escapes_user_supplied_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            render_theme(replace(PALETTE, name='<script>&"test"'), output, "image.jpg")
            self.assertFalse(validate_bundle(output))
            preview = (output / "preview.svg").read_text()
            self.assertNotIn("<script>", preview)
            self.assertIn("&lt;script&gt;", preview)


if __name__ == "__main__":
    unittest.main()
