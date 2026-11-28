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


def ordenar(reminders):
    """Por fecha, el más próximo primero (los que no tienen fecha, al final)."""
    return sorted(reminders, key=lambda r: instante(r) or datetime.max)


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


def palabras_clave(texto_normalizado):
    """Palabras con las que buscar el recordatorio («cancela el de regar» -> {'regar'})."""
    texto = fechas.quitar_horas(texto_normalizado)
    return {p for p in re.findall(r"[a-zñ]+", texto) if p not in _VACIAS and len(p) >= 3}


def buscar_por_texto(reminders, texto_normalizado):
    """Recordatorios cuyo texto contiene alguna palabra clave del mensaje.
    «la alarma» encaja con los recordatorios sin texto."""
    claves = palabras_clave(texto_normalizado)
    if not claves:
        return []
    encontrados = []
    for r in reminders:
        texto_r = fechas.quitar_acentos(r.get("text") or "")
        palabras_r = set(re.findall(r"[a-zñ]+", texto_r))
        if not texto_r and claves & {"alarma", "alarmas"}:
            encontrados.append(r)
        elif claves & palabras_r or any(c in texto_r for c in claves if len(c) >= 5):
            encontrados.append(r)
    return encontrados
