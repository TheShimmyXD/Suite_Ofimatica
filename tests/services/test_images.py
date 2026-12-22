"""Qué imágenes puede pintar la ventana."""

from __future__ import annotations

import pytest

from services.ooxml.images import image_type


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\x89PNG\r\n\x1a\n...", "image/png"),
        (b"\xff\xd8\xff\xe0...", "image/jpeg"),
        (b"GIF89a", "image/gif"),
        # Un EMF empieza por el número de su primer registro.
        (b"\x01\x00\x00\x00l\x00\x00\x00", None),
        (b"<?xml version='1.0'?>", None),
        (b"", None),
    ],
)
def test_image_type(data, expected):
    assert image_type(data) == expected
