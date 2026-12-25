"""Un gráfico: qué datos muestra y cómo se ve. No sabe del archivo ni de la ventana."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from domain.sheets.drawings import Frame, Outline


class ChartKind(StrEnum):
    """Cómo se dibuja una serie."""

    COLUMN = "column"
    BAR = "bar"
    LINE = "line"
    AREA = "area"
    PIE = "pie"
    DOUGHNUT = "doughnut"

    @property
    def is_round(self) -> bool:
        """Los que reparten un total y no llevan ejes."""
        return self in (ChartKind.PIE, ChartKind.DOUGHNUT)


class Grouping(StrEnum):
    """Cómo se juntan las series de un mismo tipo."""

    # Una junto a otra; en líneas y áreas, una encima de otra sin sumarse.
    SIDE = "side"
    STACKED = "stacked"
    PERCENT = "percent"


class LegendPlace(StrEnum):
    RIGHT = "right"
    LEFT = "left"
    TOP = "top"
    BOTTOM = "bottom"
    CORNER = "corner"


@dataclass(frozen=True, slots=True)
class Source:
    """
    De dónde salen unos datos. formula es un rango o un nombre; vacía, si el gráfico los trae
    escritos. saved es lo que el archivo dejó guardado y code, su formato de número.
    """

    formula: str = ""
    saved: tuple[float | str | None, ...] = ()
    code: str = "General"


@dataclass(frozen=True, slots=True)
class Letters:
    """Cómo se escribe un texto del gráfico. size va en píxeles."""

    size: float
    color: str
    bold: bool = False
    italic: bool = False
    family: str = ""


@dataclass(frozen=True, slots=True)
class PointLook:
    """Lo que un solo punto cambia de su serie."""

    index: int
    fill: str | None = None
    outline: Outline | None = None
    # Cuánto se aparta del centro una porción, como parte del radio.
    pulled: float = 0.0


@dataclass(frozen=True, slots=True)
class ValueLabels:
    """Las etiquetas de los datos. place es el nombre que le da el archivo; vacío, el de fábrica."""

    shows_value: bool = True
    shows_category: bool = False
    shows_series: bool = False
    shows_percent: bool = False
    place: str = ""
    code: str = ""
    letters: Letters | None = None


@dataclass(frozen=True, slots=True)
class Series:
    """Unos valores que se dibujan juntos. En una línea, outline es la línea."""

    values: Source
    categories: Source | None = None
    name: Source | None = None
    fill: str | None = None
    outline: Outline | None = None
    points: tuple[PointLook, ...] = ()
    labels: ValueLabels | None = None
    # Las etiquetas de un solo punto, que mandan sobre labels: su posición y qué dicen.
    point_labels: tuple[tuple[int, ValueLabels], ...] = ()
    smooth: bool = False
    # Diámetro de la marca de cada punto, en píxeles; 0, sin marcas.
    marker: float = 0.0


@dataclass(frozen=True, slots=True)
class PlotGroup:
    """Las series que se dibujan de la misma forma."""

    kind: ChartKind
    grouping: Grouping
    series: tuple[Series, ...]
    # El hueco entre categorías y lo que se tapan las barras, como parte del ancho de una.
    gap: float = 1.5
    overlap: float = 0.0
    # El agujero de un anillo, como parte de su diámetro, y dónde empieza la primera porción.
    hole: float = 0.0
    start_degrees: float = 0.0


@dataclass(frozen=True, slots=True)
class ChartAxis:
    """Un eje. Lo que va en None lo elige la escala automática."""

    low: float | None = None
    high: float | None = None
    step: float | None = None
    is_shown: bool = True
    is_reversed: bool = False
    # Vacío: el de los datos.
    code: str = ""
    title: str = ""
    letters: Letters | None = None
    line: Outline | None = None
    grid: Outline | None = None


@dataclass(frozen=True, slots=True)
class Chart:
    """part es la parte del libro donde está guardado. fill en None es sin fondo."""

    part: str
    groups: tuple[PlotGroup, ...]
    title: str = ""
    # Sin título propio, un gráfico de una sola serie muestra el nombre de ella.
    titles_itself: bool = False
    title_letters: Letters | None = None
    # La esquina del título, como parte del ancho y del alto; None, centrado arriba.
    title_corner: tuple[float, float] | None = None
    legend: LegendPlace | None = None
    legend_letters: Letters | None = None
    category_axis: ChartAxis = ChartAxis()
    value_axis: ChartAxis = ChartAxis()
    # Dónde van los datos, sin contar las etiquetas de los ejes; None, lo que deje lo demás.
    plot: Frame | None = None
    fill: str | None = None
    outline: Outline | None = None
    # Los tipos que trae y la suite no dibuja todavía, con el nombre que les da el archivo.
    unknown: tuple[str, ...] = ()
