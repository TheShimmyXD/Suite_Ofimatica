"""
Mide si la ventana de Tauri recorre un libro sin tirones: cada hoja de arriba abajo y hacia la
derecha, a 6000 píxeles por segundo, y 20 saltos lejanos en la hoja con más filas.

Uso: python -m bench.scroll_window <libro> [--hojas 15,17] [--zoom 75] [--comparar]. Con --comparar
no mide: busca píxeles que difieran entre lo que se corre al desplazar y lo mismo pintado entero.
Antes hay que compilar la ventana. Solo salen tiempos: nada del libro. La ventana debe quedar a la
vista: tapada, el sistema deja de pintarla.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from paths import ROOT

BINARY = ROOT.parent / "jacck_common/rust/target/release/suite-ofimatica-desktop"
STORE = Path("local.suiteofimatica.desktop/localstorage/tauri_localhost_0.localstorage")
TIMEOUT_S = 300
# Tres cuadros seguidos sin pintar a 60 por segundo: desde ahí se nota.
HITCH_MS = 50
# Diferencias que se listan; el total sale siempre.
SHOWN = 12


def leave_mark(store: Path, options: dict) -> None:
    """Pone la marca que lee main.tsx, en la tabla que usa WebKitGTK (valores en UTF-16)."""
    store.parent.mkdir(parents=True)
    with sqlite3.connect(store) as base:
        base.execute(
            # Igual a la suya letra por letra: si difiere, WebKit la descarta.
            "CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, "
            "value BLOB NOT NULL ON CONFLICT FAIL)"
        )
        base.execute(
            "INSERT INTO ItemTable VALUES ('scroll-bench', ?)",
            (json.dumps(options).encode("utf-16-le"),),
        )
    base.close()


def read_result(store: Path) -> dict | None:
    base = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    try:
        query = "SELECT value FROM ItemTable WHERE key = 'scroll-bench-result'"
        row = base.execute(query).fetchone()
    except sqlite3.OperationalError:
        # WebKit está escribiendo.
        return None
    finally:
        base.close()
    return row and json.loads(row[0].decode("utf-16-le"))


def run_window(book: Path, options: dict) -> dict:
    # WebKit puede seguir escribiendo un momento después de cerrarse la ventana.
    with tempfile.TemporaryDirectory(prefix="suite_banco_", ignore_cleanup_errors=True) as data:
        store = Path(data) / STORE
        leave_mark(store, options)
        env = {**os.environ, "XDG_DATA_HOME": data}
        process = subprocess.Popen(
            [BINARY, book.resolve()], cwd=ROOT, env=env, stderr=subprocess.DEVNULL
        )
        try:
            deadline = time.monotonic() + TIMEOUT_S
            while time.monotonic() < deadline and process.poll() is None:
                if (result := read_result(store)) is not None:
                    return result
                time.sleep(1)
        finally:
            # La API se apaga sola al perder a la ventana (vigila su entrada).
            process.terminate()
            process.wait()
    raise SystemExit("La ventana se cerró o no terminó a tiempo.")


def percentile(values: list[float], share: float) -> float:
    return sorted(values)[min(int(len(values) * share), len(values) - 1)]


def summarize(name: str, passes: list[dict], frame_ms: float) -> str:
    """Una fila de la tabla: un cuadro es tardío si duró más de cuadro y medio."""
    intervals = [value for item in passes for value in item["intervals"]]
    draws = [value for item in passes for value in item["draws"]] or [0.0]
    late = sum(value > 1.5 * frame_ms for value in intervals)
    hitches = sum(value > HITCH_MS for value in intervals)
    blank = sum(item["blank"] for item in passes)
    return (
        f"| {name} | {len(intervals)} | {statistics.median(intervals):.0f} | "
        f"{percentile(intervals, 0.99):.0f} | {max(intervals):.0f} | "
        f"{late} ({late / len(intervals):.1%}) | {hitches} | {blank} | "
        f"{statistics.median(draws):.0f} / {percentile(draws, 0.99):.0f} / {max(draws):.0f} |"
    )


def spread(values: list[float]) -> str:
    if not values:
        return "ninguno"
    median, high = statistics.median(values), percentile(values, 0.99)
    return f"mediana {median:.0f} ms, p99 {high:.0f} ms, máximo {max(values):.0f} ms"


def report(result: dict) -> None:
    frame_ms = statistics.median(result["idle"])
    walks = [item for item in result["passes"] if item["kind"] != "jump" and item["intervals"]]
    size = f"{result['width']} x {result['height']}"
    print(f"Cuadrícula de {size} a escala {result['scale']}; un cuadro quieto, {frame_ms:.1f} ms.")
    print(f"Carga de la máquina: {re.sub(r'[()]', '', str(os.getloadavg()))}\n")
    columns = ("Recorrido", "Cuadros", "Mediana ms", "p99", "Máximo", "Tardíos")
    print(
        f"| {' | '.join(columns)} | De más de {HITCH_MS} ms | Con celdas sin llegar | Pintar ms |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for kind, name in (("down", "Hacia abajo"), ("right", "Hacia la derecha")):
        print(summarize(name, [item for item in walks if item["kind"] == kind], frame_ms))
    worst = sorted(walks, key=lambda item: max(item["intervals"]), reverse=True)[:3]
    for item in worst:
        print(summarize(f"Hoja {item['sheet'] + 1}, {item['kind']}", [item], frame_ms))
    print(f"\nPedir un bloque ({len(result['requests'])}): {spread(result['requests'])}.")
    print(f"Ver las celdas tras un salto ({len(result['waits'])}): {spread(result['waits'])}.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Recorre un libro en la ventana de Tauri.")
    parser.add_argument("libro", type=Path)
    parser.add_argument("--hojas", default="", help="pestañas desde 1, separadas por comas")
    parser.add_argument("--comparar", action="store_true")
    parser.add_argument("--zoom", type=int, help="en porcentaje; sin él, el de cada hoja")
    args = parser.parse_args()
    sheets = [int(number) - 1 for number in args.hojas.split(",") if number]
    result = run_window(args.libro, {"sheets": sheets, "check": args.comparar, "zoom": args.zoom})
    if "error" in result:
        print(result["error"])
        return 1
    if args.comparar:
        different = result["different"]
        for item in different[:SHOWN]:
            print(
                f"Hoja {item['sheet'] + 1}, paso {item['step'] + 1}: {item['count']} píxeles, "
                f"x {item['x']}, y {item['y']}, hasta {item['most']} de 255"
            )
        total = sum(item["count"] for item in different)
        print(f"Comparaciones: {result['compared']}. Píxeles distintos: {total}")
        return int(total > 0)
    report(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
