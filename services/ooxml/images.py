"""Qué clase de imagen es una parte, por su comienzo: la extensión puede mentir."""

from __future__ import annotations

_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF8", "image/gif"),
    (b"BM", "image/bmp"),
)


def image_type(data: bytes) -> str | None:
    """El tipo de una imagen que la ventana sabe pintar; None si es otra cosa (EMF, WMF)."""
    return next((kind for start, kind in _SIGNATURES if data.startswith(start)), None)
