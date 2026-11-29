"""Helpers puros para listar y cancelar recordatorios (sin Brain ni LLM).

Trabajan con los diccionarios que devuelve `list_reminders`:
{"reminder_id": "12", "text": "regar", "scheduled_at": "2026-11-29T09:00:00", "status": "pending", ...}
"""

import re
from datetime import datetime

from Recordatorios import fechas

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

# Palabras que no sirven para identificar un recordatorio por su texto.
_VACIAS = {
    "cancela", "cancelar", "cancelalo", "cancelala", "anula", "anular", "anulalo", "borra",
    "borrar", "borralo", "quita", "quitar", "quitalo", "elimina", "eliminar", "eliminalo",
    "el", "la", "los", "las", "lo", "de", "del", "que", "mi", "mis", "un", "una", "por",
    "favor", "recordatorio", "recordatorios", "aviso", "quiero", "puedes", "me", "para",
    "con", "y", "a", "al", "en", "ese", "esa", "este", "esta",
}
# Al mover, tampoco sirven los verbos de mover ni las palabras de cuándo («pasa el de regar a
# mañana» busca «regar», no «pasa» ni «mañana»).
VACIAS_MOVER = {
    "pasa", "pasalo", "pasala", "mueve", "muevelo", "muevela", "cambia", "cambialo", "cambiala",
    "retrasa", "retrasalo", "retrasala", "atrasa", "atrasalo", "atrasala", "pospon", "posponlo",
    "posponla", "aplaza", "aplazalo", "aplazala", "adelanta", "adelantalo", "adelantala",
    "hora", "horas", "minuto", "minutos", "media", "cuarto", "cuartos", "mas", "tarde", "antes",
    "despues", "dentro", "hoy", "manana", "pasado", "noche", "mediodia", "madrugada", "dia",
    "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo", "semana",
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
    "octubre", "noviembre", "diciembre", "del", "las",
}
# «cancela el recordatorio 12», «el número 12», «#12», «id 12».
RE_ID = re.compile(r"(?:recordatorio|numero|num|id|#)\s*(\d+)\b")


def instante(reminder):
    """datetime de `scheduled_at` (ISO o 'YYYY-MM-DD HH:MM'), o None."""
    valor = str(reminder.get("scheduled_at") or "").strip().replace("T", " ")
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(valor[:19] if formato.endswith("%S") else valor[:16], formato)
        except ValueError:
            continue
    return None


def _numero(reminder):
    valor = str(reminder.get("reminder_id") or "").strip()
    return int(valor) if valor.isdigit() else float("inf")


def ordenar(reminders):
    """Por fecha, el más próximo primero (los que no tienen fecha, al final). Dos a la misma
    hora, por número (límite 7 del log de Eric)."""
    return sorted(reminders, key=lambda r: (instante(r) or datetime.max, _numero(r)))


def etiqueta(reminder):
    texto = str(reminder.get("text") or "").strip()
    return texto or "alarma"


def describir_corto(reminder):
    """'#12 regar 29/11 09:00' (pantalla del reloj, comillas rectas nunca « »)."""
    cuando = instante(reminder)
    fecha = cuando.strftime("%d/%m %H:%M") if cuando else str(reminder.get("scheduled_at") or "")
    return f"#{reminder.get('reminder_id')} {etiqueta(reminder)} {fecha}".strip()


def hora_corta(cuando):
    """'9' o '18:30' (para la voz)."""
    return f"{cuando.hour}" if cuando.minute == 0 else f"{cuando.hour}:{cuando.minute:02d}"


def cuando_hablado(cuando, hoy):
    """'mañana a las 9', 'hoy a las 18:30', 'el 5 de enero a las 9'."""
    hora = hora_corta(cuando)
    dias = (cuando.date() - hoy).days
    if dias == 0:
        dia = "hoy"
    elif dias == 1:
        dia = "mañana"
    else:
        dia = f"el {cuando.day} de {MESES[cuando.month - 1]}"
    return f"{dia} a las {hora}"


def texto_lista(reminders, ahora):
    """(pantalla, voz) para la lista de pendientes."""
    reminders = ordenar(reminders)
    if not reminders:
        texto = "No tienes recordatorios pendientes."
        return texto, texto
    n = len(reminders)
    cabecera = "1 pendiente" if n == 1 else f"{n} pendientes"
    pantalla = f"{cabecera}:\n" + "\n".join(describir_corto(r) for r in reminders)
    primero = reminders[0]
    cuando = instante(primero)
    proximo = f"{etiqueta(primero)} {cuando_hablado(cuando, ahora.date())}" if cuando else etiqueta(primero)
    voz = f"Tienes 1: {proximo}." if n == 1 else f"Tienes {n}. El próximo, {proximo}."
    return pantalla, voz


DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def nombre_dia(dia, hoy):
    """('Mañana', 'mañana') o ('El viernes 4/12', 'el viernes 4 de diciembre')."""
    dias = (dia - hoy).days
    if dias == 0:
        return "Hoy", "hoy"
    if dias == 1:
        return "Mañana", "mañana"
    if dias == 2:
        return "Pasado mañana", "pasado mañana"
    semana = DIAS_SEMANA[dia.weekday()]
    return f"El {semana} {dia.day}/{dia.month}", f"el {semana} {dia.day} de {MESES[dia.month - 1]}"


