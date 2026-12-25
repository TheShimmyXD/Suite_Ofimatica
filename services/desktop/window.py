"""Busca la ventana de Tauri ya compilada y la abre."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

BINARY = "suite-ofimatica-desktop"
_SOURCE = Path("desktop", "src-tauri")
# La copia que deja install.sh antes de borrar la carpeta de compilación.
_INSTALLED = Path("desktop", "bin")


class WindowError(Exception):
    """La ventana no se pudo abrir."""


def window_binary(root: Path) -> Path:
    """La ventana recién compilada; si no hay, la copia instalada."""
    name = f"{BINARY}.exe" if sys.platform == "win32" else BINARY
    built = _build_folder(root) / "release" / name
    installed = root / _INSTALLED / name
    found = installed if installed.is_file() and not built.is_file() else built
    return found.resolve()


def _build_folder(root: Path) -> Path:
    """Dónde compila Cargo: su configuración local puede llevarlo a una carpeta compartida."""
    source = root / _SOURCE
    config = source / ".cargo" / "config.toml"
    if not config.is_file():
        return source / "target"
    settings = tomllib.loads(config.read_text(encoding="utf-8"))
    return source / settings.get("build", {}).get("target-dir", "target")


def open_window(binary: Path, root: Path, book: Path | None = None) -> int:
    """Abre la ventana y espera a que se cierre. Devuelve su código de salida."""
    if not binary.is_file():
        raise WindowError(
            "La ventana no está compilada. Con Node y Rust instalados: ./install.sh, o "
            "cd web && npm ci && npm run tauri build -- --no-bundle"
        )
    # La ruta va completa: la ventana corre desde la carpeta del proyecto.
    arguments = [str(book.resolve())] if book else []
    return subprocess.run([str(binary), *arguments], cwd=root, check=False).returncode
