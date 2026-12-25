"""Un fixture contra el mismo cambiado o solo guardado por Excel: los cambios hechos y ninguno más."""

from __future__ import annotations

from pathlib import Path

from app.comparison_desk import ComparisonDesk
from app.comparison_views import ComparisonView
from app.desk import WorkbookDesk
from paths import FIXTURES_DIR, VERSIONS_DIR
from services.delimited.text_files import TextFormat


def compared(old: Path, new: Path) -> ComparisonView:
    desk = WorkbookDesk()
    desk.open(new)
    return ComparisonDesk(desk).with_file(old)


def changes(found: ComparisonView) -> list[str]:
    """'Hoja clase viejo>nuevo' y qué cambió; los resultados, que recalcula Excel, van aparte."""
    return [
        " ".join(
            [pair.name, change.kind, f"{change.old or ''}>{change.new or ''}"]
            + (change.parts or [f"{change.before}|{change.after}"] * (change.kind != "lines"))
        )
        for pair in found.pairs
        for change in pair.differences
        if change.kind != "result"
    ]


def sheet_changes(found: ComparisonView) -> list[tuple[str, str, str]]:
    return [(item.kind, item.old_name, item.new_name) for item in found.sheet_changes]


def test_what_excel_writes_another_way_is_not_a_change():
    found = compared(VERSIONS_DIR / "looks.xlsx", VERSIONS_DIR / "looks_saved.xlsx")
    assert changes(found) == []
    assert found.counts == {"sheets": 0}


def test_changes_made_in_excel_are_the_ones_the_suite_would_make():
    found = compared(FIXTURES_DIR / "structure.xlsx", VERSIONS_DIR / "structure_changed.xlsx")
    assert sheet_changes(found) == [("renamed", "Hoja2", "Resumen")]
    assert changes(found) == [
        "Hoja1 format J1:K1>J1:K1 merged",
        "Hoja1 value B4>B4 40|41",
        "Hoja1 lines >A6:XFD7",
        "Hoja1 formula B18>B20 =SUM(B4:D4)|=SUM(B4:C4)",
        "Hoja1 format A20:C21>A22:C23 fill",
        "Resumen formula A25>A25 =Hoja1!A1048576|=Hoja1!#¡REF!",
        "Resumen value H30>H30 |nota",
        "Resumen lines A33:XFD33>",
        "Hoja3 lines >B1:B1048576",
    ]
    assert found.counts["result"] == 3


def test_only_the_formats_changed_in_excel_are_changes():
    """Excel renumeró todos los estilos del libro."""
    found = compared(FIXTURES_DIR / "styles.xlsx", VERSIONS_DIR / "styles_changed.xlsx")
    assert sheet_changes(found) == []
    assert changes(found) == [
        "Hoja1 format B2:C2>B2:C2 fill",
        "Hoja1 format B3>B3 fill",
        "Hoja1 format C3>C3 fill",
        "Hoja1 lines A10:XFD11>",
        "Hoja1 value A22>A20 |cambiado",
    ]


def test_a_row_added_only_to_a_table():
    """Lo que está al lado de la tabla no bajó con ella: sus fórmulas apuntan a otras filas."""
    found = compared(FIXTURES_DIR / "table.xlsx", VERSIONS_DIR / "table_changed.xlsx")
    assert sheet_changes(found) == [("added", "", "Hoja3")]
    assert changes(found) == [
        "Hoja1 format A3>A3 font",
        "Hoja1 lines >A5:XFD5",
        "Hoja1 formula A5>A6 =C5+1|=C7+1",
        "Hoja1 formula F5>F6 =SUM(B5:D5)|=SUM(B7:D7)",
        "Hoja1 formula A6>A7 =C6+1|=C8+1",
        "Hoja1 formula F6>F7 =SUM(B6:D6)|=SUM(B8:D8)",
        "Hoja1 formula A7>A8 =C7+1|",
        "Hoja1 formula F7>F8 =SUM(B7:D7)|",
        "Hoja2 lines A2:XFD2>",
    ]


def test_a_text_file_against_its_backup(tmp_path):
    """Se lee como se leyó el libro, y su hoja, que se llama como el archivo, no se renombró."""
    path = tmp_path / "datos.csv"
    path.write_text("a,b;1\nc,d;2\n", "utf-8")
    desk = WorkbookDesk()
    desk.open(path, TextFormat(delimiter=","))
    desk.edit(0, 2, 1, "x")
    desk.save()
    found = ComparisonDesk(desk).with_backup()
    assert found.book.name == "datos.respaldo.csv"
    assert sheet_changes(found) == []
    assert changes(found) == ["datos value A2>A2 c|x"]
