"""Structural validation and integrity checks for generated theme bundles."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

from .model import Palette


def validate_bundle(directory: Path) -> list[str]:
    errors: list[str] = []
    if directory.is_symlink() or not directory.is_dir():
        return ["bundle must be a directory, not a symlink"]
    try:
        if any(path.is_symlink() for path in directory.rglob("*")):
            return ["bundle must not contain symlinks"]

        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        palette_data = json.loads((directory / "palette.json").read_text(encoding="utf-8"))
    except (ValueError, OSError) as error:
        return [f"cannot read bundle metadata: {error}"]

    if not isinstance(manifest, dict):
        return ["manifest must be a JSON object"]
    if manifest.get("generator") != "sleetforge":
        errors.append("manifest generator is not sleetforge")
    if type(manifest.get("formatVersion")) is not int or manifest["formatVersion"] != 1:
        errors.append("unsupported manifest formatVersion")

    slug = manifest.get("slug")
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        return errors + ["invalid manifest slug"]

    listed_files = manifest.get("files")
    if not isinstance(listed_files, list) or any(not isinstance(item, str) for item in listed_files):
        return errors + ["manifest files must be a list of strings"]
    if len(set(listed_files)) != len(listed_files):
        errors.append("duplicate manifest files")

    required = {
        "palette.json", "preview.svg", "starship/starship.toml", "fastfetch/config.json",
        f"dms/{slug}.json", f"opencode/{slug}.json", f"kitty/{slug}.conf",
        f"btop/{slug}.theme", f"hypr/{slug}.lua",
    }
    for missing in sorted(required - set(listed_files)):
        errors.append(f"required file not listed: {missing}")
    digests = manifest.get("sha256")
    if not isinstance(digests, dict):
        return errors + ["manifest sha256 must be an object"]

    try:
        palette = Palette.from_dict(palette_data)
        errors.extend(palette.validate())
        if manifest.get("theme") != palette.name:
            errors.append("manifest theme does not match palette name")
    except (KeyError, TypeError, ValueError) as error:
        errors.append(f"palette.json is invalid: {error}")

    for relative in listed_files:
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or relative in ("", "."):
            errors.append(f"unsafe manifest path: {relative}")
            continue
        full_path = directory / path
        try:
            if not full_path.is_file():
                errors.append(f"missing generated file: {relative}")
                continue
            data = full_path.read_bytes()
            if digests.get(relative) != hashlib.sha256(data).hexdigest():
                errors.append(f"checksum mismatch: {relative}")
            content = data.decode("utf-8")
            if path.suffix == ".json":
                json.loads(content)
            elif path.suffix == ".toml":
                tomllib.loads(content)
            elif path.suffix == ".svg":
                ET.fromstring(content)
        except (OSError, ValueError, ET.ParseError) as error:
            errors.append(f"invalid generated file {relative}: {error}")

    return errors
