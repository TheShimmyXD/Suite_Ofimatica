"""La clave de una hoja protegida: el archivo no la trae, trae una cuenta hecha con ella."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
from dataclasses import dataclass

# Los nombres de ECMA-376 (parte 1, ST_AlgorithmName) que el equipo sabe calcular.
_ALGORITHMS = {
    "MD5": "md5",
    "SHA-1": "sha1",
    "SHA-256": "sha256",
    "SHA-384": "sha384",
    "SHA-512": "sha512",
}
# Excel escribe 100 000 vueltas. Un archivo que pida muchas más dejaría la ventana esperando.
MAX_SPINS = 10_000_000


class UnknownKeyError(ValueError):
    """La clave está guardada de una forma que la suite no sabe comprobar."""


@dataclass(frozen=True, slots=True)
class ProtectionKey:
    """old es el número de 16 bits de Excel 2010 y anteriores; lo demás, la cuenta de 2013."""

    old: str | None = None
    algorithm: str | None = None
    hashed: str = ""
    salt: str = ""
    spins: int = 0

    def opens_with(self, password: str) -> bool:
        """UnknownKeyError si no se puede comprobar."""
        if self.algorithm is None:
            return self.old is not None and int(self.old, 16) == old_hash(password)
        name = _ALGORITHMS.get(self.algorithm)
        if name is None or not 0 <= self.spins <= MAX_SPINS:
            raise UnknownKeyError(self.algorithm)
        try:
            salt, wanted = (
                base64.b64decode(text, validate=True) for text in (self.salt, self.hashed)
            )
        except binascii.Error as exc:
            raise UnknownKeyError(self.algorithm) from exc
        return hmac.compare_digest(_modern_hash(name, password, salt, self.spins), wanted)


def _modern_hash(name: str, password: str, salt: bytes, spins: int) -> bytes:
    """ECMA-376, parte 1, 18.3.1.85: en cada vuelta el número de la vuelta va al final."""
    found = hashlib.new(name, salt + password.encode("utf-16-le")).digest()
    for turn in range(spins):
        found = hashlib.new(name, found + turn.to_bytes(4, "little")).digest()
    return found


def old_hash(password: str) -> int:
    """
    ECMA-376, parte 4, 14.7.1. Solo 16 bits: muchas claves dan el mismo número. Las letras van en
    la página de códigos de Windows en español.
    """
    letters = password.encode("cp1252", errors="replace")
    found = 0
    for letter in reversed(letters):
        found = _turned(found) ^ letter
    return _turned(found) ^ len(letters) ^ 0xCE4B


def _turned(number: int) -> int:
    """Los 15 bits corridos uno a la izquierda; el que se sale entra por la derecha."""
    return ((number >> 14) & 1) | ((number << 1) & 0x7FFF)
