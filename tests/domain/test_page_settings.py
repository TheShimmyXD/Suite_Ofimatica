"""Qué ajustes de página se aceptan."""

from __future__ import annotations

import pytest

from domain.printing.page_setup import Margins, PageSettings, check_settings
from domain.sheets.editing import EditError

NOW = PageSettings()


@pytest.mark.parametrize(
    "wanted",
    [
        PageSettings(paper=9),
        PageSettings(scale=10),
        PageSettings(scale=400),
        PageSettings(fit=(0, 0)),
        PageSettings(fit=(32767, 1)),
        PageSettings(margins=Margins(0, 0, 0, 0, 0, 0)),
        # Cabe porque la hoja está acostada.
        PageSettings(is_landscape=True, margins=Margins(left=5, right=5)),
    ],
)
def test_accepted(wanted):
    check_settings(NOW, wanted)


@pytest.mark.parametrize(
    ("wanted", "said"),
    [
        (PageSettings(paper=999), "tamaño de papel"),
        (PageSettings(scale=9), "de 10 a 400"),
        (PageSettings(scale=401), "de 10 a 400"),
        (PageSettings(fit=(-1, 1)), "de ancho y de alto"),
        (PageSettings(fit=(1, 32768)), "de ancho y de alto"),
        (PageSettings(margins=Margins(top=-0.1)), "negativos"),
        (PageSettings(margins=Margins(footer=float("nan"))), "negativos"),
        (PageSettings(margins=Margins(left=5, right=5)), "no queda sitio"),
        (PageSettings(margins=Margins(top=6, bottom=5)), "no queda sitio"),
    ],
)
def test_refused(wanted, said):
    with pytest.raises(EditError, match=said):
        check_settings(NOW, wanted)


def test_an_unknown_paper_stays_if_it_was_there():
    check_settings(PageSettings(paper=999), PageSettings(paper=999, scale=50))
