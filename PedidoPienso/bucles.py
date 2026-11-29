"""Bucles: el agente iba a contestar lo mismo que en el mensaje anterior (F2-13).

Registro de Luca, 29/11 01:41-01:42: «¿Qué recordatorio quieres retrasar?» → «El de regar.» →
«¿Qué recordatorio quieres retrasar?» otra vez. El granjero no sabe qué decir para avanzar y el
reloj parece no oírle. Si la respuesta va a ser idéntica a la anterior, se le añade qué se
espera, con un ejemplo, y que para terminar diga «salir». Solo cambia el texto: ni el estado, ni
el pedido o el recordatorio, y nada se crea ni se cancela por esto.

Los avisos que ya existen cuando se repite algo («Esa regla no me la puedo saltar.», «Aún no
está creado.», «No te he entendido.») cambian el texto, así que la primera repetición sigue
siendo la suya; si aun así vuelve a salir igual, entonces se orienta.

Lo usan los dos agentes (por eso está en PedidoPienso/, como ruido_voz.py).
"""

import re
import unicodedata

FIN = "Para terminar, di salir."


def _plano(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texto).strip()


def _pregunta(plano):
    """La última pregunta del texto («¿...?»), que es lo que se espera que conteste."""
    preguntas = re.findall(r"¿[^¿?]*\?", plano)
    return preguntas[-1] if preguntas else plano


def _por_palabras(reglas, q, plano):
    """La pista de la primera regla que encaja en la pregunta; si la pregunta no dice nada
    («¿Cuál es?»), en el resto del texto («No encuentro el pienso "FC 31". ¿Cuál es?»)."""
    for zona in (q, plano):
        for patron, pista in reglas:
            if re.search(patron, zona):
                return pista(zona) if callable(pista) else pista
    return None


_REGLAS_PIENSO = (
    (r"cambi", 'Dime qué cambio, por ejemplo "pon 6000 kilos" o "en el silo 2".'),
    (r"kilos", lambda z: 'Dime los kilos y el silo, por ejemplo "5000 kilos en el silo 1".'
     if "silo" in z else 'Dime los kilos, por ejemplo "5000 kilos".'),
    (r"silo", 'Dime el silo, por ejemplo "el silo 1".'),
    (r"granja", 'Dime la granja, por ejemplo "granja 1" o "Los Almendros".'),
    (r"pienso", 'Dime el pienso, por ejemplo "CC-21".'),
    (r"\bdia\b|fecha", 'Dime el día de entrega, por ejemplo "el lunes".'),
)


def pista_pienso(plano):
    """Qué decir para avanzar en PedidoPienso, según lo que se le pregunta."""
    q = _pregunta(plano)
    if "no puedo consultar" in plano or "no he podido comprobar" in plano:
        return "Prueba otra vez en un momento."
    if "lo dejo" in q:
        return 'Di "sí" para dejarlo o "no" para seguir con el pedido.'
    if "lo intento otra vez" in q:
        return 'Di "sí" para intentarlo otra vez.'
    if "confirmo" in q or "creo lo que falta" in q:
        return 'Di "sí" para crearlo, o dime qué cambio, por ejemplo "en el silo 2".'
    if "lote" in q:
        lote = re.search(r"\b(\d{2,3})\b", plano[plano.find("lote"):])
        return f'Dime el lote, por ejemplo "el {lote.group(1) if lote else "03"}".'
    if re.match(r"¿que (?:pienso|granja|silo)\s*:", q):  # candidatos: «¿Qué pienso: CC-21 - …?»
        return 'Di "sí" si es ese, o dime cuál es.' if " o " not in q else "Dime cuál de esos."
    return (_por_palabras(_REGLAS_PIENSO, q, plano)
            or 'Dime el pedido, por ejemplo "5000 kilos de CC-21 en el silo 1 de la granja 1".')


_REGLAS_RECORDATORIOS = (
    (r"\bhora\b", 'Dime la hora, por ejemplo "a las 9 de la mañana".'),
    (r"\b(?:dia|fecha)\b", 'Dime el día, por ejemplo "mañana" o "el 5 de diciembre".'),
    (r"retras|mover|muev|pasa|cambi|adelant|aplaz|pospon",
     'Dímelo entero, por ejemplo "retrasa el de regar media hora".'),
    (r"cancel", 'Dímelo entero, por ejemplo "cancela el de regar".'),
)


def pista_recordatorios(plano):
    """Qué decir para avanzar en Recordatorios, según lo que se le pregunta."""
    q = _pregunta(plano)
    if "no puedo consultar" in plano:
        return "Prueba otra vez en un momento."
    if "lo dejo" in q:
        return 'Di "sí" para dejarlo o "no" para seguir con el recordatorio.'
    if "lo intento otra vez" in q:
        return 'Di "sí" para intentarlo otra vez.'
    if "mediodia o de la noche" in q:
        return 'Di "del mediodía" o "de la noche".'
    if "de la manana o de la tarde" in q:
        return 'Di "de la mañana" o "de la tarde".'
    if re.search(r"cual (?:cancelo|muevo|cambio)|no encuentro (?:el recordatorio|ese)", plano):
        numero = re.search(r"#(\d+)", plano)
        ejemplo = f'"el {numero.group(1)}", ' if numero else ""
        return f'Dime el número, por ejemplo {ejemplo}o "ninguno".'
    if re.search(r"lo creo|creo otro|^¿(?:muevo|cambio|cancelo)\b", q):
        return 'Di "sí" o "no".'
    return (_por_palabras(_REGLAS_RECORDATORIOS, q, plano)
            or 'Dime, por ejemplo, "recuérdame regar mañana a las 9".')


def orientar(texto, voz, texto_anterior, pista):
    """None si la respuesta no repite la anterior. Si la repite, (texto, voz) con la pista.

    También cuenta como repetida si la anterior ya era esta misma con la pista: así la tercera
    vez sigue orientando y no vuelve a la pregunta pelada."""
    texto = str(texto or "").strip()
    plano = _plano(texto)
    if not plano or not texto_anterior:
        return None
    ayuda = pista(plano)
    fin = "" if "salir" in plano else " " + FIN
    nuevo = f"{texto}\n{ayuda}{fin}"
    if _plano(texto_anterior) not in (plano, _plano(nuevo)):
        return None
    voz = str(voz or texto).strip()
    return nuevo, f"{voz} {ayuda.replace(chr(34), '')}{fin}"
