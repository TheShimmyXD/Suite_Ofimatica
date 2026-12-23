"""
Con qué ayuda Excel a escribir cada función: sus argumentos y su puesto en la lista.

Medido el 2026-12-22 en Excel 2024 en español (tests/fixtures/excel_helps.json): los argumentos son
los que mete Ctrl+Mayús+A, y la lista, la que se abre al escribir cada letra. Los corchetes salen de la
firma de la función; en las que traen los suyos se leyeron de la ventana de Excel. Ella numera los
que se repiten (criterio1), y Ctrl+Mayús+A no.
"""

from __future__ import annotations

from dataclasses import dataclass

from domain.formulas.function_names import SPANISH_NAMES
from domain.formulas.signatures import SIGNATURES

# Función en inglés y sus argumentos. Con ... se repiten los últimos; con | hay dos formas.
_ARGUMENTS = """
ABS(número) ACCRINT(emisión;primer_interés;liquidación;tasa;par;frecuencia;base;método_calc)
ACCRINTM(emisión;liquidación;tasa;par;base) ACOS(número) ACOSH(número) ACOT(número) ACOTH(número)
ADDRESS(fila;columna;abs;a1;hoja)
AGGREGATE(núm_función;opciones;matriz;[k]|núm_función;opciones;ref1;ref2;[ref3];...)

AMORLINC(costo;fecha_compra;primer_período;valor_residual;período;tasa;base)
AND(valor_lógico1;valor_lógico2;...) ARABIC(texto) AREAS(ref) ARRAYTOTEXT(array;format)
ASIN(número) ASINH(número) ATAN(número) ATAN2(coord_x;coord_y) ATANH(número)
AVEDEV(número1;número2;...) AVERAGE(número1;número2;...) AVERAGEA(valor1;valor2;...)
AVERAGEIF(rango;criterio;rango_promedio) AVERAGEIFS(rango_promedio;rango_criterios1;criterio1;...)
BAHTTEXT(número) BASE(número;raíz;longitud_mín) BESSELI(x;n) BESSELJ(x;n) BESSELK(x;n)
BESSELY(x;n) BETA.DIST(x;alfa;beta;acumulado;A;B) BETA.INV(probabilidad;alfa;beta;A;B)
BETADIST(x;alfa;beta;A;B) BETAINV(probabilidad;alfa;beta;A;B) BIN2DEC(número)
BIN2HEX(número;posiciones) BIN2OCT(número;posiciones)
BINOM.DIST(núm_éxito;ensayos;prob_éxito;acumulado)
BINOM.DIST.RANGE(ensayos;probabilidad_s;número_s;número_s2) BINOM.INV(ensayos;prob_éxito;alfa)
BINOMDIST(núm_éxito;ensayos;prob_éxito;acumulado) BITAND(número1;número2)
BITLSHIFT(número;cambio_cantidad) BITOR(número1;número2) BITRSHIFT(número;cambio_cantidad)
BITXOR(número1;número2) BYCOL(array;function) BYROW(array;function)
CEILING(número;cifra_significativa) CEILING.MATH(número;cifra_significativa;moda)
CELL(tipo_de_info;ref) CHAR(número) CHIDIST(x;grados_de_libertad)
CHIINV(probabilidad;grados_de_libertad) CHISQ.DIST(x;grados_de_libertad;acumulado)
CHISQ.DIST.RT(x;grados_de_probabilidad) CHISQ.INV(probabilidad;grados_de_libertad)
CHISQ.INV.RT(probabilidad;grados_de_libertad) CHISQ.TEST(rango_real;rango_esperado)
CHITEST(rango_real;rango_esperado) CHOOSE(núm_índice;valor1;valor2;...)
CHOOSECOLS(matriz;col_num1;col_num2;...) CHOOSEROWS(matriz;row_num1;row_num2;...) CLEAN(texto)
CODE(texto) COLUMN(ref) COLUMNS(matriz) COMBIN(número;tamaño) COMBINA(número;número_elegido)
COMPLEX(núm_real;i_núm;sufijo) CONCAT(texto1;...) CONCATENATE(texto1;texto2;...)
CONFIDENCE(alfa;desv_estándar;tamaño) CONFIDENCE.NORM(alfa;desv_estándar;tamaño)
CONFIDENCE.T(alfa;desv_estándar;tamaño) CONVERT(número;desde_unidad;a_unidad)
CORREL(matriz1;matriz2) COS(número) COSH(número) COT(número) COTH(número) COUNT(valor1;valor2;...)
COUNTA(valor1;valor2;...) COUNTBLANK(rango) COUNTIF(rango;criterio)
COUNTIFS(rango_criterios1;criterio1;...) COUPDAYBS(liquidación;vencimiento;frecuencia;base)
COUPDAYS(liquidación;vencimiento;frecuencia;base)
COUPDAYSNC(liquidación;vencimiento;frecuencia;base)
COUPNCD(liquidación;vencimiento;frecuencia;base) COUPNUM(liquidación;vencimiento;frecuencia;base)
COUPPCD(liquidación;vencimiento;frecuencia;base) COVAR(matriz1;matriz2)
COVARIANCE.P(matriz1;matriz2) COVARIANCE.S(matriz1;matriz2) CRITBINOM(ensayos;prob_éxito;alfa)
CSC(número) CSCH(número) CUBEKPIMEMBER(conexión;nombre_kpi;propiedad_kpi;título)
CUBEMEMBER(conexión;expresión_miembro;título)
CUBEMEMBERPROPERTY(conexión;expresión_miembro;propiedad)
CUBERANKEDMEMBER(conexión;expresión_conjunto;rango;título)
CUBESET(conexión;expresión_conjunto;título;orden;ordenar_por) CUBESETCOUNT(conjunto)
CUBEVALUE(conexión;expresión_miembro1;...)
CUMIPMT(tasa;nper;va;período_inicial;período_final;tipo)
CUMPRINC(tasa;nper;va;período_inicial;período_final;tipo) DATE(año;mes;día)
DATEVALUE(texto_de_fecha) DAVERAGE(base_de_datos;nombre_de_campo;criterios) DAY(núm_de_serie)
DAYS(fecha_inicial;fecha_final) DAYS360(fecha_inicial;fecha_final;método)
DB(costo;valor_residual;vida;período;mes) DCOUNT(base_de_datos;nombre_de_campo;criterios)
DCOUNTA(base_de_datos;nombre_de_campo;criterios) DDB(costo;valor_residual;vida;período;factor)
DEC2BIN(número;posiciones) DEC2HEX(número;posiciones) DEC2OCT(número;posiciones)
DECIMAL(número;raíz) DEGREES(ángulo) DELTA(número1;número2) DEVSQ(número1;número2;...)
DGET(base_de_datos;nombre_de_campo;criterios) DISC(liquidación;vencimiento;pr;amortización;base)
DMAX(base_de_datos;nombre_de_campo;criterios) DMIN(base_de_datos;nombre_de_campo;criterios)
DOLLAR(número;núm_de_decimales) DOLLARDE(dólar_fraccional;fracción)
DOLLARFR(dólar_decimal;fracción) DPRODUCT(base_de_datos;nombre_de_campo;criterios)
DROP(matriz;filas;columnas) DSTDEV(base_de_datos;nombre_de_campo;criterios)
DSTDEVP(base_de_datos;nombre_de_campo;criterios) DSUM(base_de_datos;nombre_de_campo;criterios)
DURATION(liquidación;vencimiento;cupón;rdto;frecuencia;base)
DVAR(base_de_datos;nombre_de_campo;criterios) DVARP(base_de_datos;nombre_de_campo;criterios)
EDATE(fecha_inicial;meses) EFFECT(tasa_nominal;núm_per_año) ENCODEURL(texto)
EOMONTH(fecha_inicial;meses) ERF(límite_inferior;límite_superior) ERF.PRECISE(X) ERFC(x)
ERFC.PRECISE(X) ERROR.TYPE(valor_de_error) EVEN(número) EXACT(texto1;texto2) EXP(número)
EXPAND(matriz;filas;columnas;pad_with) EXPON.DIST(x;lambda;acum) EXPONDIST(x;lambda;acum)
F.DIST(x;grados_de_libertad1;grados_de_libertad2;acumulado)
F.DIST.RT(x;grados_de_libertad1;grados_de_libertad2)
F.INV(probabilidad;grados_de_libertad1;grados_de_libertad2)
F.INV.RT(probabilidad;grados_de_libertad1;grados_de_libertad2) F.TEST(matriz1;matriz2)
FACT(número) FACTDOUBLE(número) FALSE() FDIST(x;grados_de_libertad1;grados_de_libertad2)
FILTER(matriz;incluir;si_vacío) FILTERXML(xml;rutax)
FIND(texto_buscado;dentro_del_texto;núm_inicial)
FINV(probabilidad;grados_de_libertad1;grados_de_libertad2) FISHER(x) FISHERINV(y)
FIXED(número;decimales;no_separar_millares) FLOOR(número;cifra_significativa)
FLOOR.MATH(número;cifra_significativa;moda) FORECAST(x;conocido_y;conocido_x)
FORECAST.ETS(fecha_objetivo;valores;escaladetiempo;estacionalidad;finalización_datos;agregación)
FORECAST.ETS.CONFINT(fecha_objetivo;valores;escaladetiempo;nivel_confianza;estacionalidad;finalización_datos;agregación)
FORECAST.ETS.SEASONALITY(valores;escaladetiempo;finalización_datos;agregación)
FORECAST.ETS.STAT(valores;escaladetiempo;tipo_estadística;estacionalidad;completación_datos;agregación)
FORECAST.LINEAR(x;conocido_y;conocido_x) FORMULATEXT(referencia) FREQUENCY(datos;grupos)
FTEST(matriz1;matriz2) FV(tasa;nper;pago;va;tipo) FVSCHEDULE(principal;programación) GAMMA(x)
GAMMA.DIST(x;alfa;beta;acumulado) GAMMA.INV(probabilidad;alfa;beta)
GAMMADIST(x;alfa;beta;acumulado) GAMMAINV(prob;alfa;beta) GAMMALN(x) GAMMALN.PRECISE(x) GAUSS(x)
GCD(número1;número2;...) GEOMEAN(número1;número2;...) GESTEP(número;paso)
GETPIVOTDATA(camp_datos;tabla_dinámica;campo;elemento;...)
GROWTH(conocido_y;conocido_x;nueva_matriz_x;constante) HARMEAN(número1;número2;...)
HEX2BIN(número;posiciones) HEX2DEC(número) HEX2OCT(número;posiciones)
HLOOKUP(valor_buscado;matriz_buscar_en;indicador_filas;ordenado) HOUR(núm_de_serie)
HSTACK(matriz1;matriz2;...) HYPERLINK(ubicación_del_vínculo;nombre_descriptivo)
HYPGEOM.DIST(muestra_éxito;núm_de_muestra;población_éxito;núm_de_población;acumulado)
HYPGEOMDIST(muestra_éxito;núm_de_muestra;población_éxito;núm_de_población)
IF(prueba_lógica;[valor_si_verdadero];[valor_si_falso]) IFERROR(valor;valor_si_error)
IFNA(valor;valor_si_nd) IFS(prueba_lógica1;valor_si_verdadero1;...) IMABS(inúmero)
IMAGE(origen;texto_alternativo;dimensiones;alto;ancho) IMAGINARY(inúmero) IMARGUMENT(inúmero)
IMCONJUGATE(inúmero) IMCOS(inúmero) IMCOSH(númeroi) IMCOT(númeroi) IMCSC(númeroi) IMCSCH(númeroi)
IMDIV(inúmero1;inúmero2) IMEXP(inúmero) IMLN(inúmero) IMLOG10(inúmero) IMLOG2(inúmero)
IMPOWER(inúmero;número) IMPRODUCT(inúmero1;inúmero2;...) IMREAL(inúmero) IMSEC(númeroi)
IMSECH(númeroi) IMSIN(inúmero) IMSINH(númeroi) IMSQRT(inúmero) IMSUB(inúmero1;inúmero2)
IMSUM(inúmero1;inúmero2;...) IMTAN(númeroi)
INDEX(matriz;núm_fila;[núm_columna]|ref;núm_fila;[núm_columna];[núm_área])
INDIRECT(ref;a1) INFO(tipo) INT(número)
INTERCEPT(conocido_y;conocido_x) INTRATE(liquidación;vencimiento;inversión;amortización;base)
IPMT(tasa;período;nper;va;vf;tipo) IRR(valores;estimar) ISBLANK(valor) ISERR(valor) ISERROR(valor)
ISEVEN(número) ISFORMULA(referencia) ISLOGICAL(valor) ISNA(valor) ISNONTEXT(valor) ISNUMBER(valor)
ISODD(número) ISOMITTED(argument) ISOWEEKNUM(fecha) ISPMT(tasa;período;nper;va) ISREF(valor)
ISTEXT(valor) KURT(número1;número2;...) LAMBDA(parámetro_o_cálculo;...) LARGE(matriz;k)
LCM(número1;número2;...) LEFT(texto;núm_de_caracteres) LEN(texto)
LINEST(conocido_y;conocido_x;const;stats) LN(número) LOG(número;base) LOG10(número)
LOGEST(conocido_y;conocido_x;constante;estadística) LOGINV(probabilidad;media;desv_estándar)
LOGNORM.DIST(x;media;desv_estándar;acumulado) LOGNORM.INV(probabilidad;media;desv_estándar)
LOGNORMDIST(x;media;desv_estándar)
LOOKUP(valor_buscado;vector_de_comparación;[vector_resultado]|valor_buscado;matriz)
LOWER(texto) MAKEARRAY(rows;columns;function)
MAP(array;lambda_or_array2;...) MATCH(valor_buscado;matriz_buscada;tipo_de_coincidencia)
MAX(número1;número2;...) MAXA(valor1;valor2;...) MAXIFS(rango_max;rango_criterios1;criterios1;...)
MDETERM(matriz) MDURATION(liquidación;vencimiento;cupón;rdto;frecuencia;base)
MEDIAN(número1;número2;...) MID(texto;posición_inicial;núm_de_caracteres) MIN(número1;número2;...)
MINA(valor1;valor2;...) MINIFS(rango_min;rango_criterios1;criterios1;...) MINUTE(núm_de_serie)
MINVERSE(matriz) MIRR(valores;tasa_financiamiento;tasa_reinversión) MMULT(matriz1;matriz2)
MOD(número;núm_divisor) MODE(número1;número2;...) MODE.MULT(número1;número2;...)
MODE.SNGL(número1;número2;...) MONTH(núm_de_serie) MROUND(número;múltiplo)
MULTINOMIAL(número1;número2;...) MUNIT(dimension) N(valor) NA()
NEGBINOM.DIST(núm_fracasos;núm_éxitos;prob_éxito;acumulado)
NEGBINOMDIST(núm_fracasos;núm_éxitos;prob_éxito) NETWORKDAYS(fecha_inicial;fecha_final;vacaciones)
NETWORKDAYS.INTL(fecha_inicial;fecha_final;fin_de_semana;días_no_laborables)
NOMINAL(tasa_efect;núm_per_año) NORM.DIST(x;media;desv_estándar;acumulado)
NORM.INV(probabilidad;media;desv_estándar) NORM.S.DIST(z;acumulado) NORM.S.INV(probabilidad)
NORMDIST(x;media;desv_estándar;acum) NORMINV(probabilidad;media;desv_estándar) NORMSDIST(z)
NORMSINV(probabilidad) NOT(valor_lógico) NOW() NPER(tasa;pago;va;vf;tipo)
NPV(tasa;valor1;valor2;...) NUMBERVALUE(texto;separador_decimal;separador_grupo)
OCT2BIN(número;posiciones) OCT2DEC(número) OCT2HEX(número;posiciones) ODD(número)
ODDFPRICE(liquidación;vencimiento;emisión;primer_cupón;tasa;rdto;amortización;frecuencia;base)
ODDFYIELD(liquidación;vencimiento;emisión;primer_cupón;tasa;pr;amortización;frecuencia;base)
ODDLPRICE(liquidación;vencimiento;último_interés;tasa;rdto;amortización;frecuencia;base)
ODDLYIELD(liquidación;vencimiento;último_interés;tasa;pr;amortización;frecuencia;base)
OFFSET(ref;filas;columnas;alto;ancho) OR(valor_lógico1;valor_lógico2;...) PDURATION(tasa;va;vf)
PEARSON(matriz1;matriz2) PERCENTILE(matriz;k) PERCENTILE.EXC(matriz;k) PERCENTILE.INC(matriz;k)
PERCENTRANK(matriz;x;cifra_significativa) PERCENTRANK.EXC(array;x;significance)
PERCENTRANK.INC(array;x;significance) PERMUT(número;tamaño) PERMUTATIONA(número;número_elegido)
PHI(x) PI() PMT(tasa;nper;va;vf;tipo) POISSON(x;media;acumulado) POISSON.DIST(x;media;acumulado)
POWER(número;potencia) PPMT(tasa;período;nper;va;vf;tipo)
PRICE(liquidación;vencimiento;tasa;rdto;amortización;frecuencia;base)
PRICEDISC(liquidación;vencimiento;descuento;amortización;base)
PRICEMAT(liquidación;vencimiento;emisión;tasa;rdto;base)
PROB(rango_x;rango_probabilidad;límite_inf;límite_sup) PRODUCT(número1;número2;...) PROPER(texto)
PV(tasa;nper;pago;vf;tipo) QUARTILE(matriz;cuartil) QUARTILE.EXC(matriz;cuartil)
QUARTILE.INC(matriz;cuartil) QUOTIENT(numerador;denominador) RADIANS(ángulo) RAND()
RANDARRAY(filas;columnas;min;max;entero) RANDBETWEEN(inferior;superior)
RANK(número;referencia;orden) RANK.AVG(número;referencia;orden) RANK.EQ(número;referencia;orden)
RATE(nper;pago;va;vf;tipo;estimar) RECEIVED(liquidación;vencimiento;inversión;descuento;base)
REDUCE(initial_value;array;function)
REPLACE(texto_original;núm_inicial;núm_de_caracteres;texto_nuevo) REPT(texto;núm_de_veces)
RIGHT(texto;núm_de_caracteres) ROMAN(número;forma) ROUND(número;núm_decimales)
ROUNDDOWN(número;núm_decimales) ROUNDUP(número;núm_decimales) ROW(ref) ROWS(matriz)
RRI(nper;va;vf) RSQ(conocido_y;conocido_x) SCAN(initial_value;array;function)
SEARCH(texto_buscado;dentro_del_texto;núm_inicial) SEC(número) SECH(número) SECOND(núm_de_serie)
SEQUENCE(filas;columnas;inicio;paso) SERIESSUM(x;n;m;coeficientes) SHEET(valor) SHEETS(referencia)
SIGN(número) SIN(número) SINH(número) SKEW(número1;número2;...) SKEW.P(número1;número2;...)
SLN(costo;valor_residual;vida) SLOPE(conocido_y;conocido_x) SMALL(matriz;k)
SORT(matriz;ordenar_índice;criterio_ordenación;por_col) SORTBY(matriz;por_matriz1;[orden1];...)
SQRT(número) SQRTPI(número) STANDARDIZE(x;media;desv_estándar) STDEV(número1;número2;...)
STDEV.P(número1;número2;...) STDEV.S(número1;número2;...) STDEVA(valor1;valor2;...)
STDEVP(número1;número2;...) STDEVPA(valor1;valor2;...) STEYX(conocido_y;conocido_x)

STOCKHISTORY(stock;fecha_inicio;[fecha_fin];[rango];[encabezados];[propiedades1];...)

SUBSTITUTE(texto;texto_original;texto_nuevo;núm_de_repeticiones) SUBTOTAL(núm_función;ref1;...)
SUM(número1;número2;...) SUMIF(rango;criterio;rango_suma)
SUMIFS(rango_suma;rango_criterios1;criterio1;...) SUMPRODUCT(matriz1;matriz2;matriz3;...)
SUMSQ(número1;número2;...) SUMX2MY2(matriz_x;matriz_y) SUMX2PY2(matriz_x;matriz_y)
SUMXMY2(matriz_x;matriz_y)
SWITCH(expresión;valor1;resultado1;[predeterminado_o_valor2;resultado2];...)
SYD(costo;valor_residual;vida;período) T(valor) T.DIST(x;grados_de_libertad;acumulado)
T.DIST.2T(x;grados_de_libertad) T.DIST.RT(x;grados_de_libertad)
T.INV(probabilidad;grados_de_libertad) T.INV.2T(probabilidad;grados_de_libertad)
T.TEST(matriz1;matriz2;colas;tipo) TAKE(matriz;filas;columnas) TAN(número) TANH(número)
TBILLEQ(liquidación;vencimiento;descuento) TBILLPRICE(liquidación;vencimiento;descuento)
TBILLYIELD(liquidación;vencimiento;pr) TDIST(x;grados_de_libertad;colas) TEXT(valor;formato)
TEXTAFTER(texto;delimitador;instance_num;match_mode;match_end;if_not_found)
TEXTBEFORE(texto;delimitador;instance_num;match_mode;match_end;if_not_found)
TEXTJOIN(delimitador;ignorar_vacías;texto1;...)
TEXTSPLIT(text;col_delimiter;row_delimiter;ignore_empty;match_mode;pad_with)
TIME(hora;minuto;segundo) TIMEVALUE(texto_de_hora) TINV(probabilidad;grados_de_libertad)
TOCOL(matriz;ignorar;scan_by_column) TODAY() TOROW(matriz;ignorar;scan_by_column)
TRANSPOSE(matriz) TREND(conocido_y;conocido_x;nueva_matriz_x;constante) TRIM(texto)
TRIMMEAN(matriz;porcentaje) TRUE() TRUNC(número;núm_decimales) TTEST(matriz1;matriz2;colas;tipo)
TYPE(valor) UNICHAR(número) UNICODE(texto) UNIQUE(matriz;by_col;exactly_once) UPPER(texto)
VALUE(texto) VALUETOTEXT(value;format) VAR(número1;número2;...) VAR.P(número1;número2;...)
VAR.S(número1;número2;...) VARA(valor1;valor2;...) VARP(número1;número2;...)
VARPA(valor1;valor2;...)
VDB(costo;valor_residual;vida;período_inicial;período_final;factor;sin_cambios)
VLOOKUP(valor_buscado;matriz_tabla;indicador_columnas;rango) VSTACK(matriz1;matriz2;...)
WEEKDAY(núm_de_serie;tipo) WEEKNUM(número_serie;tipo_devuelto) WEIBULL(x;alfa;beta;acumulado)
WEIBULL.DIST(x;alfa;beta;acumulado) WORKDAY(fecha_inicial;días;vacaciones)
WORKDAY.INTL(fecha_inicial;días;fin_de_semana;días_no_laborables)
WRAPCOLS(vector;wrap_count;pad_with) WRAPROWS(vector;wrap_count;pad_with)
XIRR(valores;fechas;estimar)
XLOOKUP(valor_buscado;matriz_buscada;matriz_devuelta;si_no_se_encuentra;modo_de_coincidencia;modo_de_búsqueda)
XMATCH(valor_buscado;matriz_buscada;modo_de_coincidencia;modo_de_búsqueda)
XNPV(tasa;valores;fechas) XOR(lógico1;lógico2;...) YEAR(núm_de_serie)
YEARFRAC(fecha_inicial;fecha_final;base)
YIELD(liquidación;vencimiento;tasa;pr;amortización;frecuencia;base)
YIELDDISC(liquidación;vencimiento;pr;amortización;base)
YIELDMAT(liquidación;vencimiento;emisión;tasa;pr;base) Z.TEST(matriz;x;sigma)
ZTEST(matriz;x;sigma)
"""
# Excel las calcula pero no las ofrece en la lista, o su versión 2024 no las tiene.
_UNLISTED = """
AMORDEGRC ASC CEILING.PRECISE DATEDIF DATESTRING DBCS ECMA.CEILING EUROCONVERT FINDB FLOOR.PRECISE
GROUPBY ISO.CEILING LEFTB LENB MIDB NUMBERSTRING PERCENTOF PHONETIC PIVOTBY REGEXEXTRACT
REGEXREPLACE REGEXTEST REPLACEB RIGHTB SEARCHB TRIMRANGE USDOLLAR
"""
# Reemplazadas por otra más nueva: van al final.
_OLDER = """
BETADIST BETAINV BINOMDIST CEILING CHIDIST CHIINV CHITEST CONCATENATE CONFIDENCE COVAR CRITBINOM
EXPONDIST FDIST FINV FLOOR FORECAST FTEST GAMMADIST GAMMAINV HYPGEOMDIST LOGINV LOGNORMDIST MODE
NEGBINOMDIST NORMDIST NORMINV NORMSDIST NORMSINV PERCENTILE PERCENTRANK POISSON QUARTILE RANK
STDEV STDEVP TDIST TINV TTEST VAR VARP WEIBULL ZTEST
"""
# La suite no las admite al escribir.
_REJECTED = "LAMBDA LET"


