"""El acceso de la suite en el menú de aplicaciones de Linux (formato freedesktop)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from services.desktop.window import BINARY

APP_ID = "suite-ofimatica"
_ICON = Path("desktop", "src-tauri", "icons", "256x256.png")
# Lo que ofrece "Abrir con". No cambia el programa predeterminado.
_TYPES = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel.sheet.macroEnabled.12",
    "text/csv",
)


def data_home() -> Path:
    """Carpeta de datos del usuario."""
    value = os.environ.get("XDG_DATA_HOME", "").strip()
    return Path(value) if value else Path.home() / ".local" / "share"


def desktop_entry(root: Path, python: Path, icon: Path) -> str:
    """El contenido del acceso. La clase es la de la ventana: así el panel la agrupa con él."""
    lines = {
        "Type": "Application",
        "Version": "1.0",
        "Name": "Suite Ofimática",
        "GenericName": "Hojas de cálculo",
        "Comment": "Abre, edita y guarda archivos de Excel",
        "Exec": f"{_quoted(python)} {_quoted(root / 'main.py')} ventana %f",
        "Path": str(root),
        "Icon": str(icon),
        "Terminal": "false",
        "Categories": "Office;Spreadsheet;",
        "Keywords": "excel;xlsx;csv;hoja;calculo;libro;",
        "MimeType": "".join(f"{kind};" for kind in _TYPES),
        "StartupWMClass": BINARY,
        "StartupNotify": "true",
    }
    return "\n".join(["[Desktop Entry]", *(f"{key}={value}" for key, value in lines.items()), ""])


def install_launcher(root: Path, python: Path, home: Path) -> Path:
    """Copia el ícono y escribe el acceso en home. Devuelve la ruta del acceso."""
    icon = home / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png"
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / _ICON, icon)
    entry = home / "applications" / f"{APP_ID}.desktop"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(desktop_entry(root, python, icon), encoding="utf-8")
    return entry


def _quoted(path: Path) -> str:
    """Un argumento de Exec: entre comillas, con lo reservado escapado y % doble."""
    text = str(path)
    for char in '\\"`$':
        text = text.replace(char, f"\\{char}")
    # La clave Exec se lee dos veces: cada barra invertida va doble.
    return '"' + text.replace("\\", "\\\\").replace("%", "%%") + '"'
