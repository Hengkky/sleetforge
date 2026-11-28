"""Core palette data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .color import RGB


@dataclass(frozen=True, slots=True)
class Palette:
    name: str
    background: str
    background_deep: str
    surface: str
    surface_raised: str
    surface_highest: str
    primary: str
    secondary: str
    accent: str
    foreground: str
    foreground_bright: str
    muted: str
    muted_dark: str
    error: str
    warning: str
    success: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Palette":
        if not isinstance(data, dict):
            raise ValueError("Palette must be a JSON object")
        return cls(**{field: data[field] for field in cls.__dataclass_fields__})

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    def color(self, role: str) -> RGB:
        value = getattr(self, role)
        return RGB.from_hex(value)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or len(self.name) > 64
            or any(not char.isprintable() for char in self.name)
        ):
            errors.append("name must be 1-64 printable characters and not blank")
        for role in self.__dataclass_fields__:
            if role == "name":
                continue
            try:
                RGB.from_hex(getattr(self, role))
            except ValueError as error:
                errors.append(f"{role}: {error}")

        if not errors:
            ratio = self.color("foreground").contrast(self.color("background"))
            if ratio < 4.5:
                errors.append(f"foreground contrast is {ratio:.2f}; expected at least 4.5")
            bright_ratio = self.color("foreground_bright").contrast(self.color("surface"))
            if bright_ratio < 4.5:
                errors.append(f"bright foreground contrast is {bright_ratio:.2f}; expected at least 4.5")
        return errors
