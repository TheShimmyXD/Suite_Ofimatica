"""Resume un libro como structure_summary, y además cada hoja: visible, color y cuál está al frente."""

from __future__ import annotations

from xml.etree import ElementTree

from services.ooxml.package import Package
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from tests.fixtures.structure_summary import summary


def sheets_summary(package: Package) -> dict[str, str]:
    found = summary(package)
    info = read_workbook_info(package)
    for sheet in info.sheets:
        root = ElementTree.fromstring(package.parts[sheet.part].data)
        colors = [node for node in root.iter() if node.tag.endswith("}tabColor")]
        views = [node for node in root.iter() if node.tag.endswith("}sheetView")]
        selected = any(view.get("tabSelected") == "1" for view in views)
        found[f"{sheet.name} pestaña"] = " ".join(
            [
                sheet.visibility.name.lower(),
                *(f"{key}={value}" for node in colors for key, value in sorted(node.items())),
                *(["elegida"] if selected else []),
            ]
        )
    book = ElementTree.fromstring(package.parts[workbook_part(package)].data)
    view = next((node for node in book.iter() if node.tag.endswith("}workbookView")), None)
    if view is not None:
        found["al frente"] = info.sheets[int(view.get("activeTab", "0"))].name
        found["primera pestaña"] = info.sheets[int(view.get("firstSheet", "0"))].name
    return found