@dataclass(frozen=True, slots=True)
class FunctionHelp:
    """
    name va en español. forms son las maneras de escribirla, casi siempre una, con cada argumento
    como se muestra: entre corchetes, los que se pueden dejar. is_older es que hay otra más nueva.
    """

    name: str
    english: str
    forms: tuple[tuple[str, ...], ...]
    is_older: bool = False


def _form(text: str, required: int) -> tuple[str, ...]:
    """Los argumentos como se muestran. Si el texto ya trae corchetes, vale como está."""
    names = text.split(";") if text else []
    if "[" in text:
        return tuple(names)
    return tuple(
        f"[{name}]" if i >= required and name != "..." else name for i, name in enumerate(names)
    )


def _build() -> tuple[FunctionHelp, ...]:
    older, rejected = set(_OLDER.split()), set(_REJECTED.split())
    found = []
    for item in _ARGUMENTS.split():
        english, _, text = item.removesuffix(")").partition("(")
        if english in rejected:
            continue
        signature = SIGNATURES.get(english)
        # Sin firma medida solo se sabe que el primero hace falta.
        required = min(signature.counts) if signature else 1
        forms = tuple(_form(form, required) for form in text.split("|"))
        found.append(FunctionHelp(SPANISH_NAMES[english], english, forms, english in older))
    return tuple(found)


# Las que se ofrecen al escribir, sin orden.
FUNCTION_HELPS = _build()
UNLISTED = frozenset(_UNLISTED.split())
