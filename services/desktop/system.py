"""Lo que la suite le pide al sistema: cómo se llama el usuario y abrir una dirección."""

from __future__ import annotations

import getpass
import webbrowser

try:
    import pwd
except ImportError:  # Windows no lo tiene.
    pwd = None


def user_name() -> str:
    """El nombre completo del usuario del equipo o, si no lo dice, el de su cuenta."""
    try:
        account = getpass.getuser()
        full = pwd.getpwnam(account).pw_gecos.split(",")[0].strip() if pwd else ""
    except (KeyError, OSError):
        return ""
    return full or account


def open_address(address: str) -> bool:
    """Abre una página o un correo en el programa del sistema. False si no hay con qué."""
    try:
        return webbrowser.open(address)
    except webbrowser.Error:
        return False
