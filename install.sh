#!/usr/bin/env bash
# Instala Suite Ofimática en Linux: entorno virtual, dependencias, ventana y acceso en el menú.
# No usa sudo ni toca el sistema: todo queda en esta carpeta y en ~/.local/share.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    echo "Suite Ofimática necesita Python 3.12 o superior ($PYTHON no sirve)." >&2
    echo "Puedes indicar otro con: PYTHON=python3.12 ./install.sh" >&2
    exit 1
fi
if ! command -v npm >/dev/null || ! command -v cargo >/dev/null; then
    echo "Para compilar la ventana faltan Node (npm) o Rust (cargo)." >&2
    echo "Los dos se instalan sin sudo: https://nodejs.org y https://rustup.rs" >&2
    exit 1
fi

if ! "$PYTHON" -m venv .venv; then
    echo "No se pudo crear el entorno virtual." >&2
    echo "En Debian, Ubuntu o Mint instala python3-venv y vuelve a intentarlo." >&2
    exit 1
fi
# La API local va antes: no está en PyPI y las demás dependencias la piden.
.venv/bin/python -m pip install --quiet "./vendor/jacck_common[webapi]"
.venv/bin/python -m pip install --quiet .

if ! (cd web && npm ci && npm run tauri build -- --no-bundle); then
    echo >&2
    echo "No se pudo compilar la ventana. Si falta webkit2gtk, en Debian, Ubuntu o Mint:" >&2
    echo "  sudo apt install build-essential pkg-config libwebkit2gtk-4.1-dev" >&2
    exit 1
fi
# La ventana solo necesita su programa. Con la carpeta de compilación propia, se copia y se
# borra lo demás; con una compartida (.cargo/config.toml) no se toca nada.
if [ ! -f desktop/src-tauri/.cargo/config.toml ]; then
    mkdir -p desktop/bin
    cp desktop/src-tauri/target/release/suite-ofimatica-desktop desktop/bin/
    rm -rf desktop/src-tauri/target web/node_modules
fi

.venv/bin/python main.py acceso
echo
echo "Listo. Abre Suite Ofimática desde el menú de aplicaciones o con:"
echo "  .venv/bin/python main.py ventana libro.xlsx"
