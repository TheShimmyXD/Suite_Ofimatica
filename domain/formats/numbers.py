"""Escribe un número con una sección ya leída."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Context, Decimal
from fractions import Fraction

from domain.formats.format_code import FormatError, Kind, Section, Token

# Excel guarda 15 cifras, y General muestra hasta 11 caracteres sin contar el signo.
DIGITS = 15
_GENERAL_WIDTH = 11
_GENERAL_MANTISSA = 6
# 1E+06: lo más corto que se escribe con exponente.
_SHORTEST_EXPONENT = 5
_FIRST_WITH_EXPONENT = Decimal(10) ** _GENERAL_WIDTH
_THOUSANDS = 3
# Excel no escribe como fracción impropia un número así de grande.
_LARGEST_TOP = 10**10

_ROUND = Context(prec=400, rounding=ROUND_HALF_UP)
_FILL = {"0": "0", "?": " ", "#": ""}


def as_decimal(number: float) -> Decimal:
    """El número con las 15 cifras que guarda Excel."""
    return Context(prec=DIGITS, rounding=ROUND_HALF_UP).create_decimal(repr(float(number)))


def write_general(number: float) -> str:
    """12345678901 cabe entero; 123456789012 pasa a 1,23457E+11."""
    text = fit_general(number, _GENERAL_WIDTH)
    # Con todo el ancho siempre cabe.
    assert text is not None
    return text


def fit_general(number: float, room: int) -> str | None:
    """
    General en room caracteres, sin contar el signo: redondea, y si la parte entera no cabe usa
    exponente. None si tampoco cabe así. Medido en tests/fixtures/excel_display.json.
    """
    value = abs(as_decimal(number))
    room = min(room, _GENERAL_WIDTH)
    if not value:
        return "0"
    whole = len(str(int(value)))
    fixed = _rounded(value, max(0, room - 1 - whole))
    tiny = value < Decimal("0.0001") and fixed != value
    if tiny and not room:
        return None
    small = tiny and room >= _SHORTEST_EXPONENT
    room = max(1, room)
    if small or fixed >= _FIRST_WITH_EXPONENT or len(str(int(fixed))) > room:
        text = _with_exponent(value, room)
        if len(text) > max(room, _SHORTEST_EXPONENT) or room < _SHORTEST_EXPONENT:
            return None
    else:
        text = _shown(fixed)
    # Lo que se redondea a cero pierde el signo.
    return f"-{text}" if number < 0 and text != "0" else text


def _with_exponent(value: Decimal, room: int) -> str:
    # Una cifra y la coma, y lo que ocupe el exponente.
    tail = len(f"E{value.adjusted():+03d}")
    decimals = min(max(0, room - tail - 2), _GENERAL_MANTISSA - 1)
    mantissa, exponent = f"{value:.{decimals}E}".split("E")
    return f"{_shown(Decimal(mantissa))}E{int(exponent):+03d}"


def write_number(number: float, section: Section, *, minus: bool) -> str:
    """minus: si el signo se escribe. Va delante de todo, hasta de los literales."""
    if section.has(Kind.GENERAL):
        general = write_general(abs(number))
        text = "".join(general if t.kind is Kind.GENERAL else t.text for t in section.tokens)
        nothing = not number
    elif section.has(Kind.SLASH):
        text, nothing = _fraction(abs(number), section.tokens)
    elif section.has(Kind.EXPONENT):
        text, nothing = _scientific(abs(as_decimal(number)), section.tokens)
    else:
        text, nothing = _plain(abs(as_decimal(number)), section.tokens)
    return f"-{text}" if minus and number < 0 and not nothing else text


def _rounded(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), context=_ROUND)


def _shown(value: Decimal) -> str:
    text = f"{value:f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def _plain(value: Decimal, tokens: tuple[Token, ...]) -> tuple[str, bool]:
    kinds = [token.kind for token in tokens]
    comma = kinds.index(Kind.DECIMAL) if Kind.DECIMAL in kinds else len(tokens)
    digits = [i for i, kind in enumerate(kinds) if kind is Kind.DIGIT]
    points = _points(kinds)
    # Un punto entre cifras separa los miles; al final, divide entre mil.
    inside = {p for p in points if any(p < d and (p > comma or d < comma) for d in digits)}
    grouped = any(p < comma for p in inside)
    scale = len(points - inside)
    value = value.scaleb(2 * kinds.count(Kind.PERCENT) - _THOUSANDS * scale, _ROUND)
    before = [tokens[i].text for i in digits if i < comma]
    after = [tokens[i].text for i in digits if i > comma]
    rounded = _rounded(value, len(after))
    whole, _, decimals = f"{rounded:f}".partition(".")
    whole = whole.lstrip("0")
    places = iter(_fill_left(whole, before, grouped) + _fill_right(decimals, after))
    # Sin lugar para la parte entera, sale completa delante de la coma.
    comma_text = "," if before else f"{whole},"
    parts = [
        "" if i in points else comma_text if i == comma else token.text
        for i, token in enumerate(tokens)
    ]
    for index in digits:
        parts[index] = next(places)
    text = "".join(parts)
    return text, not rounded and bool(digits) or not value


def _points(kinds: list[Kind]) -> set[int]:
    """Los puntos que siguen a una cifra o a la coma. Los demás son un literal."""
    points: set[int] = set()
    for index, kind in enumerate(kinds):
        after_digit = index > 0 and kinds[index - 1] in (Kind.DIGIT, Kind.DECIMAL)
        if kind is Kind.GROUP and (after_digit or index - 1 in points):
            points.add(index)
    return points


def _fill_left(digits: str, places: list[str], grouped: bool = False) -> list[str]:
    """Reparte la parte entera de derecha a izquierda; lo que sobra va en el primer lugar."""
    result: list[str] = []
    extra = max(0, len(digits) - len(places)) if places else 0
    padded = [None] * (len(places) + extra - len(digits)) + list(digits) if places else []
    for index, digit in enumerate(padded):
        left = len(padded) - 1 - index
        text = _FILL[places[index - extra]] if digit is None else digit
        if text and grouped and left and left % _THOUSANDS == 0:
            text += " " if text == " " else "."
        result.append(text)
    return ["".join(result[: extra + 1]), *result[extra + 1 :]] if places else []


def _fill_right(digits: str, places: list[str]) -> list[str]:
    """Los decimales, o un denominador: los ceros del final no son cifras."""
    kept = digits.rstrip("0")
    return [
        kept[index] if index < len(kept) else _FILL[place] for index, place in enumerate(places)
    ]


def _scientific(value: Decimal, tokens: tuple[Token, ...]) -> tuple[str, bool]:
    """El exponente es múltiplo de las cifras enteras del formato: ##0E+0 va de 3 en 3."""
    kinds = [token.kind for token in tokens]
    mark = kinds.index(Kind.EXPONENT)
    comma = kinds.index(Kind.DECIMAL) if Kind.DECIMAL in kinds[:mark] else mark
    size = kinds[:comma].count(Kind.DIGIT)
    decimals = kinds[comma:mark].count(Kind.DIGIT)
    exponent = _exponent(value, size)
    rounded = _rounded(value.scaleb(-exponent), decimals)
    if rounded >= Decimal(10) ** size:
        exponent += size or 1
        rounded = _rounded(value.scaleb(-exponent), decimals)
    whole, _, rest = f"{rounded:f}".partition(".")
    before = [t.text for t in tokens[:comma] if t.kind is Kind.DIGIT]
    after = [t.text for t in tokens[comma:mark] if t.kind is Kind.DIGIT]
    whole = whole.lstrip("0") if value else "0" * size
    power = [t.text for t in tokens[mark:] if t.kind is Kind.DIGIT]
    places = iter(
        _fill_left(whole, before)
        + _fill_right(rest, after)
        + _fill_left(str(abs(exponent)).lstrip("0"), power)
    )
    sign = "-" if exponent < 0 else "+" if tokens[mark].text == "E+" else ""
    text = "".join(
        next(places)
        if token.kind is Kind.DIGIT
        else f"E{sign}"
        if token.kind is Kind.EXPONENT
        else ""
        if token.kind is Kind.GROUP
        else token.text
        for token in tokens
    )
    return text, not rounded


