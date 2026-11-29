"""Helpers puros de fecha, hora y tono para el agente Recordatorios.

No llaman a Brain ni al LLM: se pueden probar con tests unitarios.
Todas las funciones de parseo devuelven None si el dato no es válido.
"""

import re
import unicodedata
from datetime import date, datetime, time, timedelta

VALID_TONES = ("tono1", "tono2", "tono3")
DEFAULT_TONE = "tono1"

FORMATO_FECHA = "%d-%m-%Y"          # como se guarda en Reminder["Fecha"]
FORMATO_HORA = "%H:%M"              # como se guarda en Reminder["Hora"]
FORMATO_BRAIN = "%Y-%m-%d %H:%M"    # scheduled_at que se envía a Brain


def quitar_acentos(texto):
    texto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower().strip()


def parse_fecha(valor, hoy=None):
    """Convierte una fecha a `date`.

    Acepta DD-MM-YYYY, DD/MM/YYYY, DD.MM.YYYY, YYYY-MM-DD, DD-MM-YY y DD-MM (sin año:
    este año, o el siguiente si esa fecha ya ha pasado). Comprueba que la fecha exista
    (rechaza 31-02, 30-02, etc.).
    """
    texto = str(valor or "").strip()
    if not texto:
        return None
    hoy = hoy or date.today()

    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", texto)
    if m:
        anio, mes, dia = (int(x) for x in m.groups())
        return _crear_fecha(anio, mes, dia)

    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{2}|\d{4}))?", texto)
    if not m:
        return None
    dia, mes = int(m.group(1)), int(m.group(2))
    if m.group(3) is None:
        fecha = _crear_fecha(hoy.year, mes, dia)
        if fecha and fecha < hoy:
            fecha = _crear_fecha(hoy.year + 1, mes, dia)
        return fecha
    anio = int(m.group(3))
    if anio < 100:
        anio += 2000
    return _crear_fecha(anio, mes, dia)


def _crear_fecha(anio, mes, dia):
    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def hora_fin_de_dia(valor):
    """'24:00' / '24:30' = las 12 (y media) de la noche al final del día indicado.

    Devuelve la hora del día siguiente ('00:00', '00:30'), o None si no es una de esas.
    """
    m = re.fullmatch(r"24(?:[:.h]([0-5]\d)(?::00)?)?h?", quitar_acentos(valor).replace(" ", ""))
    return f"00:{m.group(1) or '00'}" if m else None


def es_medianoche_fin_de_dia(valor):
    """'24:00' = las 12 de la noche al final del día indicado (00:00 del día siguiente)."""
    return hora_fin_de_dia(valor) is not None


def parse_hora(valor):
    """Convierte una hora a `time`. Acepta HH:MM, H:MM, HH.MM, HHhMM, HH:MM:SS y HH."""
    texto = quitar_acentos(valor).replace(" ", "")
    if not texto:
        return None
    m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2})(?::(\d{2}))?)?h?", texto)
    if not m:
        return None
    hora = int(m.group(1))
    minuto = int(m.group(2) or 0)
    if hora > 23 or minuto > 59:
        return None
    return time(hora, minuto)


def normalizar_tono(valor):
    """Devuelve tono1|tono2|tono3. Acepta 'tono 2', 'Tono2', '2'. Si no es válido: tono1."""
    texto = quitar_acentos(valor).replace(" ", "")
    if texto in VALID_TONES:
        return texto
    m = re.fullmatch(r"(?:tono)?([123])", texto)
    if m:
        return f"tono{m.group(1)}"
    palabras = {"uno": "tono1", "dos": "tono2", "tres": "tono3"}
    m = re.fullmatch(r"(?:tono)?(uno|dos|tres)", texto)
    if m:
        return palabras[m.group(1)]
    return DEFAULT_TONE


# ----------------------------------------------------------------------
# Ambigüedad mañana/tarde («a las 2»)
# ----------------------------------------------------------------------

NUMEROS = {
    "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12,
    # Catalán («a les nou»): antes el código no veía la hora y aceptaba las 09:00 del LLM sin
    # preguntar mañana o tarde, cuando «a las 9» sí se pregunta (auditoría F2-13).
    "dues": 2, "quatre": 4, "cinc": 5, "sis": 6, "set": 7, "vuit": 8, "nou": 9, "deu": 10,
    "onze": 11, "dotze": 12,
}
_NUM = r"(\d{1,2}|" + "|".join(NUMEROS) + r")"
RE_HORAS_DICHAS = (
    # «a las 2», «para las 8», «sobre las dos», «a eso de las 9», «a la una», «a les nou»
    re.compile(r"\b(?:a|para|sobre|hacia|de)\s+(?:las?|les)\s+" + _NUM + r"\b"),
    # «mañana, las 9», «las 8 y media», «las 2 de la tarde» (sin preposición; para no
    # confundir con «riega las 2 parcelas», detrás tiene que venir fin, y/menos, :MM o franja)
    re.compile(r"\b(?:las?|les)\s+" + _NUM
               + r"(?=\s*(?:$|:|y |i |menos |menys |en punto|en punt|de la |por la |del ))"),
    # «mañana 9:00», «9h30»
    re.compile(r"\b(\d{1,2})[:h]\d{2}\b"),
)
# Frases que corrigen una hora («no a las 2 sino a las 3»): no son dos recordatorios.
RE_CORRECCION = re.compile(r"\b(?:mejor|sino|cambia|cambialo|en vez|en lugar|no)\b")

