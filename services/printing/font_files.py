"""Dónde está el archivo de cada letra, para llevarla dentro del PDF."""

from __future__ import annotations

import logging
import os
import re
import shutil
import struct
import subprocess
from functools import lru_cache
from pathlib import Path

try:
    import winreg
except ImportError:  # Solo lo tiene Windows.
    winreg = None

logger = logging.getLogger(__name__)

OWN_FONTS = Path(__file__).resolve().parent / "fonts"
# Las que miden lo mismo que otra de Microsoft: valen en su lugar.
TWINS = {
    "calibri": "carlito",
    "arial": "liberation sans",
    "arial narrow": "liberation sans narrow",
    "times new roman": "liberation serif",
    "courier new": "liberation mono",
    "cambria": "caladea",
}
# Donde se busca un signo que la letra pedida no tiene.
FALLBACK_FAMILIES = ("Arial", "DejaVu Sans", "Segoe UI Symbol")
_REGISTRY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
_RX_KIND = re.compile(r"\s*\((?:TrueType|OpenType)\)$")
_TRUETYPE = (b"\x00\x01\x00\x00", b"true")
_SEARCH_S = 10


@lru_cache(maxsize=256)
def font_file(family: str, bold: bool, italic: bool) -> Path | None:
    """El archivo de una letra instalada o de su gemela; None si no hay ninguna que sirva."""
    found = _installed(family, bold, italic)
    if found is not None and _is_truetype(found):
        return found
    return own_font(bold, italic) if family.casefold() in ("calibri", "carlito") else None


def own_font(bold: bool, italic: bool) -> Path:
    """Carlito, que va con la suite y mide lo mismo que Calibri."""
    look = ("Bold" if bold else "") + ("Italic" if italic else "")
    return OWN_FONTS / f"Carlito-{look or 'Regular'}.ttf"


def _installed(family: str, bold: bool, italic: bool) -> Path | None:
    if winreg is not None:
        return _from_registry(family, bold, italic)
    return _from_fontconfig(family, bold, italic)


def _from_registry(family: str, bold: bool, italic: bool) -> Path | None:
    look = " ".join(word for word, wanted in (("Bold", bold), ("Italic", italic)) if wanted)
    file = _registry_fonts().get(f"{family} {look}".strip().casefold())
    if file is None:
        return None
    path = Path(file)
    return path if path.is_absolute() else Path(os.environ["WINDIR"]) / "Fonts" / file


@lru_cache(maxsize=1)
def _registry_fonts() -> dict[str, str]:
    """El nombre de cada letra instalada y su archivo; las del usuario van con su ruta entera."""
    found: dict[str, str] = {}
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, _REGISTRY) as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name, file, _ = winreg.EnumValue(key, index)
                    found[_RX_KIND.sub("", name).casefold()] = file
        except OSError:
            continue
    return found


def _from_fontconfig(family: str, bold: bool, italic: bool) -> Path | None:
    """fc-match siempre da alguna: solo vale si es la pedida o su gemela."""
    program = shutil.which("fc-match")
    if program is None:
        return None
    look = f":weight={'200' if bold else '80'}:slant={'100' if italic else '0'}"
    pattern = re.sub(r"([\\:,-])", r"\\\1", family) + look
    try:
        run = subprocess.run(
            [program, "-f", "%{family}|%{file}", pattern],
            capture_output=True, text=True, timeout=_SEARCH_S, check=True,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("No se pudo buscar una letra: %s.", type(exc).__name__)
        return None
    names, _, file = run.stdout.partition("|")
    wanted = family.casefold()
    has = {name.strip().casefold() for name in names.split(",")}
    return Path(file) if {wanted, TWINS.get(wanted, wanted)} & has else None


def _is_truetype(path: Path) -> bool:
    """El PDF no admite tal cual las que guardan sus trazos de otra forma (OpenType con CFF)."""
    try:
        with path.open("rb") as handle:
            return handle.read(4) in _TRUETYPE
    except OSError:
        return False


@lru_cache(maxsize=256)
def line_parts(path: Path) -> tuple[float, float]:
    """
    Lo que Windows reserva por encima y por debajo de la línea en que se apoya el texto, como parte
    del tamaño: usWinAscent y usWinDescent, de la tabla OS/2. Abajo va también lo que deja entre
    líneas, que Excel cuenta: en Arial, 0,033.
    """
    data = path.read_bytes()
    tables = {
        data[at : at + 4]: struct.unpack(">I", data[at + 8 : at + 12])[0]
        for at in range(12, 12 + 16 * struct.unpack(">H", data[4:6])[0], 16)
    }
    units = struct.unpack(">H", data[tables[b"head"] + 18 : tables[b"head"] + 20])[0]
    ascent, descent = struct.unpack(">HH", data[tables[b"OS/2"] + 74 : tables[b"OS/2"] + 78])
    rise, fall, gap = struct.unpack(">hhh", data[tables[b"hhea"] + 4 : tables[b"hhea"] + 10])
    between = max(gap - (ascent + descent - (rise - fall)), 0)
    return ascent / units, (descent + between) / units