def texto_rango(reminders, desde, hasta, nombre, hoy):
    """(pantalla, voz) con los pendientes de varios días («esta semana», «el fin de semana»)."""
    dentro = [r for r in ordenar(reminders) if instante(r) and desde <= instante(r).date() <= hasta]
    titulo = nombre[0].upper() + nombre[1:]
    if not dentro:
        return f"{titulo} no tienes recordatorios.", f"{titulo} no tienes nada."
    pantalla = f"{titulo}: {len(dentro)}\n" + "\n".join(describir_corto(r) for r in dentro)
    proximo = f"{etiqueta(dentro[0])} {cuando_hablado(instante(dentro[0]), hoy)}"
    if len(dentro) == 1:
        return pantalla, f"{titulo} tienes 1: {proximo}."
    return pantalla, f"{titulo} tienes {len(dentro)}. El primero, {proximo}."


def texto_dia(reminders, dia, hoy):
    """(pantalla, voz) con los pendientes de un día concreto («¿qué tengo mañana?»)."""
    del_dia = [r for r in ordenar(reminders) if instante(r) and instante(r).date() == dia]
    pantalla_dia, voz_dia = nombre_dia(dia, hoy)
    if not del_dia:
        return f"{pantalla_dia} no tienes recordatorios.", f"{voz_dia.capitalize()} no tienes nada."
    lineas = [f"#{r.get('reminder_id')} {etiqueta(r)} {instante(r).strftime('%H:%M')}" for r in del_dia]
    pantalla = f"{pantalla_dia}: {len(del_dia)}\n" + "\n".join(lineas)
    hablados = [f"{etiqueta(r)} a las {hora_corta(instante(r))}" for r in del_dia]
    if len(hablados) == 1:
        voz = f"{voz_dia.capitalize()} tienes {hablados[0]}."
    elif len(hablados) <= 3:
        voz = f"{voz_dia.capitalize()} tienes {', '.join(hablados[:-1])} y {hablados[-1]}."
    else:
        voz = f"{voz_dia.capitalize()} tienes {len(hablados)}. El primero, {hablados[0]}."
    return pantalla, voz


def describir_cambio(datos, cuando):
    """(pantalla, voz) de la pregunta para cambiar el tono o el texto de uno ya creado."""
    """'¿Cambio "regar" a tono2?' / '¿Cambio "regar" por "regar el huerto"?'"""
    pantalla = f'¿Cambio "{datos["texto"]}"' if datos.get("texto") else "¿Cambio la alarma"
    voz = f'¿Cambio {datos["texto"]}' if datos.get("texto") else "¿Cambio la alarma"
    if datos.get("nuevo_texto"):
        pantalla += f' por "{datos["nuevo_texto"]}"'
        voz += f' por {datos["nuevo_texto"]}'
    if datos.get("nuevo_tono"):
        union = ", con" if datos.get("nuevo_texto") else " a"
        pantalla += f"{union} {datos['nuevo_tono']}"
        numero = datos["nuevo_tono"].replace("tono", "")
        voz += f", con el tono {numero}" if datos.get("nuevo_texto") else f" al tono {numero}"
    return f"{pantalla}?\n{cuando:%d/%m/%Y} {cuando:%H:%M}", f"{voz}?"


def describir_movimiento(texto, antes, despues, hoy):
    """(pantalla, voz) de la pregunta para mover uno: '¿Muevo "regar" de las 09:00 a las
    10:00?' (mismo día) o '¿Muevo "regar" del 29/11 09:00 al 30/11 10:00?'."""
    pantalla_que = f'"{texto}"' if texto else "la alarma"
    voz_que = texto or "la alarma"
    if antes.date() == despues.date():
        pantalla = (f"¿Muevo {pantalla_que} de las {antes:%H:%M} a las {despues:%H:%M}?\n"
                    f"{despues:%d/%m/%Y}")
        voz = f"¿Muevo {voz_que} de las {hora_corta(antes)} a las {hora_corta(despues)}?"
    else:
        pantalla = f"¿Muevo {pantalla_que} del {antes:%d/%m %H:%M} al {despues:%d/%m %H:%M}?"
        hablado = cuando_hablado(despues, hoy)
        hablado = "al " + hablado[3:] if hablado.startswith("el ") else "a " + hablado
        voz = f"¿Muevo {voz_que} {hablado}?"
    return pantalla, voz


def _texto_comparable(texto):
    """'Regar!' y 'regar' son el mismo recordatorio; '' es una alarma sin texto."""
    return " ".join(re.findall(r"[a-zñ0-9]+", fechas.quitar_acentos(texto or "")))


