"""Agrega formatos de celda a xl/styles.xml; los que ya estaban no cambian ni se mueven."""

from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import quoteattr

from domain.sheets.styles import (
    Alignment,
    Border,
    CellStyle,
    Color,
    ColorKind,
    Fill,
    Font,
    Side,
)
from services.ooxml.package import PackageError
from services.ooxml.xml_elements import Element, Group, read_groups
from services.ooxml.xml_splice import (
    Splice,
    apply_splices,
    is_empty_tag,
    prefix_of,
    set_attribute,
    tag_at,
)

# El orden que fija la norma (ECMA-376, parte 1, 18.8).
_GROUPS = ("numFmts", "fonts", "fills", "borders", "cellStyleXfs", "cellXfs")
_FONT = ("b", "i", "strike", "condense", "extend", "outline", "shadow", "u", "vertAlign", "sz")
_FONT += ("color", "name", "family", "charset", "scheme")
_BORDER = ("start", "left", "end", "right", "top", "bottom", "diagonal", "vertical", "horizontal")
_FORMAT = ("alignment", "protection", "extLst")
# Lo que Excel supone cuando el libro no trae el grupo: ahí apuntan los formatos que ya están.
_DEFAULTS = {
    "numFmts": (),
    "fonts": ('<{p}font><{p}sz val="11"/><{p}name val="Calibri"/></{p}font>',),
    "fills": (
        '<{p}fill><{p}patternFill patternType="none"/></{p}fill>',
        '<{p}fill><{p}patternFill patternType="gray125"/></{p}fill>',
    ),
    "borders": ("<{p}border><{p}left/><{p}right/><{p}top/><{p}bottom/><{p}diagonal/></{p}border>",),
}


@dataclass(frozen=True, slots=True)
class AddedFormat:
    """Una copia del formato de celda base, que se ve como old, para que se vea como new."""

    base: int
    old: CellStyle
    new: CellStyle


def add_cell_formats(data: bytes, added: list[AddedFormat]) -> bytes:
    """
    Agrega las copias al final, en su orden. Solo cambia lo que old y new tienen distinto: lo
    que la suite no lee (familia de la letra, diagonales) sigue como en la base.
    """
    if not added:
        return data
    sheet = _StyleSheet(data)
    for item in added:
        sheet.add(item)
    return apply_splices(data, sheet.splices())


class _StyleSheet:
    def __init__(self, data: bytes) -> None:
        root, self._groups = read_groups(data)
        self._prefix = prefix_of(root).decode()
        self._formats = self._groups.get("cellXfs") or Group(0, b"")
        if not self._formats.items:
            raise PackageError("el libro no tiene formatos de celda")
        # Por grupo, lo que se agrega.
        self._new: dict[str, list[bytes]] = {name: [] for name in _GROUPS}

    def add(self, item: AddedFormat) -> None:
        old, new, xf = item.old, item.new, self._formats.items[item.base]
        attributes: dict[str, str | None] = {}
        if _number(old) != _number(new):
            self._add_number_format(new)
            attributes |= {"numFmtId": str(new.number_format_id), "applyNumberFormat": "1"}
        if old.font != new.font:
            font = _font_xml(self._part("fonts", xf, "fontId"), old.font, new.font)
            attributes |= {"fontId": self._place("fonts", font), "applyFont": "1"}
        if old.fill != new.fill:
            fill = _fill_xml(self._prefix, new.fill)
            attributes |= {"fillId": self._place("fills", fill), "applyFill": "1"}
        if old.border != new.border:
            border = _border_xml(self._part("borders", xf, "borderId"), old.border, new.border)
            attributes |= {"borderId": self._place("borders", border), "applyBorder": "1"}
        if old.alignment != new.alignment:
            xf = _with_alignment(xf, new.alignment)
            attributes["applyAlignment"] = "1"
        if (old.is_locked, old.is_hidden) != (new.is_locked, new.is_hidden):
            xf = _with_protection(xf, new)
            attributes["applyProtection"] = "1"
        self._new["cellXfs"].append(xf.with_attributes(attributes).to_bytes())

    def splices(self) -> list[Splice]:
        found = []
        for position, name in enumerate(_GROUPS):
            new, group = self._new[name], self._groups.get(name)
            if not new:
                continue
            if group is None or is_empty_tag(group.tag):
                items = [*self._defaults(name), *new]
                tag = f'<{self._prefix}{name} count="{len(items)}">'.encode()
                xml = tag + b"".join(items) + f"</{self._prefix}{name}>".encode()
                if group is None:
                    later = [self._groups[n] for n in _GROUPS[position:] if n in self._groups]
                    found.append(Splice(later[0].start, later[0].start, xml))
                else:
                    found.append(Splice(group.start, group.start + len(group.tag), xml))
                continue
            tag = set_attribute(group.tag, "count", str(len(group.items) + len(new)))
            found.append(Splice(group.start, group.start + len(group.tag), tag))
            found.append(Splice(group.end, group.end, b"".join(new)))
        return found

    def _defaults(self, name: str) -> list[bytes]:
        return [text.format(p=self._prefix).encode() for text in _DEFAULTS[name]]

    def _part(self, group: str, xf: Element, attribute: str) -> Element:
        """La letra o el borde que usa un formato de celda."""
        found, position = self._groups.get(group), int(_attribute(xf.tag, attribute) or 0)
        if found is None or position >= len(found.items):
            return Element(f"<{self._prefix}{group.removesuffix('s')}>".encode())
        return found.items[position]

    def _place(self, name: str, xml: bytes) -> str:
        """La posición de ese elemento en su grupo; si ya se agregó uno igual, la de ese."""
        new, group = self._new[name], self._groups.get(name)
        if xml not in new:
            new.append(xml)
        before = len(group.items) if group and group.items else len(_DEFAULTS[name])
        return str(before + new.index(xml))

    def _add_number_format(self, style: CellStyle) -> None:
        if style.number_format_is_builtin:
            return
        number, group = str(style.number_format_id), self._groups.get("numFmts")
        known = {_attribute(item.tag, "numFmtId") for item in group.items} if group else set()
        if number in known:
            return
        code = quoteattr(style.number_format, {'"': "&quot;"})
        xml = f'<{self._prefix}numFmt numFmtId="{number}" formatCode={code}/>'.encode()
        if xml not in self._new["numFmts"]:
            self._new["numFmts"].append(xml)


