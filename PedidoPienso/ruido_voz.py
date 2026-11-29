"""Frases que la transcripción de voz se inventa con ruido o silencio, y el «gracias» suelto.

Pruebas por voz del 29/11 (docs/PRUEBAS_RELOJ.md):
- R09: «salir» llegó como «Subtítulos por la comunidad de Amara.org». Es una frase típica que
  el modelo de transcripción escribe cuando el audio es ruido, silencio o muy corto.
- P15: «pues sal» llegó como «Muchas gracias».

Estas frases no son del granjero, así que no deben cambiar nada: se repite lo último que dijo
el reloj. Lo usan los dos agentes (por eso está en PedidoPienso/, como tarjetas.py).
"""

import re
import unicodedata

# Frases de subtítulos y de vídeos que la transcripción se inventa. Basta con que aparezcan:
# nadie le dice eso a un reloj de granja.
_INVENTADAS = re.compile(
    r"amara\s*\.?\s*org"
    r"|subtitul\w* (?:realizad\w* |hech\w* )?(?:por|de) la comunidad"
    r"|gracias por (?:ver|mirar|su atencion)"
    r"|suscribe\w*|suscriban\w*|dale (?:a )?like"
    r"|(?:nos vemos|hasta) en el (?:proximo|siguiente) (?:video|capitulo)"
)
# «Gracias» y nada más. No es «sí» (issue #41) ni salir: se contesta y se sigue igual.
# También en catalán («gràcies», «moltes gràcies»: F2-13).
_GRACIAS = re.compile(r"^(?:(?:pues|vale|ok|bueno|ah) )?(?:(?:muchas |mil |muchisimas )?gracias(?: a ti)?"
                      r"|(?:moltes )?gracies|merci)$")


def _normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^\w.\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip(" .")


def _frases_repetidas(texto):
    """Ruido que no es de subtítulos (reloj, 29/11 a las 03:39): «Residentes de Monsalud. Camila
    Reyes Wanted. Residentes de Vildanar. Valdivianes. … Camila Reyes Wanted. Valdivianes.».
    La transcripción, con ruido, repite frases sin sentido. Cuenta como ruido si hay 5 frases o
    más, sin números, y alguna de 10 letras o más sale dos veces. Un granjero no repite así una
    frase entera; «Sí. Sí. Sí. Sí.» no cuenta (frase corta) y un pedido lleva números."""
    if re.search(r"\d", texto):
        return False
    frases = [f.strip() for f in texto.split(".") if f.strip()]
    if len(frases) < 5:
        return False
    largas = [f for f in frases if len(re.sub(r"[^a-z]", "", f)) >= 10]
    return len(largas) != len(set(largas))


def es_inventada(texto):
    """True si el texto es de los que la transcripción se inventa con ruido."""
    normal = _normalizar(texto)
    return bool(_INVENTADAS.search(normal)) or _frases_repetidas(normal)


def es_gracias(texto):
    return bool(_GRACIAS.match(_normalizar(texto)))


_NO_OIDO = "No te he oído bien."
_DE_NADA = "De nada. Para terminar, di salir."


def respuesta(texto_usuario, prev_state):
    """None si la frase es normal. Si no, (texto, voz, cerrar):

    - Con una conversación a medias, se repite lo último que dijo el reloj con el aviso
      delante, y no se cambia nada (el agente deja su estado como estaba).
    - Sin nada antes (es el primer mensaje), se cierra: así Brain vuelve a elegir agente con
      la frase buena («No te he oído bien. ¿Me lo repites?», «De nada.»).
    """
    if es_inventada(texto_usuario):
        aviso = _NO_OIDO
    elif es_gracias(texto_usuario):
        aviso = _DE_NADA
    else:
        return None
    prev_state = prev_state if isinstance(prev_state, dict) else {}
    texto = str(prev_state.get("Message_text") or "").strip()
    voz = str(prev_state.get("Message_voice") or texto).strip()
    if not texto or not isinstance(prev_state.get("ModelParms"), dict):
        if aviso == _DE_NADA:
            return "De nada. Hasta luego.", "De nada. Hasta luego.", True
        return f"{_NO_OIDO} ¿Me lo repites?", f"{_NO_OIDO} ¿Me lo repites?", True
    # Si ya se había repetido, no se acumulan avisos.
    for viejo in (_NO_OIDO, _DE_NADA):
        if texto.startswith(viejo):
            texto = texto[len(viejo):].strip()
        if voz.startswith(viejo):
            voz = voz[len(viejo):].strip()
    return f"{aviso}\n{texto}", f"{aviso} {voz}", False
