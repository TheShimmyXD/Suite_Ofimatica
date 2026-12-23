"""La fecha del último guardado (docProps/core.xml): con ella se calcularon los resultados."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime

from services.ooxml.package import Package, PackageError
from services.ooxml.relations import parse_part, read_relations
from services.ooxml.xml_splice import Splice, apply_splices, parse_utf8, tag_at

logger = logging.getLogger(__name__)

_CORE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
_MODIFIED = "{http://purl.org/dc/terms/}modified"


def read_saved_at(package: Package) -> datetime | None:
    """La fecha del último guardado. Si falta o está mal escrita, el libro se abre igual."""
    try:
        text = parse_part(package, _core_part(package)).findtext(_MODIFIED, "")
        moment = datetime.fromisoformat(text.strip())
    except (KeyError, ValueError, PackageError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def write_saved_at(package: Package, moment: datetime) -> None:
    """
    Cambia esa fecha. Al que no la tiene no se le agrega: sin ella todo se calcula al abrir.

    Sin zona, moment es la hora de aquí.
    """
    if read_saved_at(package) is None:
        return
    name = _core_part(package)
    data, starts, splices = package.parts[name].data, [], []
    text = moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ").encode()

    def on_start(index: int, found: str, _attributes: dict[str, str]) -> None:
        if found == _MODIFIED:
            starts.append(index + len(tag_at(data, index)))

    def on_end(index: int, found: str) -> None:
        if found == _MODIFIED and not splices:
            splices.append(Splice(starts[0], index, text))

    try:
        parse_utf8(data, on_start, on_end)
    except PackageError as exc:
        # Una fecha vieja no es motivo para no guardar el libro.
        logger.warning("No se pudo cambiar la fecha del libro: %s", exc)
        return
    package.parts[name] = replace(package.parts[name], data=apply_splices(data, splices))


def _core_part(package: Package) -> str:
    """Nombre de esa parte; KeyError si el libro no la tiene."""
    kinds = {relation.kind: relation.target for relation in read_relations(package).values()}
    return kinds[_CORE]
