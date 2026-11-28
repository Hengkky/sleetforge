"""Deterministic palette extraction backed by FFmpeg and weighted k-means."""

from __future__ import annotations

import math
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .color import RGB, ensure_contrast, hue_distance, is_cool, is_warm
from .model import Palette


TEMPERATURES = ("cool", "warm", "source")

_STRONG_CHROMA = 0.055
_MIN_USABLE_CHROMA = 0.008


@dataclass(frozen=True, slots=True)
class Cluster:
    color: RGB
    count: int


def read_pixels(image: Path, size: int = 48) -> list[RGB]:
    if not 8 <= size <= 256:
        raise ValueError("Sample size must be between 8 and 256")
    image = image.resolve()
    if not image.is_file():
        raise FileNotFoundError(image)
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("FFmpeg is required to read images")

    command = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-i",
        str(image),
        "-vf",
        f"scale={size}:{size}",
        "-frames:v",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    try:
        result = subprocess.run(
            command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Image decoding exceeded the 30-second limit") from error
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FFmpeg could not decode {image}: {message}")

    expected = size * size * 3
    if len(result.stdout) != expected:
        raise RuntimeError(f"Expected {expected} RGB bytes, received {len(result.stdout)}")
    return [RGB(*result.stdout[index : index + 3]) for index in range(0, expected, 3)]


def _quantize(pixels: list[RGB], step: int = 12) -> Counter[RGB]:
    def channel(value: int) -> int:
        return min(255, round(value / step) * step)

    return Counter(RGB(channel(pixel.r), channel(pixel.g), channel(pixel.b)) for pixel in pixels)


def _weighted_mean(points: list[tuple[RGB, int]]) -> RGB:
    weight = sum(count for _, count in points)
    if weight == 0:
        return RGB(0, 0, 0)
    return RGB(
        round(sum(color.r * count for color, count in points) / weight),
        round(sum(color.g * count for color, count in points) / weight),
        round(sum(color.b * count for color, count in points) / weight),
    )


def cluster_pixels(pixels: list[RGB], clusters: int = 8, iterations: int = 24) -> list[Cluster]:
    if not pixels:
        raise ValueError("Cannot cluster an empty pixel list")
    if clusters < 2:
        raise ValueError("At least two clusters are required")
    if iterations < 1:
        raise ValueError("At least one iteration is required")

    weighted = list(_quantize(pixels).items())
    cluster_count = min(clusters, len(weighted))
    first = max(weighted, key=lambda item: item[1])[0]
    centroids = [first]

    while len(centroids) < cluster_count:
        candidate = max(
            weighted,
            key=lambda item: min(item[0].distance(center) ** 2 for center in centroids)
            * math.sqrt(item[1]),
        )[0]
        if candidate in centroids:
            break
        centroids.append(candidate)

    assignments: list[list[tuple[RGB, int]]] = [[] for _ in centroids]
    for _ in range(iterations):
        assignments = [[] for _ in centroids]
        for color, count in weighted:
            index = min(range(len(centroids)), key=lambda current: color.distance(centroids[current]))
            assignments[index].append((color, count))

        updated = [
            _weighted_mean(group) if group else centroids[index]
            for index, group in enumerate(assignments)
        ]
        if updated == centroids:
            break
        centroids = updated

    result = [
        Cluster(centroids[index], sum(count for _, count in group))
        for index, group in enumerate(assignments)
        if group
    ]
    return sorted(result, key=lambda cluster: cluster.count, reverse=True)


def _accent_color(color: RGB, *, lightness: float, minimum_saturation: float = 0.42) -> RGB:
    return color.with_hls(
        lightness=lightness,
        saturation=max(color.saturation, minimum_saturation),
    )


def _candidate_clusters(clusters: list[Cluster], temperature: str) -> list[Cluster]:
    if temperature not in TEMPERATURES:
        raise ValueError(f"Unknown temperature: {temperature}")

    usable = [
        cluster
        for cluster in clusters
        if 0.06 <= cluster.color.lightness <= 0.96
        and cluster.color.chroma >= _MIN_USABLE_CHROMA
    ]
    candidates = usable or clusters
    strong = [cluster for cluster in candidates if cluster.color.chroma >= _STRONG_CHROMA]
    if strong:
        candidates = strong

    if temperature == "cool":
        preferred = [cluster for cluster in candidates if is_cool(cluster.color)]
    elif temperature == "warm":
        preferred = [cluster for cluster in candidates if is_warm(cluster.color)]
    else:
        preferred = []
    return preferred or candidates


def derive_palette(
    name: str, clusters: list[Cluster], temperature: str = "cool", seed: RGB | None = None
) -> Palette:
    if not clusters or any(cluster.count <= 0 for cluster in clusters):
        raise ValueError("At least one cluster with a positive pixel count is required")

    darkest = min(clusters, key=lambda cluster: cluster.color.luminance).color
    brightest = max(clusters, key=lambda cluster: cluster.color.luminance).color
    candidates = _candidate_clusters(clusters, temperature)
    total = sum(cluster.count for cluster in candidates) or 1

    def primary_score(cluster: Cluster) -> float:
        population = cluster.count / total
        useful_lightness = 1.0 - abs(cluster.color.lightness - 0.52)
        return (
            cluster.color.chroma * 4.5
            + cluster.color.saturation * 1.2
            + population * 0.55
            + useful_lightness * 0.30
        )

    primary_cluster = max(candidates, key=primary_score)
    has_color = any(cluster.color.chroma >= _MIN_USABLE_CHROMA for cluster in clusters)
    if seed is not None:
        primary = _accent_color(seed, lightness=0.68, minimum_saturation=seed.saturation)
    elif not has_color:
        fallback = {"cool": "#70C8CF", "warm": "#D9A071", "source": "#ADADAD"}
        primary = RGB.from_hex(fallback[temperature])
    else:
        primary = _accent_color(primary_cluster.color, lightness=0.68)

    alternatives = [cluster for cluster in candidates if cluster is not primary_cluster]
    if alternatives:
        def secondary_score(cluster: Cluster) -> float:
            distance = hue_distance(primary_cluster.color, cluster.color)
            useful_distance = min(distance, 0.22) / 0.22
            return (
                useful_distance * 1.1
                + cluster.color.chroma * 4.0
                + cluster.count / total * 0.30
            )

        secondary_cluster = max(alternatives, key=secondary_score)
        secondary_distance = hue_distance(primary_cluster.color, secondary_cluster.color)
    else:
        secondary_distance = 0.0

    if secondary_distance < 0.045 or seed is not None or not has_color:
        if temperature == "cool":
            offset = 0.10 if primary.hue < 0.56 else -0.10
        elif temperature == "warm":
            offset = 0.09 if primary.hue < 0.35 else -0.09
        else:
            offset = 0.09
        secondary = primary.with_hls(
            hue=primary.hue + offset,
            lightness=0.72,
            saturation=0.0 if not has_color and seed is None and temperature == "source" else 0.38,
        )
    else:
        secondary = _accent_color(secondary_cluster.color, lightness=0.72, minimum_saturation=0.30)

    background = darkest.with_hls(
        hue=primary.hue if darkest.chroma < _MIN_USABLE_CHROMA else darkest.hue,
        lightness=min(0.055, darkest.lightness * 0.42),
        saturation=0.0 if not has_color and temperature == "source" and seed is None
        else min(0.55, max(0.18, darkest.saturation)),
    )
    background_deep = background.blend(RGB(0, 3, 6), 0.42)
    surface = background.blend(primary, 0.10).blend(RGB(255, 255, 255), 0.025)
    surface_raised = background.blend(primary, 0.16).blend(RGB(255, 255, 255), 0.04)
    surface_highest = background.blend(secondary, 0.21).blend(RGB(255, 255, 255), 0.055)

    foreground_seed = brightest.with_hls(
        lightness=max(0.90, brightest.lightness),
        saturation=min(0.16, brightest.saturation),
    )
    foreground = ensure_contrast(foreground_seed, background)
    foreground_bright = ensure_contrast(foreground.with_hls(lightness=0.97), surface)
    muted = ensure_contrast(background.blend(foreground, 0.47), surface_highest)
    muted_dark = background.blend(foreground, 0.31)
    accent = primary.blend(secondary, 0.38).with_hls(lightness=0.64)

    palette = Palette(
        name=name,
        background=background.hex,
        background_deep=background_deep.hex,
        surface=surface.hex,
        surface_raised=surface_raised.hex,
        surface_highest=surface_highest.hex,
        primary=primary.hex,
        secondary=secondary.hex,
        accent=accent.hex,
        foreground=foreground.hex,
        foreground_bright=foreground_bright.hex,
        muted=muted.hex,
        muted_dark=muted_dark.hex,
        error="#FF8296",
        warning="#E7C786",
        success="#A8D3A7",
    )
    errors = palette.validate()
    if errors:
        raise ValueError("Derived palette is invalid: " + "; ".join(errors))
    return palette


def extract_palette(
    image: Path,
    name: str,
    cluster_count: int = 8,
    temperature: str = "cool",
    seed: RGB | None = None,
) -> tuple[Palette, list[Cluster]]:
    clusters = cluster_pixels(read_pixels(image), clusters=cluster_count)
    return derive_palette(name, clusters, temperature, seed), clusters