# Franja dicha junto a la hora (estricta: «mañana» suelto es «el día siguiente»).
RE_PM_ESTRICTA = re.compile(
    r"\b(?:de la|por la|esta) (?:tarde|noche)\b|\bmediodia\b|\bp ?m\b"
    r"|\b(?:de la|per la|aquesta) (?:tarda|nit)\b|\bdel vespre\b|\bmigdia\b"  # catalán
)
RE_AM_ESTRICTA = re.compile(
    r"\b(?:de la|por la) (?:manana|madrugada)\b|\besta manana\b|\bmadrugada\b|\ba ?m\b"
    r"|\b(?:del|aquest) mati\b|\bmatinada\b"  # catalán
)
# Respuesta a «¿de la mañana o de la tarde?» (aquí «mañana» sí es la franja).
RE_PM_RESPUESTA = re.compile(r"\b(?:tarde|noche|mediodia|p ?m|tarda|nit|vespre|migdia)\b")
RE_AM_RESPUESTA = re.compile(r"\b(?:manana|madrugada|temprano|a ?m|mati|matinada)\b")
# Mensaje que SOLO responde a la franja (no trae ninguna fecha nueva).
RE_SOLO_FRANJA = re.compile(
    r"^(?:(?:pues|es|son|seria|sera) )?(?:a las? \S+ )?(?:de |por |del |al |a )?(?:la )?"
    r"(?:manana|tarde|noche|madrugada|mediodia|medianoche|a ?m|p ?m)(?: por favor)?$"
)

# Las 12: ¿mediodía o medianoche? («las 12 de la mañana» y «de la tarde» son el mediodía).
# «De la noche» = medianoche al final de ese día (como «el viernes a las 12 de la noche» =
# sábado 00:00); «de la madrugada» = las 00:00 de ese mismo día.
RE_12_NOCHE_ESTRICTA = re.compile(
    r"\bmedianoche\b|\b(?:de la|por la|esta) noche\b|\bde noche\b|\bmitjanit\b|\bde la nit\b")
RE_12_MADRUGADA_ESTRICTA = re.compile(r"\bmadrugada\b")
RE_12_MEDIODIA_ESTRICTA = re.compile(
    r"\bmediodia\b|\b(?:de la|por la|esta) (?:manana|tarde)\b|\bp ?m\b|\bmigdia\b|\bdel mati\b|\bde la tarda\b")
RE_12_NOCHE_RESPUESTA = re.compile(r"\b(?:noche|medianoche|nit|mitjanit)\b")
RE_12_MADRUGADA_RESPUESTA = RE_12_MADRUGADA_ESTRICTA
RE_12_MEDIODIA_RESPUESTA = re.compile(r"\b(?:mediodia|dia|manana|tarde|p ?m|migdia|mati|tarda)\b")
# Hora que da cada franja de las 12 ('24:MM' lo pasa validateReminder al día siguiente).
HORAS_12 = {"mediodia": 12, "noche": 24, "madrugada": 0}


def horas_dichas(texto):
    """Horas (int) que el usuario dice en el texto normalizado, en orden de aparición."""
    encontradas = {}
    for patron in RE_HORAS_DICHAS:
        for m in patron.finditer(texto):
            valor = m.group(1)
            encontradas.setdefault(m.start(1), NUMEROS[valor] if valor in NUMEROS else int(valor))
    return [encontradas[pos] for pos in sorted(encontradas)]


def hora_dicha(texto):
    """Primera hora (int) que el usuario dice en el texto normalizado, o None."""
    horas = horas_dichas(texto)
    return horas[0] if horas else None


# Hora dicha justo después de corregir: «a las 2, no, a las 3», «a las 9, mejor a las 10»,
# «no a las 2 sino a las 3». Tiene que ir pegada a la palabra de corrección: en «a las 5 que
# no se me olvide la reunión de las 6» el «no» no corrige ninguna hora.
RE_HORA_CORREGIDA = re.compile(
    r"\b(?:no|mejor|sino|perdon)\s+(?:mejor\s+)?(?:(?:a|para|sobre|hacia)\s+)?las?\s+" + _NUM + r"\b"
)


# «cambia el de las 9 a las 10»: con un verbo de cambio, de las X a las Y vale la Y. Sin verbo,
# «de las 9 a las 10» es un rango (la reunión) y vale la primera.
RE_DE_A_LAS = re.compile(r"\bde\s+las?\s+" + _NUM + r"\b.*?\ba\s+las?\s+" + _NUM + r"\b")
RE_VERBO_CAMBIO = re.compile(r"\b(?:cambia|cambialo|cambiala|pasa|pasalo|pasala|mueve|muevelo|muevela)\b")


def hora_que_vale(texto):
    """(hora, desde): la hora que vale del mensaje y desde qué posición buscar su franja.

    Normalmente la primera hora dicha (desde 0). Si el usuario se corrige, la corregida
    (la última), y su franja se busca a partir de la corrección: en «a las 9 de la noche,
    no, a las 10 de la mañana» vale «10 de la mañana». Antes ganaba siempre la primera
    («a las 9, no, mejor a las 10 de la mañana» se guardaba a las 09:00: auditoría).
    """
    horas = horas_dichas(texto)
    if not horas:
        return None, 0
    corregidas = list(RE_HORA_CORREGIDA.finditer(texto)) if len(horas) >= 2 else []
    if corregidas:
        m = corregidas[-1]
        valor = m.group(1)
        return (NUMEROS[valor] if valor in NUMEROS else int(valor)), m.start()
    if len(horas) >= 2 and RE_VERBO_CAMBIO.search(texto):
        m = RE_DE_A_LAS.search(texto)
        if m:
            valor = m.group(2)
            return (NUMEROS[valor] if valor in NUMEROS else int(valor)), m.start(2)
    return horas[0], 0