def _exponent(value: Decimal, size: int) -> int:
    if not value:
        return 0
    return value.adjusted() // size * size if size else value.adjusted() + 1


def _fraction(value: float, tokens: tuple[Token, ...]) -> tuple[str, bool]:
    slash = next(i for i, token in enumerate(tokens) if token.kind is Kind.SLASH)
    start, end = slash, slash + 1
    while start and tokens[start - 1].kind in (Kind.DIGIT, Kind.FIXED):
        start -= 1
    while end < len(tokens) and tokens[end].kind in (Kind.DIGIT, Kind.FIXED):
        end += 1
    top_places = [token.text for token in tokens[start:slash]]
    bottom_places = [token.text for token in tokens[slash + 1 : end]]
    whole_places = [t.text for t in tokens[:start] if t.kind is Kind.DIGIT]
    exact = Fraction(value)
    whole = int(exact) if whole_places else 0
    fixed = tokens[slash + 1].kind is Kind.FIXED
    if fixed:
        bottom = int("".join(bottom_places))
        top = int((exact - whole) * bottom + Fraction(1, 2))
    else:
        top, bottom = _nearest(float(exact - whole), 10 ** len(bottom_places) - 1)
    if whole_places and top == bottom:
        whole, top = whole + 1, 0
    if top >= _LARGEST_TOP:
        raise FormatError("una fracción demasiado grande")
    whole_text = str(whole) if whole or not top else ""
    places = iter(_fill_left(whole_text, whole_places))
    head = "".join(next(places) if t.kind is Kind.DIGIT else t.text for t in tokens[:start])
    if "?" not in top_places and not (top and head.strip(" ")):
        # Sin ? no se guarda el sitio de lo que falta, ni el espacio que lo separa.
        head = head.strip(" ")
    if whole_places and not top:
        middle = " " * (end - start) if "?" in top_places else ""
    else:
        # Un numerador escrito con cifras, como el 3 de 0 3/4, sale tal cual.
        written = tokens[start].kind is Kind.FIXED
        above = top_places if written else _fill_left(str(top), top_places)
        below = str(bottom) if fixed else _denominator(str(bottom), bottom_places)
        middle = "".join(above) + "/" + below
    return head + middle + "".join(token.text for token in tokens[end:]), not whole and not top


def _nearest(value: float, largest: int) -> tuple[int, int]:
    """
    El último paso de la fracción continua cuyo denominador cabe. Excel no busca más: de 0,256
    da 11/43, aunque 21/82 está más cerca. Las cuentas van en coma flotante, como las suyas: con
    fracciones exactas ese caso o el de 0,999 (998/999) sale distinto.
    """
    before, last = (0, 1), (1, 0)
    rest = value
    while True:
        whole = int(rest)
        following = (whole * last[0] + before[0], whole * last[1] + before[1])
        if following[1] > largest:
            return last
        before, last = last, following
        if rest == whole:
            return last
        rest = 1 / (rest - whole)


def _denominator(digits: str, places: list[str]) -> str:
    """Va pegado a la barra; el 0 completa por delante y el ? por detrás."""
    if "0" in places:
        return digits.zfill(len(places))
    return digits + " " * (places.count("?") - len(digits))
