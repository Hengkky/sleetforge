"""Dependency-free SVG preview renderer."""

from __future__ import annotations

from html import escape
from pathlib import Path

from .model import Palette


def render_preview(palette: Palette, output: Path) -> None:
    roles = [
        "background",
        "surface",
        "surface_raised",
        "surface_highest",
        "primary",
        "secondary",
        "accent",
        "foreground",
        "muted",
        "error",
        "warning",
        "success",
    ]
    swatches = []
    for index, role in enumerate(roles):
        column = index % 6
        row = index // 6
        x = 92 + column * 236
        y = 672 + row * 84
        color = getattr(palette, role)
        swatches.append(
            f'<rect x="{x}" y="{y}" width="58" height="58" rx="12" fill="{color}"/>'
            f'<text x="{x + 72}" y="{y + 24}" class="small">{escape(role)}</text>'
            f'<text x="{x + 72}" y="{y + 48}" class="hex">{color}</text>'
        )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900" role="img">
  <title>{escape(palette.name)} theme preview</title>
  <defs>
    <linearGradient id="backdrop" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{palette.background_deep}"/>
      <stop offset="1" stop-color="{palette.surface_raised}"/>
    </linearGradient>
    <filter id="shadow"><feDropShadow dx="0" dy="18" stdDeviation="24" flood-opacity="0.38"/></filter>
    <style>
      text {{ font-family: "JetBrains Mono", monospace; }}
      .muted {{ fill: {palette.muted}; font-size: 17px; }}
      .small {{ fill: {palette.foreground}; font-size: 15px; }}
      .hex {{ fill: {palette.muted}; font-size: 13px; }}
    </style>
  </defs>
  <rect width="1600" height="900" fill="url(#backdrop)"/>
  <path d="M0 510 280 262 470 420 760 146 1010 430 1280 226 1600 470V900H0Z" fill="{palette.background}" opacity="0.72"/>
  <g transform="translate(92 76)">
    <text y="24" fill="{palette.primary}" font-size="18" letter-spacing="7">SLEETFORGE / GENERATED SYSTEM</text>
    <text y="102" fill="{palette.foreground_bright}" font-size="58" font-weight="700">{escape(palette.name)}</text>
    <text y="148" class="muted">One image. One palette. Every surface in sync.</text>
  </g>
  <g transform="translate(92 286)" filter="url(#shadow)">
    <rect width="900" height="304" rx="24" fill="{palette.surface}" stroke="{palette.muted_dark}"/>
    <rect width="900" height="48" rx="24" fill="{palette.surface_raised}"/>
    <circle cx="28" cy="24" r="6" fill="{palette.error}"/>
    <circle cx="50" cy="24" r="6" fill="{palette.warning}"/>
    <circle cx="72" cy="24" r="6" fill="{palette.success}"/>
    <text x="32" y="94" fill="{palette.primary}" font-size="18">~/projects/sleetforge</text>
    <text x="32" y="134" fill="{palette.muted}" font-size="17">$ sleetforge generate winter.jpg</text>
    <text x="32" y="180" fill="{palette.secondary}" font-size="17">extracting 8 dominant clusters...</text>
    <text x="32" y="218" fill="{palette.success}" font-size="17">rendered 7 component themes</text>
    <text x="32" y="262" fill="{palette.foreground_bright}" font-size="17">done</text>
    <rect x="82" y="245" width="10" height="24" fill="{palette.accent}"/>
  </g>
  <g transform="translate(1040 286)" filter="url(#shadow)">
    <rect width="468" height="304" rx="24" fill="{palette.surface_raised}" stroke="{palette.muted_dark}"/>
    <text x="30" y="50" fill="{palette.foreground_bright}" font-size="20">SYSTEM SIGNAL</text>
    <rect x="30" y="78" width="408" height="1" fill="{palette.muted_dark}"/>
    <text x="30" y="124" class="muted">primary</text>
    <rect x="190" y="104" width="248" height="28" rx="14" fill="{palette.primary}"/>
    <text x="30" y="174" class="muted">secondary</text>
    <rect x="190" y="154" width="188" height="28" rx="14" fill="{palette.secondary}"/>
    <text x="30" y="224" class="muted">accent</text>
    <rect x="190" y="204" width="216" height="28" rx="14" fill="{palette.accent}"/>
    <text x="30" y="274" fill="{palette.success}" font-size="16">contrast / pass</text>
  </g>
  <g>{''.join(swatches)}</g>
</svg>
'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8")