# Respuesta con solo la hora a «¿A qué hora?»: «5», «las cinco», «a la una y media».
RE_HORA_SUELTA = re.compile(
    r"^(?:pues )?(?:a )?(?:las? )?" + _NUM
    + r"(?: y media| y cuarto| menos cuarto| en punto)?(?: por favor)?$"
)


def hora_suelta(texto):
    """Hora (int) si el mensaje es SOLO una hora sin «a las» («5», «cinco»), o None."""
    m = RE_HORA_SUELTA.match(texto)
    if not m:
        return None
    valor = m.group(1)
    return NUMEROS[valor] if valor in NUMEROS else int(valor)


def varias_horas(texto):
    """True si el mensaje parece pedir varios recordatorios («a las 17 y a las 20»)."""
    return len(set(horas_dichas(texto))) >= 2 and not RE_CORRECCION.search(texto)


def es_hora_ambigua(hora):
    """1..11 puede ser de mañana o de tarde; 12, del mediodía o de la noche.
    0 y 13..23 no son ambiguas."""
    return hora is not None and 1 <= hora <= 12


def franja_12(texto, estricta=True):
    """'mediodia', 'noche', 'madrugada' o None para «las 12» según el texto normalizado."""
    if estricta:
        patrones = (("noche", RE_12_NOCHE_ESTRICTA), ("madrugada", RE_12_MADRUGADA_ESTRICTA),
                    ("mediodia", RE_12_MEDIODIA_ESTRICTA))
    else:
        patrones = (("noche", RE_12_NOCHE_RESPUESTA), ("madrugada", RE_12_MADRUGADA_RESPUESTA),
                    ("mediodia", RE_12_MEDIODIA_RESPUESTA))
    for valor, patron in patrones:
        if patron.search(texto):
            return valor
    return None


def franja_para(base, texto, estricta=True):
    """Franja de `base` (12h, time o 'HH:MM'): las 12 (base 0:MM) van con mediodía/noche,
    el resto con mañana/tarde."""
    t = parse_hora(base) if isinstance(base, str) else base
    if t is not None and t.hour == 0:
        return franja_12(texto, estricta)
    valor = franja(texto, estricta)
    # «las 2 de la noche» son las 02:00 (de madrugada), no las 14:00; «las 10 de la noche»
    # sí son las 22:00.
    if (valor == "pm" and t is not None and 1 <= t.hour <= 5
            and re.search(r"\b(?:noche|nit)\b", texto) and not re.search(r"\b(?:tarde|mediodia|tarda)\b", texto)):
        return "am"
    return valor


def pregunta_franja(base):
    """'¿A las 2 de la mañana o de la tarde?' o '¿A las 12 del mediodía o de la noche?'."""
    t = parse_hora(base) if isinstance(base, str) else base
    if t.hour == 0:
        return f"¿A las {hora_hablada(t)} del mediodía o de la noche?"
    return f"¿A las {hora_hablada(t)} de la mañana o de la tarde?"


def franja(texto, estricta=True):
    """'pm', 'am' o None según el texto normalizado. PM gana («mañana por la tarde»)."""
    re_pm, re_am = (
        (RE_PM_ESTRICTA, RE_AM_ESTRICTA) if estricta else (RE_PM_RESPUESTA, RE_AM_RESPUESTA)
    )
    if re_pm.search(texto):
        return "pm"
    if re_am.search(texto):
        return "am"
    return None


def es_solo_franja(texto):
    return bool(RE_SOLO_FRANJA.match(texto))


def base_12h(hora_llm, hora_texto):
    """Hora en formato 12h (0..11) para preguntar la franja.

    Usa los minutos del LLM si su hora encaja con lo que dijo el usuario
    («a las 2 y media» -> 02:30 o 14:30; «a las 2 menos cuarto» -> 01:45).
    Si no, la hora dicha en punto.
    """
    t = parse_hora(hora_llm)
    if t and t.hour % 12 in (hora_texto % 12, (hora_texto - 1) % 12):
        return time(t.hour % 12, t.minute)
    return time(hora_texto % 12, 0)


def aplicar_franja(base, franja_valor):
    """`base` en 12h (time o 'HH:MM') + 'am'/'pm' -> 'HH:MM' en 24h.
    Las 12 con 'mediodia' / 'noche' / 'madrugada' -> '12:MM' / '24:MM' / '00:MM'."""
    t = parse_hora(base) if isinstance(base, str) else base
    if franja_valor in HORAS_12:
        return f"{HORAS_12[franja_valor]:02d}:{t.minute:02d}"
    hora = t.hour % 12 + (12 if franja_valor == "pm" else 0)
    return time(hora, t.minute).strftime(FORMATO_HORA)


def hora_hablada(base):
    """'2' o '2:30' para la pregunta."""
    t = parse_hora(base) if isinstance(base, str) else base
    hora = t.hour % 12 or 12
    return f"{hora}" if t.minute == 0 else f"{hora}:{t.minute:02d}"


# ----------------------------------------------------------------------
# Día sin mes («para el 1»)
# ----------------------------------------------------------------------

