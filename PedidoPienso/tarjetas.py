"""Tarjetas del reloj: una etiqueta al principio de `reply` que el reloj pinta como tarjeta.

Sale de la investigación UX del reloj para granjeros (docs/DECISIONS.md, «Tarjetas del reloj»):

    [INFO]      qué toca, consultas            -> tarjeta azul
    [ELIGE]     varias opciones numeradas      -> tarjeta amarilla
    [CONFIRMA]  resumen antes de crear         -> tarjeta amarilla, "BORRADOR"
    [OK]        creado o cancelado             -> tarjeta verde
    [ERROR]     rechazo con motivo y propuesta -> tarjeta roja
    [SIGO]      todo lo demás: preguntas, saludos -> página verde clara, tranquila

Toda respuesta de nuestros agentes lleva etiqueta: lo que no tiene otra sale con [SIGO]
(build_result de cada agente). Así el reloj sabe que una respuesta SIN etiqueta es de Brain
charlando (no ha elegido agente) y enseña cómo pedir una tarea
(docs/decisiones/2026-11-29-respuestas-siempre-con-etiqueta.md).

Reglas:
- La etiqueta va SOLO en `reply` (pantalla). Nunca en `voice_reply`: el reloj la leería.
- Tampoco se guarda en `Message_text` del estado: el LLM no la ve y no la copia.
- Si el reloj no conoce la etiqueta, la enseña como texto: no se rompe nada.

Lo usan los dos agentes (Recordatorios lo importa de aquí).
"""

import re

INFO = "INFO"
ELIGE = "ELIGE"
CONFIRMA = "CONFIRMA"
OK = "OK"
ERROR = "ERROR"
SIGO = "SIGO"  # «te pregunto / sigo contigo»: la que lleva lo que no tiene otra

TARJETAS = (INFO, ELIGE, CONFIRMA, OK, ERROR, SIGO)

_RE_ETIQUETA = re.compile(r"^\s*\[(" + "|".join(TARJETAS) + r")\]\s*", re.IGNORECASE)


def quitar(texto):
    """Quita una etiqueta del principio del texto (por si el LLM la copió)."""
    return _RE_ETIQUETA.sub("", texto or "", count=1)


def poner(texto, tarjeta):
    """'[CONFIRMA] texto'. Sin tarjeta o sin texto, el texto tal cual (sin etiqueta)."""
    limpio = quitar(texto).strip()
    if not tarjeta or tarjeta not in TARJETAS or not limpio:
        return limpio
    return f"[{tarjeta}] {limpio}"


def de_texto(texto):
    """Etiqueta con la que empieza el texto, o None."""
    encontrada = _RE_ETIQUETA.match(texto or "")
    return encontrada.group(1).upper() if encontrada else None
