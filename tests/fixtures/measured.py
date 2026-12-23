"""Lo que hizo Excel con reading.xlsx, de juez/barra.py."""

from __future__ import annotations

import json
from pathlib import Path

STATUS = json.loads((Path(__file__).parent / "excel_status.json").read_text(encoding="utf-8"))
