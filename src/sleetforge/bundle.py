"""Publish generated output without silently replacing unrelated directories."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .model import Palette
from .render import render_theme
from .validate import validate_bundle


def check_output(output: Path, force: bool) -> None:
    if output.is_symlink():
        raise ValueError("Output must not be a symlink")
    if output.exists():
        if not output.is_dir():
            raise ValueError("Output must be a directory, not a file")
        if any(output.iterdir()):
            if not force:
                raise ValueError("Output directory is not empty (use --force for an existing valid bundle)")
            errors = validate_bundle(output)
            if errors:
                raise ValueError("Refusing to replace an unmanaged or invalid bundle: " + "; ".join(errors))


def publish_bundle(
    palette: Palette,
    output: Path,
    source_name: str,
    *,
    temperature: str = "cool",
    seed: str | None = None,
    force: bool = False,
) -> tuple[int, Path | None]:
    check_output(output, force)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sleetforge-stage-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        files = render_theme(palette, stage, source_name, temperature=temperature, seed=seed)
        errors = validate_bundle(stage)
        if errors:
            raise ValueError("Generated bundle failed validation: " + "; ".join(errors))

        # Recheck after extraction/rendering; never overwrite a newly occupied path.
        check_output(output, force)
        backup = None
        if output.exists():
            if any(output.iterdir()):
                backup = Path(tempfile.mkdtemp(prefix=f"{output.name}.before-", dir=output.parent))
                output.rename(backup / "bundle")
            else:
                output.rmdir()
        try:
            stage.rename(output)
        except OSError:
            if backup is not None:
                (backup / "bundle").rename(output)
            raise
    return len(files), backup