MESES_NUM = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}
RE_MES = re.compile(r"\b(" + "|".join(MESES_NUM) + r")\b")
RE_MES_RELATIVO = re.compile(
    r"\b(?:(este) mes|(?:el )?(?:mes que viene|proximo mes|siguiente mes))\b"
)
# Expresiones que ya fijan el día sin necesitar mes.
RE_DIA_RELATIVO = re.compile(
    r"\b(?:hoy|manana|pasado manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo|"
    r"semana|dias|minutos?|horas?)\b|\b(?:en|dentro de) (?:un|una|\d+) dia\b"
)
RE_FRANJA_FRASE = re.compile(r"\b(?:de|por) la (?:manana|tarde|noche|madrugada)\b")
RE_FECHA_NUMERICA = re.compile(r"\d{1,2}\s*[/.-]\s*\d{1,2}")
_DIA = r"(\d{1,2}|primero)"
RE_DIA_SOLO = re.compile(r"^(?:para )?(?:el )?(?:dia )?" + _DIA + r"$")
RE_DIA_EN_FRASE = re.compile(r"\b(?:el|dia)\s+" + _DIA + r"\b")


def mes_dicho(texto, hoy=None):
    """Mes (1..12) dicho en el texto normalizado («de diciembre», «el mes que viene») o None."""
    m = RE_MES.search(texto)
    if m:
        return MESES_NUM[m.group(1)]
    m = RE_MES_RELATIVO.search(texto)
    if m:
        hoy = hoy or date.today()
        return hoy.month if m.group(1) else hoy.month % 12 + 1
    return None


def quitar_horas(texto):
    for patron in RE_HORAS_DICHAS:
        texto = patron.sub(" ", texto)
    return texto


def dia_sin_mes(texto, texto_original="", permitir_numero_suelto=False):
    """Día (1..31) que el usuario dice sin mes («para el 1», «el día 5»), o None.

    No cuenta si el mensaje ya fija la fecha de otra forma: mes dicho, fecha numérica
    (20/08), «mañana», «el viernes», «en 3 días»… Las horas («a las 2») se ignoran.
    Un número suelto («1») solo cuenta como día si `permitir_numero_suelto`.
    """
    sin_franja = RE_FRANJA_FRASE.sub(" ", texto)
    if (mes_dicho(sin_franja) or RE_DIA_RELATIVO.search(sin_franja)
            or RE_FECHA_NUMERICA.search(texto_original or "")):
        return None
    resto = re.sub(r"\s+", " ", quitar_horas(sin_franja)).strip()
    m = RE_DIA_SOLO.match(resto)
    if m and (permitir_numero_suelto or re.match(r"^(?:para )?(?:el |dia )", resto)):
        valor = m.group(1)
    else:
        m = RE_DIA_EN_FRASE.search(resto)
        if not m:
            return None
        valor = m.group(1)
    dia = 1 if valor == "primero" else int(valor)
    return dia if 1 <= dia <= 31 else None


def dia_en_mes(dia, fecha_referencia, hoy=None):
    """'DD-MM-YYYY' del día `dia` en el mismo mes y año que `fecha_referencia`,
    o None si ese día no existe en ese mes o ya ha pasado."""
    hoy = hoy or date.today()
    fecha = _crear_fecha(fecha_referencia.year, fecha_referencia.month, dia)
    if fecha and fecha >= hoy:
        return fecha.strftime(FORMATO_FECHA)
    return None


def proximo_dia(dia, hoy=None):
    """'DD-MM-YYYY' de la próxima vez que llega el día `dia` (hoy incluido).

    Mismo criterio que la organización usa en PedidoPienso (REGLAS_RETO_PEDIDO_PIENSO.md):
    «día 25» = mes y año actuales; si ya ha pasado, la siguiente ocurrencia válida.
    Se salta los meses en los que ese día no existe («el 31» en noviembre -> 31 de diciembre).
    """
    hoy = hoy or date.today()
    anio, mes = hoy.year, hoy.month
    for _ in range(13):
        fecha = _crear_fecha(anio, mes, dia)
        if fecha and fecha >= hoy:
            return fecha.strftime(FORMATO_FECHA)
        mes += 1
        if mes > 12:
            anio, mes = anio + 1, 1
    return None


# ----------------------------------------------------------------------
# Tiempo relativo («en 10 minutos», «dentro de 2 horas», «en media hora»)
# ----------------------------------------------------------------------

_CANTIDADES = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15,
    "veinte": 20, "veinticinco": 25, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45,
    "cincuenta": 50, "sesenta": 60, "noventa": 90,
}
# Compuestas («treinta y cinco», «veintidós») y catalán («deu minuts», «vint-i-cinc»): antes
# «en treinta y cinco minutos» no lo calculaba el código y valía lo que sumara el LLM (F2-13).
_UNIDADES_ES = {"uno": 1, "una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
                "seis": 6, "siete": 7, "ocho": 8, "nueve": 9}
_UNIDADES_CA = {"u": 1, "un": 1, "una": 1, "dos": 2, "dues": 2, "tres": 3, "quatre": 4, "cinc": 5,
                "sis": 6, "set": 7, "vuit": 8, "nou": 9}
_CANTIDADES.update({
    "trece": 13, "catorce": 14, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
    "diecinueve": 19, "veintiun": 21, "veintiuno": 21, "veintiuna": 21, "veintidos": 22,
    "veintitres": 23, "veinticuatro": 24, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28,
    "veintinueve": 29,
    "deu": 10, "onze": 11, "dotze": 12, "tretze": 13, "catorze": 14, "quinze": 15, "setze": 16,
    "disset": 17, "divuit": 18, "dinou": 19, "vint": 20, "trenta": 30, "quaranta": 40,
    "cinquanta": 50, "seixanta": 60,
})
_CANTIDADES.update({k: v for k, v in _UNIDADES_CA.items() if k != "u"})
for _decena, _valor in (("treinta", 30), ("cuarenta", 40), ("cincuenta", 50)):
    _CANTIDADES.update({f"{_decena} y {u}": _valor + n for u, n in _UNIDADES_ES.items()})
