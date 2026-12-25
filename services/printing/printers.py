"""Las impresoras del sistema y cómo se les manda un PDF. Hoy solo con CUPS, el de Linux."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass

# Segundos: un servidor de impresión que no responde no debe dejar la ventana esperando.
_ASK_S, _SEND_S = 5, 60
_RX_DISABLED = re.compile(r"^printer (\S+) disabled", re.MULTILINE)
_RX_DEFAULT = re.compile(r"^system default destination: (\S+)", re.MULTILINE)
# Por número de papel del archivo, su nombre en CUPS (PWG 5101.1).
_MEDIA = {
    1: "na_letter_8.5x11in",
    2: "na_letter_8.5x11in",
    3: "na_ledger_11x17in",
    5: "na_legal_8.5x14in",
    6: "na_invoice_5.5x8.5in",
    7: "na_executive_7.25x10.5in",
    8: "iso_a3_297x420mm",
    9: "iso_a4_210x297mm",
    10: "iso_a4_210x297mm",
    11: "iso_a5_148x210mm",
    13: "jis_b5_182x257mm",
    14: "na_foolscap_8.5x13in",
    16: "na_10x14_10x14in",
    17: "na_ledger_11x17in",
}


class PrinterError(Exception):
    """No se pudo imprimir, con el motivo para el usuario."""


@dataclass(frozen=True, slots=True)
class Printer:
    """is_ready es que recibe trabajos: apagada o pausada, el trabajo la espera."""

    name: str
    is_ready: bool
    is_default: bool


def find_printers() -> list[Printer]:
    """Las del sistema; ninguna si no hay con qué preguntarle."""
    if shutil.which("lpstat") is None:
        return []
    names = _ask("-e").split()
    default = _RX_DEFAULT.search(_ask("-d"))
    disabled = set(_RX_DISABLED.findall(_ask("-p")))
    return [
        Printer(name, name not in disabled, default is not None and name == default[1])
        for name in names
    ]


def send_to_printer(raw: bytes, printer: str, copies: int, title: str, paper: int | None) -> None:
    """Manda el PDF. paper es el de todas sus páginas; None si no es uno solo o no se conoce."""
    media = _MEDIA.get(paper) if paper is not None else None
    options = ["-o", f"media={media}"] if media else []
    order = ["lp", "-d", printer, "-n", str(copies), "-t", title, *options, "-"]
    try:
        run = subprocess.run(order, input=raw, capture_output=True, timeout=_SEND_S, check=False)
    except subprocess.TimeoutExpired as exc:
        raise PrinterError("La impresora no respondió a tiempo.") from exc
    except OSError as exc:
        raise PrinterError("El sistema no tiene con qué imprimir: falta CUPS.") from exc
    if run.returncode != 0:
        reason = run.stderr.decode(errors="replace").strip().removeprefix("lp: ")
        raise PrinterError(f"No se pudo imprimir en {printer}: {reason or 'sin más detalle'}.")


def _ask(option: str) -> str:
    """Lo que dice lpstat, siempre en inglés para poder leerlo."""
    try:
        run = subprocess.run(
            ["lpstat", option],
            capture_output=True,
            timeout=_ASK_S,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return run.stdout.decode(errors="replace")
