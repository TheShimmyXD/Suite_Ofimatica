"""Cambiar el texto de una fórmula no toca su etiqueta ni el resto de la hoja."""

from __future__ import annotations

from services.ooxml.formula_text import rewrite_formulas

SHEET = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    '<row r="1"><c r="A1"><f t="shared" ref="A1:A2" si="0">B1&amp;"&lt;ñ"</f><v>1</v></c>'
    '<c r="B1" t="str"><v>B1</v></c></row>'
    '<row r="2"><c r="A2"><f t="shared" si="0"/><v>2</v></c>'
    '<c r="C2"><f t="array" ref="C2:C3"><![CDATA[B1>2]]></f></c></row></sheetData></worksheet>'
).encode()


def test_changes_only_the_text():
    seen = []

    def change(text: str, is_array: bool) -> str:
        seen.append((text, is_array))
        return text.replace("B1", "F(B1)")

    result = rewrite_formulas(SHEET, change)
    assert seen == [('B1&"<ñ"', False), ("B1>2", True)]
    expected = SHEET.replace(b'>B1&amp;"', b'>F(B1)&amp;"')
    expected = expected.replace(b"<![CDATA[B1>2]]>", b"F(B1)&gt;2")
    assert result == expected


def test_same_text_leaves_the_same_bytes():
    assert rewrite_formulas(SHEET, lambda text, _: text) == SHEET
