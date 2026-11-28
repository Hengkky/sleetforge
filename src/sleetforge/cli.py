"""Command-line interface for Sleetforge."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .bundle import check_output, publish_bundle
from .color import RGB
from .extract import TEMPERATURES, extract_palette, read_pixels, cluster_pixels
from .model import Palette
from .preview import render_preview
from .validate import validate_bundle


def _default_name(image: Path) -> str:
    return " ".join(part.capitalize() for part in image.stem.replace("_", "-").split("-") if part)


def _generate(args: argparse.Namespace) -> int:
    image = args.image.expanduser().resolve()
    output = args.output.expanduser().absolute()
    try:
        check_output(output, args.force)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    name = args.name or _default_name(image)
    try:
        palette, clusters = extract_palette(image, name, args.clusters, args.temperature, args.seed)
        seed = args.seed.hex if args.seed is not None else None
        count, backup = publish_bundle(
            palette, output, image.name,
            temperature=args.temperature, seed=seed, force=args.force,
        )
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"theme: {palette.name}")
    print(f"palette: {palette.primary} / {palette.secondary} / {palette.accent}")
    print(f"temperature: {args.temperature}")
    print(f"contrast: {palette.color('foreground').contrast(palette.color('background')):.2f}:1")
    print(f"clusters: {len(clusters)}")
    print(f"generated: {count} files in {output}")
    if backup is not None:
        print(f"previous bundle: {backup / 'bundle'}")
    return 0


def _inspect(args: argparse.Namespace) -> int:
    image = args.image.expanduser().resolve()
    try:
        clusters = cluster_pixels(read_pixels(image), clusters=args.clusters)
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    total = sum(cluster.count for cluster in clusters)
    print(f"image: {image.name}")
    print("rank  color    share   light  saturation")
    for index, cluster in enumerate(clusters, start=1):
        print(
            f"{index:>4}  {cluster.color.hex}  "
            f"{cluster.count / total:>6.1%}  "
            f"{cluster.color.lightness:>5.2f}  "
            f"{cluster.color.saturation:>10.2f}"
        )
    return 0


def _preview(args: argparse.Namespace) -> int:
    try:
        output = args.output.expanduser().absolute()
        if output.exists() or output.is_symlink():
            raise ValueError("Preview output already exists; choose a new output path")
        data = json.loads(args.palette.expanduser().read_text(encoding="utf-8"))
        palette = Palette.from_dict(data)
        errors = palette.validate()
        if errors:
            raise ValueError("; ".join(errors))
        render_preview(palette, output)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"preview: {args.output}")
    return 0


def _validate(args: argparse.Namespace) -> int:
    try:
        errors = validate_bundle(args.directory.expanduser().absolute())
    except OSError as error:
        errors = [str(error)]
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("validation=PASS")
    return 0


def _studio(args: argparse.Namespace) -> int:
    from .studio import serve

    return serve(args.port, args.open)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sleetforge",
        description="Compile one image into a cohesive Linux desktop color system.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="extract a palette and render component themes")
    generate.add_argument("image", type=Path, help="source wallpaper or image")
    generate.add_argument("--name", help="human-readable theme name")
    generate.add_argument("--output", type=Path, required=True, help="output directory")
    generate.add_argument("--clusters", type=int, choices=range(4, 13), default=8, metavar="4-12")
    generate.add_argument(
        "--temperature",
        choices=TEMPERATURES,
        default="cool",
        help="accent bias; cool is the Sleetforge default, source follows literal image colors",
    )
    generate.add_argument("--seed", type=RGB.from_hex, metavar="#RRGGBB", help="explicit primary hue seed")
    generate.add_argument("--force", action="store_true", help="replace a valid generated bundle, keeping a backup")
    generate.set_defaults(handler=_generate)

    inspect = subparsers.add_parser("inspect", help="show dominant colors without generating a theme")
    inspect.add_argument("image", type=Path)
    inspect.add_argument("--clusters", type=int, choices=range(4, 13), default=8, metavar="4-12")
    inspect.set_defaults(handler=_inspect)

    preview = subparsers.add_parser("preview", help="render an SVG from palette.json")
    preview.add_argument("palette", type=Path)
    preview.add_argument("--output", type=Path, required=True)
    preview.set_defaults(handler=_preview)

    validate = subparsers.add_parser("validate", help="validate a generated theme bundle")
    validate.add_argument("directory", type=Path)
    validate.set_defaults(handler=_validate)

    studio = subparsers.add_parser("studio", help="start the local browser-based theme fitting room")
    studio.add_argument("--port", type=int, default=8765, help="loopback port (default: 8765)")
    studio.add_argument("--open", action="store_true", help="open the default browser")
    studio.set_defaults(handler=_studio)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)