def _number(style: CellStyle) -> tuple[int, bool]:
    return style.number_format_id, style.number_format_is_builtin


def _attribute(tag: bytes, name: str) -> str | None:
    """El valor de un atributo numérico."""
    for part in tag[1:-1].split()[1:]:
        key, _, value = part.partition(b"=")
        if key == name.encode():
            return value.strip(b"\"'").decode()
    return None


def _font_xml(base: Element, old: Font, new: Font) -> bytes:
    p, font = base.prefix, base

    def put(name: str, attributes: str | None) -> None:
        nonlocal font
        xml = None if attributes is None else f"<{p}{name}{attributes}/>".encode()
        font = font.with_child(name, xml, _FONT)

    for name, was, now in (
        ("b", old.bold, new.bold),
        ("i", old.italic, new.italic),
        ("strike", old.strike, new.strike),
    ):
        if was != now:
            put(name, "" if now else None)
    if old.underline != new.underline:
        value = "" if new.underline == "single" else f' val="{new.underline}"'
        put("u", None if new.underline is None else value)
    if old.size != new.size:
        put("sz", None if new.size is None else f' val="{new.size:g}"')
    if old.color != new.color:
        put("color", None if new.color is None else color_attributes(new.color))
    if old.name != new.name:
        put("name", None if new.name is None else f" val={quoteattr(new.name)}")
        # Con ellos, Excel seguiría usando la letra del tema.
        put("scheme", None)
        put("charset", None)
    return font.to_bytes()


def _fill_xml(p: str, fill: Fill) -> bytes:
    if fill.gradient is not None:
        raise PackageError("no se puede agregar un relleno degradado")
    colors = "".join(
        f"<{p}{name}{color_attributes(color)}/>"
        for name, color in (("fgColor", fill.foreground), ("bgColor", fill.background))
        if color is not None
    )
    tag = f'<{p}patternFill patternType="{fill.pattern or "none"}"'
    inside = f"{tag}>{colors}</{p}patternFill>" if colors else f"{tag}/>"
    return f"<{p}fill>{inside}</{p}fill>".encode()


def _border_xml(base: Element, old: Border, new: Border) -> bytes:
    border = base
    for name in ("left", "right", "top", "bottom"):
        side: Side = getattr(new, name)
        if getattr(old, name) != side:
            border = border.with_child(name, _side(base.prefix, name, side), _BORDER)
    return border.to_bytes()


def _side(p: str, name: str, side: Side) -> bytes:
    if side.style is None:
        return f"<{p}{name}/>".encode()
    color = "" if side.color is None else f"<{p}color{color_attributes(side.color)}/>"
    return f'<{p}{name} style="{side.style}">{color}</{p}{name}>'.encode()


def color_attributes(color: Color) -> str:
    tint = f' tint="{color.tint!r}"' if color.tint else ""
    value = "1" if color.kind is ColorKind.AUTO else color.value
    return f' {color.kind.value}="{value}"{tint}'


def _with_alignment(xf: Element, new: Alignment) -> Element:
    old = xf.child("alignment")
    tag = f"<{xf.prefix}alignment/>".encode() if old is None else tag_at(old, 0)
    if not is_empty_tag(tag):
        tag = tag[:-1] + b"/>"
    attributes = {
        "horizontal": new.horizontal,
        "vertical": new.vertical,
        "wrapText": "1" if new.wrap else None,
        "shrinkToFit": "1" if new.shrink else None,
        "indent": str(new.indent) if new.indent else None,
        "textRotation": str(new.rotation) if new.rotation else None,
    }
    for name, value in attributes.items():
        tag = set_attribute(tag, name, value)
    return xf.with_child("alignment", tag, _FORMAT)


def _with_protection(xf: Element, new: CellStyle) -> Element:
    # Sin atributos, la norma da la celda por bloqueada y con la fórmula a la vista.
    marks = ' locked="0"' * (not new.is_locked) + ' hidden="1"' * new.is_hidden
    return xf.with_child("protection", f"<{xf.prefix}protection{marks}/>".encode(), _FORMAT)
