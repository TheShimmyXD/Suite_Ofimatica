"""Colores del libro en RGB: los del tema, los de la tabla y los que pide un formato de número."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass

from domain.sheets.styles import Color, ColorKind

# Tema de Office de 2007 a 2010, el que rige si el libro no trae uno. En el orden en que lo
# nombra una celda: fondo 1, texto 1, fondo 2, texto 2, seis acentos y dos enlaces.
OFFICE_THEME = (
    *("FFFFFF", "000000", "EEECE1", "1F497D"),
    *("4F81BD", "C0504D", "9BBB59", "8064A2", "4BACC6", "F79646"),
    *("0000FF", "800080"),
)
_BASIC = ("000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF")
# Tabla de ECMA-376, parte 1, 18.8.27. Los 8 primeros se repiten.
INDEXED = (
    *_BASIC,
    *_BASIC,
    *("800000", "008000", "000080", "808000", "800080", "008080", "C0C0C0", "808080"),
    *("9999FF", "993366", "FFFFCC", "CCFFFF", "660066", "FF8080", "0066CC", "CCCCFF"),
    *("000080", "FF00FF", "FFFF00", "00FFFF", "800080", "800000", "008080", "0000FF"),
    *("00CCFF", "CCFFFF", "CCFFCC", "FFFF99", "99CCFF", "FF99CC", "CC99FF", "FFCC99"),
    *("3366FF", "33CCCC", "99CC00", "FFCC00", "FF9900", "FF6600", "666699", "969696"),
    *("003366", "339966", "003300", "333300", "993300", "993366", "333399", "333333"),
)
_NAMED = {
    "NEGRO": "000000",
    "AZUL": "0000FF",
    "CIAN": "00FFFF",
    "VERDE": "00FF00",
    "MAGENTA": "FF00FF",
    "ROJO": "FF0000",
    "BLANCO": "FFFFFF",
    "AMARILLO": "FFFF00",
}
# [Color 1] es el 8 de la tabla.
_FIRST_OF_FORMAT = 7
_FULL = 255
# Windows mide el tono, la luz y la saturación de 0 a 240.
_HLS = 240
# Los tonos que ofrece Excel de cada color del tema, según lo claro que sea.
_TINTS = (
    (0.0, (0.5, 0.35, 0.25, 0.15, 0.05)),
    (0.2, (0.9, 0.75, 0.5, 0.25, 0.1)),
    (0.8, (0.8, 0.6, 0.4, -0.25, -0.5)),
    (0.999, (-0.1, -0.25, -0.5, -0.75, -0.9)),
    (1.0, (-0.05, -0.15, -0.25, -0.35, -0.5)),
)
# Los diez primeros del tema; los dos que siguen son de los enlaces.
_OFFERED = 10


@dataclass(frozen=True, slots=True)
class Palette:
    """Las tablas de colores de un libro, en RRGGBB."""

    theme: tuple[str, ...] = OFFICE_THEME
    indexed: tuple[str, ...] = INDEXED

    def css(self, color: Color | None) -> str | None:
        """#rrggbb, o None si es el automático o no está en las tablas."""
        if color is None or color.kind is ColorKind.AUTO:
            return None
        if color.kind is ColorKind.RGB:
            # Con transparencia o sin ella, Excel lo pinta opaco.
            base = str(color.value)[-6:]
        else:
            table = self.theme if color.kind is ColorKind.THEME else self.indexed
            index = int(color.value)
            if not 0 <= index < len(table):
                # 64 y 65 son el texto y el fondo de Windows.
                return None
            base = table[index]
        return f"#{_tinted(base, color.tint)}".lower()

    def theme_shades(self) -> list[list[str]]:
        """Los colores del tema como los ofrece Excel: por color, el puro y sus cinco tonos."""
        found = []
        for index, base in enumerate(self.theme[:_OFFERED]):
            _, light, _ = colorsys.rgb_to_hls(*(value / _FULL for value in _channels(base)))
            tints = next(tints for most, tints in _TINTS if light <= most)
            colors = [Color(ColorKind.THEME, index, tint) for tint in (0.0, *tints)]
            found.append([self.css(color) or "" for color in colors])
        return found

    def css_of_format(self, name: str | None) -> str | None:
        """Color de una sección de formato: ROJO o COLOR 10."""
        if name is None:
            return None
        if name in _NAMED:
            return f"#{_NAMED[name]}".lower()
        index = int(name.removeprefix("COLOR")) + _FIRST_OF_FORMAT
        return f"#{self.indexed[index]}".lower() if index < len(self.indexed) else None