_CANTIDADES.update({f"vint i {u}": 20 + n for u, n in _UNIDADES_CA.items()})
for _decena, _valor in (("trenta", 30), ("quaranta", 40), ("cinquanta", 50)):
    _CANTIDADES.update({f"{_decena} {u}": _valor + n for u, n in _UNIDADES_CA.items()})
_CANT =r"(\d{1,3}|" + "|".join(sorted(_CANTIDADES, key=len, reverse=True)) + r")"
# «de aquí un minuto», «de aquí a 10 minutos» (y el catalán «d'aquí a»): así lo dijo Samuel en el
# reloj el 29/11 y solo lo entendía el LLM, que no siempre lo calcula igual.
_INICIO = r"\b(?:en|dentro de|de aqui(?: a)?|d aqui(?: a)?|dintre de)\s+"
# Una duración: «media hora», «un cuarto de hora», «2 horas y media», «10 minutos» (y en
# catalán: «mitja hora», «un quart d'hora», «deu minuts», «dues hores i mitja»).
_DURACION = (
    r"(?:"
    r"(?P<media_hora>media hora|mitja hora)"
    r"|(?P<cuarto>un cuarto de hora|un quart d hora)"
    r"|(?P<tres_cuartos>tres cuartos de hora|tres quarts d hora)"
    r"|(?P<horas>" + _CANT[1:-1] + r")\s+(?:horas?|hores)"
    r"(?:\s+(?:y|i)\s+(?P<fraccion>media|cuarto|tres cuartos|mitja|quart|tres quarts))?"
    r"(?:\s+(?:y|i)\s+(?P<min_extra>" + _CANT[1:-1] + r")\s+(?:minutos?|minuts?))?"
    r"|(?P<minutos>" + _CANT[1:-1] + r")\s+(?:minutos?|minuts?)"
    r")\b"
)
RE_RELATIVO = re.compile(_INICIO + _DURACION)        # «en media hora»: desde ahora
RE_DURACION = re.compile(r"\b" + _DURACION)          # «retrasa media hora»: la duración sola
# «y media», «y cuarto», «y tres cuartos» detrás de las horas («en una hora y cuarto» = 75;
# antes daba 60 porque solo se miraba «y media»: auditoría).
_FRACCIONES = {"media": 30, "cuarto": 15, "tres cuartos": 45, "mitja": 30, "quart": 15, "tres quarts": 45}


def _cantidad(texto):
    return int(texto) if texto.isdigit() else _CANTIDADES[texto]


def minutos_relativos(texto_normalizado):
    """Minutos de «en 10 minutos», «dentro de 2 horas», «en hora y media»… o None.

    Solo expresiones relativas a ahora: «a las 10» o «mañana» no cuentan.
    """
    m = RE_RELATIVO.search(texto_normalizado)
    if not m:
        m = re.search(_INICIO + r"(?:una\s+)?hora\s+y\s+(media|cuarto|tres cuartos)\b", texto_normalizado)
        if m:
            return 60 + _FRACCIONES[m.group(1)]
        if re.search(_INICIO + r"una\s+hora\b", texto_normalizado):
            return 60
        return None
    return _minutos_de(m)


def duracion(texto_normalizado):
    """Minutos de una duración dicha en cualquier sitio («media hora», «una hora», «10
    minutos», «hora y media»), o None. Para «retrasa el de vacunar media hora»."""
    m = RE_DURACION.search(texto_normalizado)
    if m:
        return _minutos_de(m)
    m = re.search(r"\b(?:una\s+)?hora\s+y\s+(media|cuarto|tres cuartos)\b", texto_normalizado)
    if m:
        return 60 + _FRACCIONES[m.group(1)]
    return None


def _minutos_de(m):
    if m.group("media_hora"):
        return 30
    if m.group("cuarto"):
        return 15
    if m.group("tres_cuartos"):
        return 45
    if m.group("horas"):
        total = _cantidad(m.group("horas")) * 60
        if m.group("fraccion"):
            total += _FRACCIONES[m.group("fraccion")]
        if m.group("min_extra"):
            total += _cantidad(m.group("min_extra"))
        return total
    return _cantidad(m.group("minutos"))


# ----------------------------------------------------------------------
# Lo que el código lee sin el LLM (auditoría F2-13): un mismo mensaje tiene que dar el mismo
# recordatorio rellene el LLM lo que rellene.
# ----------------------------------------------------------------------

# Minutos detrás de la hora: «a las 9 y cuarto», «a las 9 menos diez», «a las 9:30», «i mitja».
# «un/una» no cuentan como minutos («a las 5 y un poco»).
_MIN_FRACCION = {"media": 30, "cuarto": 15, "tres cuartos": 45, "mitja": 30, "quart": 15, "tres quarts": 45}
_MIN_PALABRA = (r"(?:tres cuartos|tres quarts|media|mitja|cuarto|quart|\d{1,2}|"
                + "|".join(sorted((k for k in _CANTIDADES if k not in ("un", "una")), key=len, reverse=True))
                + r")")
