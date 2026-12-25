"""Un rectángulo del papel."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Box:
    """En puntos de impresora, desde la esquina de arriba a la izquierda."""

    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height

    def grown(self, left: float = 0, top: float = 0, right: float = 0, bottom: float = 0) -> Box:
        """Con cada lado corrido hacia fuera."""
        return Box(
            self.left - left, self.top - top, self.width + left + right, self.height + top + bottom
        )
