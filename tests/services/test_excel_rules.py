"""La fórmula del motor solo cambia donde Excel convierte algo que el motor no."""

from __future__ import annotations

import pytest

from services.formulas.excel_rules import to_engine


@pytest.mark.parametrize(
    "text",
    [
        "SUM(A1:A8)",
        "SUM(A1,B2:B3)*2",
        "MINA(A1:A8,Ventas[Total])",
        'COUNTIF(A:A,"Obra*")',
        'IF(A1>3,"sí","no")',
        "VLOOKUP(A1,Hoja2!$A$1:$C$9,2,FALSE)",
        "IFERROR(INDEX(A:A,3),0)",
        "MATCH(A1,B:B,0)",
        "COUNT(A1:A8,B1)",
        "mal escrita(",
    ],
)
def test_leaves_alone_what_the_engine_does_well(text):
    # A1*2 sí cambiaría: la celda puede traer "2,5" como texto.
    assert to_engine(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('A1&"-"&B1', '((SUITE_TEXT(A1)&"-")&SUITE_TEXT(B1))'),
        ("A1*2", "(SUITE_NUMBER(A1)*2)"),
        ("-(1+2)*A1", "((-(1+2))*SUITE_NUMBER(A1))"),
        ('MAX("x",A1)', 'MAX(SUITE_ARGUMENT("x"),A1)'),
        ('MAX(IF(A1>1,A2,"x"))', 'MAX(IF((A1>1),A2,SUITE_ARGUMENT("x")))'),
        ("MINA(IF(B1:B8>30,B1:B8))", 'SUITE_MINA("r",IF((@INDEX(B1:B8,0,0)>30),B1:B8))'),
        ("MINA(A1:A8,{5})", 'SUITE_MINA("ra",A1:A8,{5})'),
        ('AND("x",A1)', 'AND(SUITE_CONDITION("x"),A1)'),
        ("VLOOKUP(2,#REF!,2,0)", "SUITE_FIRST_ERROR(2,#REF!,VLOOKUP(2,#REF!,2,0))"),
        ("SUM('Hoja 1'!A1,Ventas[[#This Row],[Total]]&1)", None),
        ("0.12345678901234567", "0.123456789012345"),
        ("DATE(A1,,1)", "DATE(SUITE_NUMBER(A1),,1)"),
        ("TRIM(A1)&1", "(SUITE_TRIM(A1)&SUITE_TEXT(1))"),
        ('SUBSTITUTE(A1,"a",)', 'SUITE_SUBSTITUTE(A1,"a","")'),
        ("WORKDAY(A1,5,)", "SUITE_WORKDAY(A1,5,0)"),
        ("COUNT(A1,1/0)", "COUNT(A1,SUITE_COUNTED((1/0)))"),
        ("MATCH(A1,B:B)", "SUITE_MATCH(A1,B:B,TRUE,1)"),
        ("VLOOKUP(A1,B:C,2)", "SUITE_LOOKUP(A1,B:C,2,TRUE,TRUE)"),
        ("HLOOKUP(A1,B:C,2,TRUE)", "SUITE_LOOKUP(A1,B:C,2,FALSE,TRUE)"),
        ("LEN(A1:A9)", "LEN(SUITE_TEXT(@INDEX(A1:A9,0,0)))"),
        ("SUM(A1:A9,B1:B9*2)", "SUM(A1:A9,(SUITE_NUMBER(@INDEX(B1:B9,0,0))*2))"),
        ("SUMPRODUCT(A1:A9*2)", "SUMPRODUCT((SUITE_NUMBER(A1:A9)*2))"),
        ("SUM(IF(A1:A9>1,B1:B9))", "SUM(IF((@INDEX(A1:A9,0,0)>1),B1:B9))"),
        ("A1:A9", "@A1:A9"),
        ("INDEX(A1:B9,2)", "INDEX(A1:B9,2,16385)"),
        ("INDEX(A1:A9,B1)", "@INDEX(A1:A9,SUITE_INDEX(B1))"),
        ("INDEX(A:A,MATCH(B1,B:B,0))*2", "(SUITE_NUMBER(INDEX(A:A,MATCH(B1,B:B,0)))*2)"),
    ],
)
def test_converts_where_excel_converts(text, expected):
    written = to_engine(text)
    if expected is None:
        assert "'Hoja 1'!A1" in written and "Ventas[[#This Row],[Total]]" in written
    else:
        assert written == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("LEN(A1:A9)", "LEN(SUITE_TEXT(A1:A9))"),
        ("SUM(A1:A9*2)", "SUM((SUITE_NUMBER(A1:A9)*2))"),
        ("MINA(IF(B1:B8>30,B1:B8))", 'SUITE_MINA("v",IF((B1:B8>30),B1:B8))'),
        ("A1:A9", "A1:A9"),
    ],
)
def test_an_array_formula_works_with_the_whole_range(text, expected):
    assert to_engine(text, is_array=True) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SUBTOTAL(9,A1:A5)", "SUBTOTAL((9+100*((9+0)<12)),A1:A5)"),
        ("SUM(A1:A5)", "SUM(A1:A5)"),
        ("AGGREGATE(9,4,A1:A5)", "AGGREGATE(9,4,A1:A5)"),
    ],
)
def test_with_a_filter_subtotal_leaves_the_hidden_rows_out(text, expected):
    assert to_engine(text, is_filtered=True) == expected
    assert to_engine(text) == text