RE_TRAS_HORA = re.compile(
    r"^\s*(?:[:h]\s*(?P<mm>\d{2})\b"
    r"|(?:y|i)\s+(?P<mas>" + _MIN_PALABRA + r")(?:\s+(?:minutos?|minuts?))?\b"
    r"|(?:menos|menys)\s+(?P<menos>" + _MIN_PALABRA + r")(?:\s+(?:minutos?|minuts?))?\b"
    r"|(?P<punto>en punto|en punt)\b"
    r"|(?P<raro>(?:y|i|menos|menys)\b|\d))"
)


def _horas_con_posicion(texto):
    """[(inicio, fin, hora)] de las horas dichas, en orden (mismos patrones que horas_dichas)."""
    encontradas = {}
    for patron in RE_HORAS_DICHAS:
        for m in patron.finditer(texto):
            valor = m.group(1)
            encontradas.setdefault(m.start(1), (m.end(1), NUMEROS[valor] if valor in NUMEROS else int(valor)))
    return [(inicio, fin, hora) for inicio, (fin, hora) in sorted(encontradas.items())]


def minutos_de_la_hora(texto, hora, desde=0):
    """Minutos que dice el usuario detrás de la hora `hora` (la primera a partir de `desde`).

    15 en «a las 9 y cuarto», -15 en «a las 9 menos cuarto», 30 en «a las 9:30», 0 si no dice
    nada detrás («a las 9», «a las 9 en punto»). None si detrás hay algo que no se entiende
    («a las 9 y pico»): entonces se usan los minutos del LLM, como antes.
    """
    for inicio, fin, valor in _horas_con_posicion(texto):
        if inicio >= desde and valor == hora:
            break
    else:
        return None
    m = RE_TRAS_HORA.match(texto[fin:])
    if not m:
        return 0
    if m.group("mm"):
        minutos = int(m.group("mm"))
        return minutos if minutos <= 59 else None
    palabra = m.group("mas") or m.group("menos")
    if palabra:
        minutos = _MIN_FRACCION.get(palabra) or _cantidad(palabra)
        if minutos > 59:
            return None
        return minutos if m.group("mas") else -minutos
    return 0 if m.group("punto") else None


# «a mediodía», «al mediodía», «a medianoche» (sin número): la hora la pone el código. Con
# preposición delante, para que «lo del mediodía» (parte del aviso) no sea una hora.
RE_HORA_SIN_NUMERO = re.compile(
    r"\b(?:a|al|para|sobre|hacia|cap a)\s+(?:la\s+|el\s+)?(mediodia|medianoche|migdia|mitjanit)\b")


def hora_sin_numero(texto):
    """'12:00' para «a mediodía», '24:00' (fin del día) para «a medianoche», o None."""
    m = RE_HORA_SIN_NUMERO.search(texto)
    if not m:
        return None
    return "12:00" if m.group(1) in ("mediodia", "migdia") else "24:00"


RE_PALABRA_DE_HORA = re.compile(
    r"\b(?:hora|horas|hores|minutos?|minuts?|mediodia|medianoche|migdia|mitjanit|en punto|en punt)\b")
# «nueve de la noche», «cinco y media» (sin «a las»). «una» no: «pon una alarma por la tarde».
RE_NUMERO_CON_FRANJA = re.compile(
    r"\b(?:" + "|".join(k for k in NUMEROS if k not in ("una", "uno")) + r")"
    r"\s+(?:de la|del|por la|y media|y cuarto|menos cuarto|en punto)\b")


def menciona_hora(texto):
    """True si el mensaje dice algo de la hora (un número, «a las nueve», «a mediodía», «en
    media hora»…). Si no dice nada («recuérdame regar mañana», «avísame en un rato»), una
    hora que traiga el LLM es inventada."""
    return bool(
        re.search(r"\d", texto)
        or horas_dichas(texto)
        or hora_suelta(texto) is not None
        or minutos_relativos(texto) is not None
        or RE_PALABRA_DE_HORA.search(texto)
        or RE_NUMERO_CON_FRANJA.search(texto)
    )


