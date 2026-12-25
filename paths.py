from __future__ import annotations

import os
from pathlib import Path

# Raíz del proyecto: la carpeta donde vive este archivo.
ROOT = Path(__file__).resolve().parent

# Copias de libros reales para probar. Solo lectura y nunca van a Git.
SAMPLES_DIR = ROOT / "libros"
# Todo libro que escribe la aplicación durante las pruebas a mano. Nunca va a Git.
OUTPUT_DIR = ROOT / "salida"
# Libros propios y recortados, sin datos de nadie. Estos sí se versionan.
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "xlsx"
# Los mismos, cambiados o solo guardados por Excel, para comparar versiones.
VERSIONS_DIR = ROOT / "tests" / "fixtures" / "versions"

LOG_DIR = ROOT / "logs"
LOG_FILE = LOG_DIR / "suite.log"

# Puerto y token de la API mientras corre. Se borra al apagar y nunca va a Git.
API_SESSION_JSON = LOG_DIR / "api_session.json"


def user_data_dir() -> Path:
    """Lo que la suite recuerda de una sesión a otra: recientes y copias de recuperación."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(base) / "SuiteOfimatica"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "suite-ofimatica"
