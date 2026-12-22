"""Busca la ventana de Tauri ya compilada y la abre."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BINARY = "suite-ofimatica-desktop"
# La compilación de Tauri se comparte entre proyectos (desktop/src-tauri/.cargo/config.toml).
_TARGET = Path("..", "jacck_common", "rust", "target", "release")


class WindowError(Exception):
    """La ventana no se pudo abrir."""


def window_binary(root: Path) -> Path:
    suffix = ".exe" if sys.platform == "win32" else ""
    return (root / _TARGET / f"{BINARY}{suffix}").resolve()


def open_window(binary: Path, root: Path, book: Path | None = None) -> int:
    """Abre la ventana y espera a que se cierre. Devuelve su código de salida."""
    if not binary.is_file():
        raise WindowError(
            "La ventana no está compilada. Con Node y Rust instalados: "
            "cd web && npm ci && npm run tauri build -- --no-bundle"
        )
    # La ruta va completa: la ventana corre desde la carpeta del proyecto.
    arguments = [str(book.resolve())] if book else []
    return subprocess.run([str(binary), *arguments], cwd=root, check=False).returncode