def mix(front: str, back: str, share: float) -> str:
    """Dos colores #rrggbb mezclados: share es la parte del primero."""
    pairs = zip(_channels(front[1:]), _channels(back[1:]), strict=True)
    return "#" + "".join(f"{round(a * share + b * (1 - share)):02x}" for a, b in pairs)


def adjusted(color: str, steps: list[tuple[str, float]]) -> str:
    """
    Un color de dibujo, RRGGBB, con sus cambios en orden (ECMA-376, parte 1, 20.1.2.3). Sale
    #rrggbb, o #rrggbbaa si es transparente.
    """
    channels, alpha = [value / _FULL for value in _channels(color)], 1.0
    for name, value in steps:
        if name == "alpha":
            alpha = value
        elif name in ("shade", "tint"):
            # Office mezcla con negro o con blanco sobre la luz, no sobre el número del color.
            white = 1 - value if name == "tint" else 0
            channels = [_to_srgb(_to_light(item) * value + white) for item in channels]
        elif name in _LIGHT_STEPS:
            hue, light, saturation = colorsys.rgb_to_hls(*channels)
            light, saturation = _LIGHT_STEPS[name](light, saturation, value)
            channels = colorsys.hls_to_rgb(hue, _within(light), _within(saturation))
    if alpha < 1:
        channels = [*channels, alpha]
    return "#" + "".join(f"{round(_within(item) * _FULL):02x}" for item in channels)


_LIGHT_STEPS = {
    "lumMod": lambda light, saturation, value: (light * value, saturation),
    "lumOff": lambda light, saturation, value: (light + value, saturation),
    "satMod": lambda light, saturation, value: (light, saturation * value),
    "satOff": lambda light, saturation, value: (light, saturation + value),
}


def _within(value: float) -> float:
    return min(1.0, max(0.0, value))


def _to_light(value: float) -> float:
    """De sRGB a luz lineal (IEC 61966-2-1)."""
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _to_srgb(value: float) -> float:
    return value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055


def _tinted(base: str, tint: float) -> str:
    """
    El tinte cambia la luminosidad (ECMA-376, parte 1, 18.8.19). Excel hace la cuenta con los
    enteros de Windows, de 0 a 240: medido en tests/fixtures/excel_tints.json.
    """
    if not tint:
        return base
    channels = _channels(base)
    most, least = max(channels), min(channels)
    total, spread = most + least, most - least
    light = (total * _HLS + _FULL) // (2 * _FULL)
    hue = saturation = 0
    if spread:
        part = total if light <= _HLS // 2 else 2 * _FULL - total
        saturation = (spread * _HLS + part // 2) // part
        red, green, blue = (((most - item) * 40 + spread // 2) // spread for item in channels)
        if channels[0] == most:
            hue = blue - green
        elif channels[1] == most:
            hue = 80 + red - blue
        else:
            hue = 160 + green - red
    # 240 * 0.1 puede dar 23.999999.
    light = int((light * (1 + tint) if tint < 0 else light * (1 - tint) + _HLS * tint) + 1e-6)
    return "".join(f"{_channel(hue + turn, light, saturation):02x}" for turn in (80, 0, -80))


def _channel(hue: int, light: int, saturation: int) -> int:
    """Un canal, de 0 a 255, como lo da ColorHLSToRGB de Windows."""
    product = (light * saturation + _HLS // 2) // _HLS
    high = light + product if light <= _HLS // 2 else light + saturation - product
    low, hue = 2 * light - high, hue % _HLS
    if hue >= 80:
        # Baja de 120 a 160 como sube de 0 a 40.
        hue = 160 - hue if hue > 120 else 40
    value = low + ((high - low) * min(max(hue, 0), 40) + 20) // 40
    return (value * _FULL + _HLS // 2) // _HLS


def _channels(color: str) -> tuple[int, int, int]:
    return int(color[:2], 16), int(color[2:4], 16), int(color[4:6], 16)
