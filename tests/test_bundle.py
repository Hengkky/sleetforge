from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sleetforge.bundle import check_output, publish_bundle
from sleetforge.render import render_theme
from sleetforge.validate import validate_bundle
from test_render import PALETTE


class BundleTests(unittest.TestCase):
    def test_publish_and_replace_preserves_old_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "theme"
            count, backup = publish_bundle(PALETTE, output, "before.jpg")
            self.assertEqual(count, 10)
            self.assertIsNone(backup)
            original_manifest = (output / "manifest.json").read_bytes()
            count, backup = publish_bundle(PALETTE, output, "after.jpg", force=True)
            self.assertEqual((backup / "bundle/manifest.json").read_bytes(), original_manifest)
            self.assertFalse(validate_bundle(output))

    def test_force_does_not_replace_unmanaged_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            (output / "keep").write_text("personal file")
            with self.assertRaises(ValueError):
                check_output(output, force=True)
            self.assertEqual((output / "keep").read_text(), "personal file")

    def test_output_file_and_symlink_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "file").write_text("keep")
            (root / "link").symlink_to(root / "file")
            (root / "broken").symlink_to(root / "absent")
            for output in (root / "file", root / "link", root / "broken"):
                with self.subTest(output=output), self.assertRaises(ValueError):
                    check_output(output, force=True)

    def test_render_failure_leaves_previous_bundle_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "theme"
            render_theme(PALETTE, output, "image.jpg")
            original_manifest = (output / "manifest.json").read_bytes()
            with patch("sleetforge.bundle.render_theme", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    publish_bundle(PALETTE, output, "after.jpg", force=True)
            self.assertEqual((output / "manifest.json").read_bytes(), original_manifest)
            self.assertFalse(list(output.parent.glob(".sleetforge-stage-*")))

    def test_publish_rename_failure_restores_previous_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "theme"
            render_theme(PALETTE, output, "image.jpg")
            original_manifest = (output / "manifest.json").read_bytes()
            rename = Path.rename

            def fail_stage(path, target):
                if path.parent.name.startswith(".sleetforge-stage-"):
                    raise OSError("publish failed")
                return rename(path, target)

            with patch.object(Path, "rename", fail_stage), self.assertRaises(OSError):
                publish_bundle(PALETTE, output, "after.jpg", force=True)
            self.assertEqual((output / "manifest.json").read_bytes(), original_manifest)
            self.assertFalse(validate_bundle(output))