_DIAS_CA = ("dilluns", "dimarts", "dimecres", "dijous", "divendres", "dissabte", "diumenge")
RE_DIA_NOMBRADO = re.compile(
    r"\b(?P<rel>pasado manana|dema passat|passat dema|manana|dema|hoy|avui)\b"
    r"|\b(?P<sem>" + "|".join(("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
                              + _DIAS_CA) + r")\b"
    r"|\b(?P<dia>\d{1,2}|primero) de (?P<mes>" + "|".join(MESES_NUM) + r")\b"
    r"(?:\s+(?:de|del)\s+(?P<anio>\d{4}|dos mil\b))?"
)
_DIAS_REL = {"hoy": 0, "avui": 0, "manana": 1, "dema": 1, "pasado manana": 2, "dema passat": 2, "passat dema": 2}
RE_FRANJA_CA = re.compile(r"\b(?:del|aquest) mati\b|\bde la (?:tarda|nit|matinada)\b|\bdel vespre\b")


def dia_nombrado(texto, hoy):
    """El día que nombra el usuario al crear, o None.

    - ('fecha', 'DD-MM-YYYY'): «hoy», «esta tarde», «mañana», «pasado mañana», «el 1 de enero»
      (sin año: este año o, si ya ha pasado, el siguiente; puede no existir: «el 31 de abril»).
    - ('semana', 0..6): «el lunes», «el viernes que viene» (el día exacto lo comprueba quien llama).
    - None si no nombra ninguno o nombra varios del mismo tipo («para mañana, no para pasado
      mañana»): entonces manda el LLM, que ve la corrección. «Mañana lunes» o «el lunes 7 de
      diciembre»: manda la fecha.
    """
    t = RE_ESTA_FRANJA.sub(" hoy ", texto or "")
    t = RE_FRANJA_CA.sub(" ", RE_FRANJA_FRASE.sub(" ", t))   # «de la mañana» no es un día
    concretas, semanas = set(), set()
    for m in RE_DIA_NOMBRADO.finditer(t):
        if m.group("rel"):
            concretas.add((hoy + timedelta(days=_DIAS_REL[m.group("rel")])).strftime(FORMATO_FECHA))
        elif m.group("sem"):
            nombre = m.group("sem")
            semanas.add(DIAS_SEMANA.index(nombre) if nombre in DIAS_SEMANA else _DIAS_CA.index(nombre))
        else:
            if m.group("anio") and not m.group("anio").isdigit():
                return None  # «de dos mil veintiocho»: el año en palabras lo entiende el LLM
            dia = 1 if m.group("dia") == "primero" else int(m.group("dia"))
            mes = MESES_NUM[m.group("mes")]
            if m.group("anio"):
                anio = int(m.group("anio"))
            else:
                anio = hoy.year
                fecha = _crear_fecha(anio, mes, dia)
                if fecha is None or fecha < hoy:
                    anio += 1
            concretas.add(f"{dia:02d}-{mes:02d}-{anio}")
    if len(concretas) > 1 or len(semanas) > 1:
        return None
    if concretas:
        return "fecha", concretas.pop()
    if semanas:
        return "semana", semanas.pop()
    return None


# «dar de comer a las 2 vacas a las 5»: «a las 2 vacas» cuenta vacas, no es una hora. Solo se
# quita si queda otra hora (con una sola, más vale preguntar).
RE_CANTIDAD_NO_HORA = re.compile(
    r"\b(?:a|de|para)\s+las?\s+" + _NUM + r"\s+(?!horas?\b|minutos?\b|menos\b|noches?\b|tardes?\b)[a-zñ]+s\b")


def quitar_cantidades(texto):
    """El texto sin «a las 2 vacas» si, quitándolo, sigue habiendo una hora."""
    if len(horas_dichas(texto)) < 2:
        return texto
    limpio = re.sub(r"\s+", " ", RE_CANTIDAD_NO_HORA.sub(" ", texto)).strip()
    return limpio if horas_dichas(limpio) else texto


# ----------------------------------------------------------------------
# Mover uno que ya existe («retrasa media hora», «pásalo a las 10 y media»)
# ----------------------------------------------------------------------

RE_RETRASAR = re.compile(r"\b(?:retrasa\w*|atrasa\w*|pospon\w*|aplaza\w*|demora\w*|mas tarde|despues)\b")
RE_ADELANTAR = re.compile(r"\b(?:adelanta\w*|antes)\b")
# «a las 10», «a las 10:30», «a las 10 y media», «a las 9 menos cuarto», «de las 9».
RE_HORA_MIN = re.compile(
    r"\b(?:a|para|sobre|hacia|de)\s+las?\s+" + _NUM
    + r"(?:\s*[:h]\s*(\d{2})|\s+y\s+(media|cuarto|\d{1,2})(?:\s+minutos?)?|\s+menos\s+(cuarto|\d{1,2}))?\b"
)
RE_HORA_DIGITOS = re.compile(r"\b(\d{1,2})[:h](\d{2})\b")


def desplazamiento(texto_normalizado):
    """Minutos que se mueve uno que ya existe: + al retrasar («retrasa media hora», «una hora
    más tarde»), - al adelantar («adelántalo 10 minutos», «media hora antes»). None si no hay."""
    minutos = duracion(texto_normalizado)
    if minutos is None:
        return None
    if RE_ADELANTAR.search(texto_normalizado):
        return -minutos
    if RE_RETRASAR.search(texto_normalizado):
        return minutos
    return None


def hora_con_minutos(texto_normalizado):
    """(hora, minuto, posición) de la ÚLTIMA hora dicha («pasa el de las 9 a las 10 y media»
    -> (10, 30, …)), o None. La posición sirve para buscar su franja detrás."""
    encontradas = []
    for m in RE_HORA_MIN.finditer(texto_normalizado):
        valor = m.group(1)
        hora = NUMEROS[valor] if valor in NUMEROS else int(valor)
        minuto = 0
        if m.group(2):
            minuto = int(m.group(2))
        elif m.group(3):
            minuto = {"media": 30, "cuarto": 15}.get(m.group(3)) or int(m.group(3))
        elif m.group(4):
            hora -= 1
            minuto = 60 - ({"cuarto": 15}.get(m.group(4)) or int(m.group(4)))
        encontradas.append((m.start(), hora % 24 if hora != 24 else 24, minuto))
    for m in RE_HORA_DIGITOS.finditer(texto_normalizado):
        encontradas.append((m.start(), int(m.group(1)), int(m.group(2))))
    validas = [(pos, h, mi) for pos, h, mi in encontradas if 0 <= h <= 24 and 0 <= mi <= 59]
    if not validas:
        return None
    pos, hora, minuto = max(validas)
    return hora, minuto, pos


def hora_mas_cercana(hora, minuto, referencia):
    """«a las 10» sin mañana/tarde al mover uno que estaba a `referencia` (time): de las dos
    (10:00 y 22:00), la más cercana. Si están igual de cerca, la de la misma mitad del día."""
    ref = referencia.hour * 60 + referencia.minute
    candidatos = [time(hora % 12, minuto), time(hora % 12 + 12, minuto)]
    candidatos.sort(key=lambda t: (abs(t.hour * 60 + t.minute - ref),
                                   (t.hour >= 12) != (referencia.hour >= 12)))
    return candidatos[0]


RE_DIA_EXPLICITO = re.compile(
    r"\b(?:manana|pasado manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
)


def dia_explicito(texto_normalizado, texto_original=""):
    """True si el usuario nombra un día concreto: «mañana», «el viernes», «el 5 de
    diciembre», «20/08», «el día 12». «De la mañana» / «por la mañana» no cuentan."""
    sin_franja = RE_FRANJA_FRASE.sub(" ", texto_normalizado)
    return bool(
        RE_DIA_EXPLICITO.search(sin_franja)
        or mes_dicho(sin_franja)
        or RE_FECHA_NUMERICA.search(texto_original or "")
        or dia_sin_mes(texto_normalizado, texto_original)
    )


DIAS_SEMANA = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
RE_DIA_SEMANA = re.compile(r"\b(" + "|".join(DIAS_SEMANA) + r")\b")
RE_ESTA_FRANJA = re.compile(r"\besta (?:manana|tarde|noche)\b")
RE_DIA_DE_MES = re.compile(r"\b" + _DIA + r" de (?:" + "|".join(MESES_NUM) + r")\b")


def dia_consultado(texto_normalizado, hoy=None):
    """date del día por el que pregunta el usuario («¿qué tengo mañana?»), o None.

    Entiende: hoy, esta mañana/tarde/noche, mañana, pasado mañana, un día de la semana
    (el próximo, hoy incluido), «el 5 de diciembre» (si ya pasó, el año que viene) y
    «el día 5» (el próximo día 5, mismo criterio que al crear).
    """
    hoy = hoy or date.today()
    texto = texto_normalizado or ""
    if RE_ESTA_FRANJA.search(texto):
        return hoy
    texto = RE_FRANJA_FRASE.sub(" ", texto)          # «mañana por la mañana» = mañana
    if re.search(r"\bpasado manana\b", texto):
        return hoy + timedelta(days=2)
    if re.search(r"\bmanana\b", texto):
        return hoy + timedelta(days=1)
    if re.search(r"\bhoy\b", texto):
        return hoy
    m = RE_DIA_SEMANA.search(texto)
    if m:
        return hoy + timedelta(days=(DIAS_SEMANA.index(m.group(1)) - hoy.weekday()) % 7)
    mes = mes_dicho(texto, hoy)
    if mes:
        m = RE_DIA_DE_MES.search(texto) or RE_DIA_EN_FRASE.search(texto)
        if not m:
            return None
        dia = 1 if m.group(1) == "primero" else int(m.group(1))
        fecha = _crear_fecha(hoy.year, mes, dia)
        if fecha and fecha < hoy:
            fecha = _crear_fecha(hoy.year + 1, mes, dia)
        return fecha
    dia = dia_sin_mes(texto)
    proxima = proximo_dia(dia, hoy) if dia else None
    return datetime.strptime(proxima, FORMATO_FECHA).date() if proxima else None


RE_FIN_DE_SEMANA = re.compile(r"\b(?:fin de semana|finde)\b")
RE_SEMANA_QUE_VIENE = re.compile(r"\b(?:semana que viene|proxima semana|semana proxima|siguiente semana)\b")
RE_ESTA_SEMANA = re.compile(r"\besta semana\b")


def rango_consultado(texto_normalizado, hoy=None):
    """(desde, hasta, nombre) si pregunta por varios días, o None (límite 6 del log de Eric).

    «esta semana»: de hoy al domingo. «el fin de semana»: el sábado y el domingo que vienen
    (si hoy es sábado o domingo, este). «la semana que viene»: de lunes a domingo.
    """
    hoy = hoy or date.today()
    texto = texto_normalizado or ""
    if RE_FIN_DE_SEMANA.search(texto):
        if hoy.weekday() == 6:  # domingo: solo queda hoy
            return hoy, hoy, "el fin de semana"
        sabado = hoy + timedelta(days=5 - hoy.weekday())
        return sabado, sabado + timedelta(days=1), "el fin de semana"
    if RE_SEMANA_QUE_VIENE.search(texto):
        lunes = hoy + timedelta(days=7 - hoy.weekday())
        return lunes, lunes + timedelta(days=6), "la semana que viene"
    if RE_ESTA_SEMANA.search(texto):
        return hoy, hoy + timedelta(days=6 - hoy.weekday()), "esta semana"
    return None


def sumar_minutos(ahora, minutos):
    """`ahora` + `minutos`, a minuto exacto y siempre en el futuro.
    (A las 15:48:30, «en 10 minutos» -> 15:58; «en 1 minuto» -> 15:49 y no 15:48.)"""
    instante = (ahora + timedelta(minutes=minutos)).replace(second=0, microsecond=0)
    if instante <= ahora:
        instante += timedelta(minutes=1)
    return instante


def hora_inexistente(instante):
    """True si `instante` (hora de España, Europe/Madrid) no existe: el último domingo de marzo
    los relojes pasan de las 2:00 a las 3:00 (regla de la UE). Sin tzdata: se calcula el día."""
    if instante.month != 3 or instante.hour != 2:
        return False
    ultimo = date(instante.year, 3, 31)
    domingo = ultimo - timedelta(days=(ultimo.weekday() + 1) % 7)
    return instante.date() == domingo


def combinar(fecha, hora):
    return datetime.combine(fecha, hora)


def a_scheduled_at(instante):
    return instante.strftime(FORMATO_BRAIN)


def fecha_legible(instante):
    return instante.strftime("%d/%m/%Y")


def hora_legible(instante):
    return instante.strftime(FORMATO_HORA)
