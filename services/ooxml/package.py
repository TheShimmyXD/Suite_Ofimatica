"""Un archivo de Office en memoria: sus partes tal como venían, en su orden."""

from __future__ import annotations

import hashlib
import io
import zipfile
import zlib
from dataclasses import dataclass
from xml.etree import ElementTree

from services.ooxml.xml_names import PKG_TYPES

CONTENT_TYPES = "[Content_Types].xml"
# Bit 0 de las banderas del zip: la entrada tiene contraseña.
_ENCRYPTED_FLAG = 0x1


class PackageError(Exception):
    """El zip está dañado o no es un archivo de Office."""


@dataclass(frozen=True, slots=True)
class Part:
    """Una parte del zip y lo que hace falta para escribirla igual."""

    data: bytes
    date_time: tuple[int, int, int, int, int, int]
    compress_type: int


@dataclass(slots=True)
class Package:
    """Partes por nombre. El orden del diccionario es el del zip de origen."""

    parts: dict[str, Part]

    def content_types(self) -> set[str]:
        """Tipos de contenido declarados parte por parte en [Content_Types].xml."""
        try:
            root = ElementTree.fromstring(self.parts[CONTENT_TYPES].data)
        except ElementTree.ParseError as exc:
            raise PackageError("la lista de tipos de contenido está dañada") from exc
        return {item.get("ContentType", "") for item in root.iter(f"{PKG_TYPES}Override")}

    def digest(self) -> str:
        """Huella del contenido: dos paquetes iguales tienen la misma."""
        found = hashlib.sha256()
        for name, part in sorted(self.parts.items()):
            found.update(repr((name, part.date_time, part.compress_type, len(part.data))).encode())
            found.update(part.data)
        return found.hexdigest()

    def to_bytes(self) -> bytes:
        """El zip completo. El contenido de cada parte sale byte a byte como está."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as book:
            for name, part in self.parts.items():
                info = zipfile.ZipInfo(name, part.date_time)
                info.compress_type = part.compress_type
                book.writestr(info, part.data)
        return buffer.getvalue()


def read_package(raw: bytes) -> Package:
    """Lee todas las partes y comprueba su suma de control; PackageError si algo falla."""
    parts: dict[str, Part] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as book:
            for info in book.infolist():
                if info.flag_bits & _ENCRYPTED_FLAG:
                    raise PackageError("el zip tiene contraseña")
                if info.filename in parts:
                    raise PackageError("hay dos partes con el mismo nombre")
                parts[info.filename] = Part(book.read(info), info.date_time, info.compress_type)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as exc:
        raise PackageError("el zip está dañado o incompleto") from exc
    if CONTENT_TYPES not in parts:
        raise PackageError("es un zip, pero no un archivo de Office")
    return Package(parts)
