"""Lo que el escritorio le entrega a la ventana."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.cell_look import BarView, RunView, StyleView
from app.formula_helps import SumDraft
from domain.formats.gallery import NumberChoice
from domain.sheets.references import Area


class DeskError(Exception):
    """Un pedido que no se puede atender; el mensaje es para la pantalla."""


@dataclass(frozen=True, slots=True)
class SheetTab:
    """
    Una pestaña. index es su posición en el libro, contando las ocultas; color, #rrggbb. lock es
    cómo se quita la protección de la hoja: open, sin clave; key, con ella; None, no tiene.
    """

    index: int
    name: str
    has_cells: bool
    color: str | None = None
    lock: str | None = None


@dataclass(frozen=True, slots=True)
class EditState:
    unsaved: bool
    can_undo: bool
    can_redo: bool


@dataclass(frozen=True, slots=True)
class TextView:
    """Con qué está escrito un CSV. encoding es como la llama Python."""

    delimiter: str
    decimal: str
    encoding: str


@dataclass(frozen=True, slots=True)
class BookView:
    """
    is_new: aún no tiene archivo, y path es solo el nombre que se propone. tabs son las hojas a
    la vista; hidden, las que se pueden volver a mostrar. text es None si no es un CSV.
    """

    name: str
    path: str
    is_new: bool
    tabs: list[SheetTab]
    hidden: list[SheetTab]
    state: EditState
    text: TextView | None = None


@dataclass(frozen=True, slots=True)
class BackupView:
    """El respaldo del libro abierto. when es hora local, en ISO 8601."""

    name: str
    when: str


@dataclass(frozen=True, slots=True)
class Edited:
    """
    Qué dejó un cambio: en qué hojas cambió algo y qué área tocó, para mostrarla. sheet y area
    son None si no cambió nada. styles es cuántos estilos tiene ya el libro; resized, si cambiaron
    las medidas de la hoja o sus filtros; annotated, si lo que cambió son notas o enlaces de sheet. book solo viene
    si entraron o salieron filas, columnas u hojas: nada de lo que la ventana recordaba del libro
    sirve ya, y las hojas pueden tener otra posición.
    """

    sheets: list[int]
    sheet: int | None
    area: Area | None
    styles: int
    resized: bool
    state: EditState
    book: BookView | None = None
    annotated: bool = False


@dataclass(frozen=True, slots=True)
class AutoSummed:
    """
    Lo que hizo la autosuma: dejar abierta una suma (draft) o escribir las que tocaban (edited).
    selection es lo que queda elegido.
    """

    selection: Area
    draft: SumDraft | None = None
    edited: Edited | None = None


@dataclass(frozen=True, slots=True)
class CellEntry:
    """
    Lo que muestran la barra y los botones. style es la posición en la lista de estilos; note
    dice por qué la suite no calcula la fórmula. is_hidden es que la barra no muestra su contenido.
    """

    text: str
    style: int = 0
    note: str | None = None
    is_hidden: bool = False


@dataclass(frozen=True, slots=True)
class FormatChoices:
    """Lo que ofrecen los botones. colors: por color del tema del libro, sus tonos en #rrggbb."""

    numbers: tuple[NumberChoice, ...]
    colors: list[list[str]]


@dataclass(frozen=True, slots=True)
class Spot:
    row: int
    column: int


@dataclass(frozen=True, slots=True)
class CellView:
    """
    style es la posición en la lista de estilos. color y fill son los de CellText. runs son los
    tramos de un texto con varios formatos; vacío si todo va con la letra de la celda. look es
    cómo se ve con el formato condicional, en vez de style; None si ninguna regla lo cambia.
    """

    row: int
    column: int
    text: str
    # number, text, logical, error o empty: de eso depende la alineación.
    kind: str
    style: int
    color: str | None = None
    fill: tuple[int, str] | None = None
    runs: list[RunView] = field(default_factory=list)
    look: StyleView | None = None
    bar: BarView | None = None


@dataclass(frozen=True, slots=True)
class SummaryView:
    """Lo que dice la barra de estado de un rango. None es lo que no dice."""

    count: int | None
    average: str | None
    total: str | None


@dataclass(frozen=True, slots=True)
class Place:
    """A dónde lleva el cuadro de nombres. whole es que son filas o columnas enteras."""

    sheet: int
    area: Area
    whole: bool
