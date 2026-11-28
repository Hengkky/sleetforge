"""Color conversion, contrast, and palette utility functions."""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True, slots=True)
class RGB:
    r: int
    g: int
    b: int

    def __post_init__(self) -> None:
        if any(type(channel) is not int or not 0 <= channel <= 255 for channel in (self.r, self.g, self.b)):
            raise ValueError("RGB channels must be integers between 0 and 255")

    @classmethod
    def from_hex(cls, value: str) -> "RGB":
        if not isinstance(value, str):
            raise ValueError("Color must be a six-digit hexadecimal string")
        normalized = value.strip().removeprefix("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", normalized):
            raise ValueError(f"Expected a six-digit color, got {value!r}")
        try:
            return cls(*(int(normalized[index : index + 2], 16) for index in (0, 2, 4)))
        except ValueError as error:
            raise ValueError(f"Invalid hexadecimal color: {value!r}") from error

    @property
    def hex(self) -> str:
        return f"#{self.r:02X}{self.g:02X}{self.b:02X}"

    @property
    def normalized(self) -> tuple[float, float, float]:
        return self.r / 255, self.g / 255, self.b / 255

    @property
    def hls(self) -> tuple[float, float, float]:
        return colorsys.rgb_to_hls(*self.normalized)

    @property
    def hue(self) -> float:
        return self.hls[0]

    @property
    def lightness(self) -> float:
        return self.hls[1]

    @property
    def saturation(self) -> float:
        return self.hls[2]

    @property
    def chroma(self) -> float:
        red, green, blue = self.normalized
        return max(red, green, blue) - min(red, green, blue)

    @property
    def luminance(self) -> float:
        def linear(channel: int) -> float:
            value = channel / 255
            return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

        return 0.2126 * linear(self.r) + 0.7152 * linear(self.g) + 0.0722 * linear(self.b)

    def contrast(self, other: "RGB") -> float:
        brighter, darker = sorted((self.luminance, other.luminance), reverse=True)
        return (brighter + 0.05) / (darker + 0.05)

    def blend(self, other: "RGB", amount: float) -> "RGB":
        amount = _clamp(amount)
        return RGB(
            round(self.r + (other.r - self.r) * amount),
            round(self.g + (other.g - self.g) * amount),
            round(self.b + (other.b - self.b) * amount),
        )

    def with_hls(
        self,
        *,
        hue: float | None = None,
        lightness: float | None = None,
        saturation: float | None = None,
    ) -> "RGB":
        current_hue, current_lightness, current_saturation = self.hls
        red, green, blue = colorsys.hls_to_rgb(
            (current_hue if hue is None else hue) % 1.0,
            _clamp(current_lightness if lightness is None else lightness),
            _clamp(current_saturation if saturation is None else saturation),
        )
        return RGB(round(red * 255), round(green * 255), round(blue * 255))

    def distance(self, other: "RGB") -> float:
        return ((self.r - other.r) ** 2 + (self.g - other.g) ** 2 + (self.b - other.b) ** 2) ** 0.5


def ensure_contrast(foreground: RGB, background: RGB, minimum: float = 4.5) -> RGB:
    """Lighten a foreground until it reaches the requested contrast ratio."""

    candidate = foreground
    for step in range(21):
        if candidate.contrast(background) >= minimum:
            return candidate
        target_lightness = candidate.lightness + (1.0 - candidate.lightness) * ((step + 1) / 21)
        candidate = candidate.with_hls(lightness=target_lightness)
    return RGB(255, 255, 255)


def hue_distance(left: RGB, right: RGB) -> float:
    distance = abs(left.hue - right.hue)
    return min(distance, 1.0 - distance)


COOL_HUE_RANGES = ((0.44, 0.67),)
WARM_HUE_RANGES = ((0.00, 0.14), (0.88, 1.00))


def hue_in_ranges(hue: float, ranges: tuple[tuple[float, float], ...]) -> bool:
    return any(start <= hue <= end for start, end in ranges)


def is_cool(color: RGB) -> bool:
    return hue_in_ranges(color.hue, COOL_HUE_RANGES)


def is_warm(color: RGB) -> bool:
    return hue_in_ranges(color.hue, WARM_HUE_RANGES)