def coincidencias(reminders, cuando, texto):
    """Pendientes que se parecen al recordatorio que se va a crear.

    Devuelve (duplicados, choques):
    - duplicados: mismo texto el mismo día (el error típico por voz: pedirlo dos veces).
    - choques: otro recordatorio, con otro texto, a la misma hora exacta.
    """
    nuevo = _texto_comparable(texto)
    duplicados, choques = [], []
    for r in ordenar(reminders):
        otro = instante(r)
        if not otro:
            continue
        mismo_texto = _texto_comparable(r.get("text")) == nuevo
        if mismo_texto and otro.date() == cuando.date():
            duplicados.append(r)
        elif not mismo_texto and otro.replace(second=0) == cuando.replace(second=0):
            choques.append(r)
    return duplicados, choques


def id_en_texto(texto_normalizado):
    """Número de recordatorio dicho por el usuario («cancela el recordatorio 12»), o None."""
    m = RE_ID.search(texto_normalizado)
    return m.group(1) if m else None


# Números de recordatorio en la respuesta a «¿Cancelo el #12?» (F2-03): «el 13», «la 13»,
# «número 13», «el recordatorio 13», «la alarma 13». No cuentan las horas («el de las 9», «a la
# 1», «de la 1») ni los días («el 29 de noviembre», «el del 29»).
RE_NUMERO_DICHO = re.compile(
    r"(?:\b(?:numero|num|recordatorio|alarma|aviso|id)\s+(?:numero\s+)?"
    r"|(?<!\bde )(?<!\ba )(?<!para )(?<!sobre )(?<!hasta )\b(?:el|la)\s+(?:numero\s+)?)"
    r"(\d{1,4})\b"
    r"(?!\s*(?::|h\b|horas?\b|de (?:" + "|".join(MESES) + r")\b))"
)
# Un número dicho en palabras («cancela el trece»): este código no lo traduce, pero indica que
# el usuario sí ha dicho un número (y entonces vale el que haya entendido el LLM).
RE_NUMERO_EN_PALABRAS = re.compile(
    r"\b(?:uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|"
    r"quince|dieci\w+|veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|"
    r"noventa|cien|ciento|\w+cientos|\w+cientas)\b"
)


def numeros_dichos(texto_normalizado):
    """Números de recordatorio dichos con cifras, en orden («vale, cancela el 13» -> ['13'])."""
    return [str(int(m.group(1))) for m in RE_NUMERO_DICHO.finditer(texto_normalizado)]


def dice_numero_en_palabras(texto_normalizado):
    """True si dice un número en palabras que no es una hora («el trece»; no «a las nueve»)."""
    return bool(RE_NUMERO_EN_PALABRAS.search(fechas.quitar_horas(texto_normalizado)))


def palabras_clave(texto_normalizado, vacias_extra=()):
    """Palabras con las que buscar el recordatorio («cancela el de regar» -> {'regar'})."""
    texto = fechas.quitar_horas(texto_normalizado)
    return {p for p in re.findall(r"[a-zñ]+", texto)
            if p not in _VACIAS and p not in vacias_extra and len(p) >= 3}


_HORAS_LETRA = {"una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
                "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12}
RE_HORA_ORIGEN = re.compile(
    r"\b(?:el|la|lo) de (?:la|las) (\d{1,2}|" + "|".join(_HORAS_LETRA) + r")"
    r"(?::(\d{2})| y (media|cuarto))?\b"
)


def buscar_por_hora(reminders, texto_normalizado):
    """«Pasa el de las 9 a las 10»: (los que suenan a las 9, la frase sin «el de las 9»).

    Si la frase no dice «el de las N», devuelve (None, frase). Las 9 valen para las 9:00 y
    las 21:00: si hay de los dos, se pregunta cuál (límite 3 del log de Eric).
    """
    texto = texto_normalizado or ""
    m = RE_HORA_ORIGEN.search(texto)
    if not m:
        return None, texto
    hora = _HORAS_LETRA.get(m.group(1)) or int(m.group(1))
    minuto = int(m.group(2)) if m.group(2) else {"media": 30, "cuarto": 15}.get(m.group(3), 0)
    encontrados = [r for r in reminders if instante(r) and instante(r).hour % 12 == hora % 12
                   and instante(r).minute == minuto]
    return encontrados, re.sub(r"\s+", " ", texto[:m.start()] + " " + texto[m.end():]).strip()


def buscar_por_texto(reminders, texto_normalizado, vacias_extra=()):
    """Recordatorios cuyo texto contiene alguna palabra clave del mensaje.
    «la alarma» encaja con los recordatorios sin texto."""
    claves = palabras_clave(texto_normalizado, vacias_extra)
    if not claves:
        return []
    encontrados = []
    for r in reminders:
        texto_r = fechas.quitar_acentos(r.get("text") or "")
        palabras_r = set(re.findall(r"[a-zñ]+", texto_r))
        if not texto_r and claves & {"alarma", "alarmas"}:
            encontrados.append((r, 1))
        else:
            puntos = sum(1 for c in claves if c in palabras_r or (len(c) >= 5 and c in texto_r))
            if puntos:
                encontrados.append((r, puntos))
    # F2-13: «borra el de regar el huerto» con «regar» y «regar huerto» pendientes: vale el que
    # encaja con más palabras (antes se preguntaba entre los dos). Con empate, todos.
    mejor = max((p for _, p in encontrados), default=0)
    return [r for r, p in encontrados if p == mejor]
