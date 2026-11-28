"""Helpers puros de fecha, hora y tono para el agente Recordatorios.

No llaman a Brain ni al LLM: se pueden probar con tests unitarios.
Todas las funciones de parseo devuelven None si el dato no es válido.
"""

import re
import unicodedata
from datetime import date, datetime, time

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


def combinar(fecha, hora):
    return datetime.combine(fecha, hora)


def a_scheduled_at(instante):
    return instante.strftime(FORMATO_BRAIN)


def fecha_legible(instante):
    return instante.strftime("%d/%m/%Y")


def hora_legible(instante):
    return instante.strftime(FORMATO_HORA)
