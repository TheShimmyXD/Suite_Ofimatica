"""Los libros reales no pueden llegar a Git; los fixtures propios si."""

from __future__ import annotations

import subprocess

import pytest

from paths import FIXTURES_DIR, OUTPUT_DIR, ROOT, SAMPLES_DIR


def is_ignored(path) -> bool:
    """True si Git ignora la ruta. El archivo no tiene que existir."""
    # En un segundo arbol de Git estas carpetas son enlaces: Git no entra, y cuenta el enlace.
    path = next((parent for parent in path.parents if parent.is_symlink()), path)
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", str(path)], cwd=ROOT, check=False
    )
    # 0 = ignorado, 1 = no ignorado; otro valor es un fallo de Git, no una respuesta.
    assert result.returncode in (0, 1)
    return result.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        SAMPLES_DIR / "sample.xlsx",
        SAMPLES_DIR / "notes.txt",
        OUTPUT_DIR / "sample.xlsx",
        ROOT / "sample.xlsx",
        ROOT / "domain" / "sample.xlsm",
        ROOT / "tests" / "sample.docx",
        ROOT / "tests" / ".guardando-ab12.xlsx",
        ROOT / "tests" / "sample.respaldo.xlsm",
    ],
)
def test_real_books_are_ignored(path):
    assert is_ignored(path)


@pytest.mark.parametrize("name", ["shapes.xlsx", "activex.xlsm"])
def test_own_fixtures_are_versioned(name):
    assert not is_ignored(FIXTURES_DIR / name)
