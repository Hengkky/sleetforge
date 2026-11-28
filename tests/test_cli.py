from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sleetforge.extract import read_pixels

from sleetforge.cli import main


def write_ppm(path: Path, width: int = 32, height: int = 32) -> None:
    colors = [
        (7, 16, 21),
        (156, 215, 210),
        (168, 202, 230),
        (82, 101, 109),
    ]
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            pixels.extend(colors[(x >= width // 2) + 2 * (y >= height // 2)])
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode() + pixels)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is not installed")
class CLITests(unittest.TestCase):
    def test_generate_and_validate_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "sample.ppm"
            output = root / "theme"
            write_ppm(image)

            with contextlib.redirect_stdout(io.StringIO()):
                result = main([
                    "generate",
                    str(image),
                    "--name",
                    "Synthetic Ice",
                    "--output",
                    str(output),
                ])
            self.assertEqual(result, 0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["validate", str(output)]), 0)

    def test_non_empty_output_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "sample.ppm"
            output = root / "theme"
            output.mkdir()
            (output / "keep.txt").write_text("keep")
            write_ppm(image)
            with contextlib.redirect_stderr(io.StringIO()):
                result = main(["generate", str(image), "--output", str(output)])
            self.assertEqual(result, 2)

    def test_seed_is_recorded_and_does_not_copy_source_image(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "sample.ppm"
            output = root / "theme"
            write_ppm(image)
            with contextlib.redirect_stdout(io.StringIO()):
                result = main([
                    "generate", str(image), "--output", str(output),
                    "--seed", "#70c8cf", "--temperature", "source",
                ])
            self.assertEqual(result, 0)
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["seed"], "#70C8CF")
            self.assertFalse(list(output.glob("*.ppm")))

    def test_solid_image_is_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            image = root / "solid.ppm"
            image.write_bytes(b"P6\n32 32\n255\n" + b"\0" * (32 * 32 * 3))
            with contextlib.redirect_stdout(io.StringIO()):
                result = main(["generate", str(image), "--output", str(root / "theme")])
            self.assertEqual(result, 0)

    def test_missing_or_corrupt_image_reports_error_without_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "corrupt.png").write_bytes(b"not an image")
            for image in (root / "missing.png", root / "corrupt.png"):
                with self.subTest(image=image), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["generate", str(image), "--output", str(root / "theme")]), 1)
                self.assertFalse((root / "theme").exists())

    def test_output_file_is_handled_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "file"
            output.write_text("keep")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["generate", "missing.png", "--output", str(output)]), 2)
            self.assertEqual(output.read_text(), "keep")

    def test_preview_does_not_replace_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "preview.svg"
            output.write_text("keep")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["preview", "missing.json", "--output", str(output)]), 1)
            self.assertEqual(output.read_text(), "keep")

    def test_sampling_includes_image_edges(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / "wide.ppm"
            pixels = bytearray()
            for _ in range(32):
                for x in range(128):
                    pixels.extend((255, 0, 0) if x < 32 else (0, 0, 255))
            image.write_bytes(b"P6\n128 32\n255\n" + pixels)
            sampled = read_pixels(image)
            red = sum(pixel.r > 200 and pixel.b < 40 for pixel in sampled)
            self.assertGreater(red / len(sampled), 0.20)

    def test_missing_ffmpeg_reports_actionable_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / "sample.ppm"
            write_ppm(image)
            with patch("sleetforge.extract.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "FFmpeg is required"):
                    read_pixels(image)


if __name__ == "__main__":
    unittest.main()
