"""Matching de voz -> códigos oficiales (regla 7 de PedidoPienso).

Funciones puras: no llaman a Brain; el agente les pasa las listas ya descargadas.

    resolver_granja(texto, farms)    # farms   = get_farms()["farms"]
    resolver_pienso(texto, piensos)  # piensos = get_piensos()["piensos"]
    resolver_silo(texto, silos)      # silos   = get_farm_silos(granja)["silos"]

Todas devuelven:
    {"estado": "ok" | "varios" | "ninguno",
     "valor": "0009" | None,
     "candidatos": [{"valor": "0009", "texto": "0009 - Los Olivos"}]}

- "ok": un único candidato fiable -> `valor` es el código oficial.
- "varios": hay que preguntar al usuario cuál de `candidatos` (también cuando hay un solo
  candidato pero poco fiable: se le pide que lo confirme).
- "ninguno": nada parecido; `candidatos` vacío.
Nunca se elige por el usuario cuando hay duda.
"""

import re
import unicodedata
from difflib import SequenceMatcher

MIN_SCORE = 0.6      # por debajo, el candidato no cuenta
OK_SCORE = 0.7       # mínimo para dar un candidato único por bueno
GAP = 0.1            # candidatos a menos de GAP del mejor se consideran empatados
TOKEN_RATIO = 0.75   # similitud mínima para dar por buena una palabra («lactancia» ~ «lactacion»)

STOPWORDS = {
    "granja", "pienso", "silo", "la", "el", "los", "las", "de", "del", "en", "a", "al",
    "numero", "n", "num", "para", "con", "por", "favor", "quiero", "es", "ese", "esa",
    "un", "una", "que", "se", "llama", "codigo", "numerito",
    "kilos", "kilo", "quilos", "kg", "mil", "toneladas", "pedido", "pide", "pon", "echa", "manda",
}

UNIDADES = {
    "cero": 0, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
    "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintidos": 22, "veintitres": 23,
    "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26, "veintisiete": 27,
    "veintiocho": 28, "veintinueve": 29,
}
DECENAS = {
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
    "ochenta": 80, "noventa": 90,
}
ORDINALES = {
    "primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4,
    "quinto": 5, "sexto": 6, "septimo": 7, "octavo": 8, "noveno": 9, "decimo": 10,
}
# Para elegir entre las opciones que se acaban de ofrecer («la segunda», «el último»).
# Aparte de ORDINALES a propósito: fuera de una elección, «la segunda» no es la granja 2.
ORDINALES_ELECCION = {
    "primero": 0, "primer": 0, "primera": 0, "segundo": 1, "segunda": 1,
    "tercero": 2, "tercer": 2, "tercera": 2, "cuarto": 3, "cuarta": 3,
    "quinto": 4, "quinta": 4, "ultimo": -1, "ultima": -1,
}
# Cómo dice la voz las letras de los códigos (CC-31, CL-02, CM-20).
LETRAS = {"ce": "c", "ele": "l", "eme": "m"}


# --------------------------------------------------------------------------- normalización

def _sin_tildes(texto):
    descompuesto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def _tokens(texto):
    """Minúsculas, sin tildes, letras y cifras separadas ('cc31' -> 'cc', '31')."""
    return re.findall(r"[a-z]+|\d+", _sin_tildes(texto or "").lower())


def _numeros_en_letra(tokens):
    """Convierte 'treinta y uno' -> '31', 'cero nueve' -> '09'. Deja el resto igual."""
    salida = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in DECENAS:
            valor = DECENAS[tok]
            if i + 2 < len(tokens) and tokens[i + 1] == "y" and tokens[i + 2] in UNIDADES \
                    and 0 < UNIDADES[tokens[i + 2]] < 10:
                valor += UNIDADES[tokens[i + 2]]
                i += 2
            salida.append(str(valor))
        elif tok in UNIDADES:
            valor = UNIDADES[tok]
            if valor < 10:  # 'cero nueve', 'dos tres' -> dígitos seguidos
                digitos = str(valor)
                while i + 1 < len(tokens) and tokens[i + 1] in UNIDADES and UNIDADES[tokens[i + 1]] < 10:
                    i += 1
                    digitos += str(UNIDADES[tokens[i]])
                salida.append(digitos)
            else:
                salida.append(str(valor))
        elif tok in ORDINALES:
            salida.append(str(ORDINALES[tok]))
        else:
            salida.append(tok)
        i += 1
    return salida


def _juntar_letras(tokens):
    """'ce ce' -> 'cc' (letras sueltas consecutivas se pegan)."""
    tokens = [LETRAS.get(t, t) for t in tokens]
    salida = []
    for tok in tokens:
        if salida and len(tok) == 1 and tok.isalpha() and len(salida[-1]) <= 3 \
                and salida[-1].isalpha() and set(salida[-1]) <= set("clm") and tok in "clm":
            salida[-1] += tok
        else:
            salida.append(tok)
    return salida


def _analizar(texto):
    """Devuelve (palabras, numeros) del texto del usuario, ya normalizados."""
    tokens = _numeros_en_letra(_tokens(texto))
    tokens = _juntar_letras(tokens)
    palabras = [t for t in tokens if t.isalpha() and t not in STOPWORDS and t != "y"]
    numeros = [int(t) for t in tokens if t.isdigit()]
    return palabras, numeros


# --------------------------------------------------------------------------- puntuación

def _ratio(a, b):
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def _cobertura(palabras_usuario, palabras_destino, extra=(), exactas=frozenset()):
    """(parte de las palabras del usuario que casan, parte del destino que queda cubierta).
    `exactas`: palabras que existen tal cual en algún candidato; esas no se aceptan como
    «parecidas» en otro ('starter' no debe casar con 'prestarter' si existe 'starter')."""
    if not palabras_usuario:
        return 1.0, 1.0
    destino_total = list(palabras_destino) + list(extra)
    suma_usuario = 0.0
    cubiertas = set()
    for palabra in palabras_usuario:
        mejor, mejor_i = 0.0, None
        for i, dest in enumerate(destino_total):
            r = _ratio(palabra, dest)
            if r < 1.0 and palabra in exactas:
                r = 0.0
            if r < TOKEN_RATIO and palabra not in exactas and dest.startswith(palabra) and i >= len(palabras_destino):
                r = 0.85  # letras del código: 'c' es prefijo de 'cc'
            if r > mejor:
                mejor, mejor_i = r, i
        if mejor >= TOKEN_RATIO:
            suma_usuario += mejor
            cubiertas.add(mejor_i)
    cob_usuario = suma_usuario / len(palabras_usuario)
    if palabras_destino:
        cob_destino = len([i for i in cubiertas if i < len(palabras_destino)]) / len(palabras_destino)
    else:
        cob_destino = 1.0
    return cob_usuario, cob_destino


def _puntuacion_texto(palabras_usuario, palabras_destino, extra=(), exactas=frozenset()):
    if not palabras_usuario:
        return 1.0
    cob_usuario, cob_destino = _cobertura(palabras_usuario, palabras_destino, extra, exactas)
    return 0.6 * cob_usuario + 0.4 * cob_destino


def _decidir(puntuados):
    """puntuados: [(score, valor, texto)] -> resultado del contrato."""
    puntuados = sorted((p for p in puntuados if p[0] >= MIN_SCORE), key=lambda p: (-p[0], p[1]))
    if not puntuados:
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    mejor = puntuados[0][0]
    cercanos = [p for p in puntuados if p[0] >= mejor - GAP]
    candidatos = [{"valor": v, "texto": t} for _, v, t in cercanos]
    if len(cercanos) == 1 and mejor >= OK_SCORE:
        return {"estado": "ok", "valor": cercanos[0][1], "candidatos": candidatos}
    return {"estado": "varios", "valor": None, "candidatos": candidatos}


def _vacio(texto):
    return not str(texto or "").strip()


def indice_ordinal(texto, n):
    """Posición (0..n-1) que el usuario elige con un ordinal: 'la segunda' -> 1,
    'el último' -> n-1. None si no dice ningún ordinal o se sale de la lista.

    Se usa al responder a «¿Qué granja: A o B?»: el ordinal es la opción ofrecida, no un
    código ('el segundo' no es la granja 0002 ni 'el primero' el pienso CL-01)."""
    for tok in _tokens(texto):
        if tok in ORDINALES_ELECCION:
            indice = ORDINALES_ELECCION[tok]
            indice = n - 1 if indice < 0 else indice
            return indice if 0 <= indice < n else None
    return None


# --------------------------------------------------------------------------- granja

def resolver_granja(texto, farms):
    """'granja 9' / 'la nueve' / 'los olivos' -> '0009'."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, numeros = _analizar(texto)
    vocab = set()
    for farm in farms:
        vocab.update(_tokens(farm.get("Nombre") or ""), _tokens(farm.get("Localidad") or ""))
    exactas = frozenset(p for p in palabras if p in vocab)
    datos = []
    for farm in farms:
        codigo = str(farm.get("Granja", "")).strip()
        if not codigo:
            continue
        nombre = str(farm.get("Nombre") or "")
        localidad = str(farm.get("Localidad") or "")
        etiqueta = f"{codigo} - {nombre}".rstrip(" -")
        palabras_nombre = [t for t in _numeros_en_letra(_tokens(nombre)) if t.isalpha() and t not in STOPWORDS]
        palabras_loc = [t for t in _tokens(localidad) if t not in STOPWORDS]
        texto_score = 0.0
        if palabras:
            # La palabra puede casar con el nombre o con la localidad; solo el nombre cuenta como "destino".
            texto_score = _puntuacion_texto(palabras, palabras_nombre, palabras_loc, exactas)
            if palabras_loc and _cobertura(palabras, palabras_loc, exactas=exactas)[0] >= 0.9:
                texto_score = max(texto_score, 0.85)  # solo dice la localidad ('la de Huesca')
        codigo_ok = bool(numeros) and codigo.isdigit() and int(codigo) in numeros
        datos.append((codigo, etiqueta, codigo_ok, texto_score))

    # Las palabras solo cuentan si se parecen a alguna granja; si no, son ruido ('con', 'kilos'...).
    palabras_utiles = any(t >= MIN_SCORE for _, _, _, t in datos)
    puntuados = []
    for codigo, etiqueta, codigo_ok, texto_score in datos:
        if numeros and palabras_utiles:
            # Número y nombre: si coinciden, seguro; si se contradicen, se pregunta por ambos.
            score = max(0.5 * codigo_ok + 0.5 * texto_score,
                        0.65 if codigo_ok or texto_score >= OK_SCORE else 0.0)
        elif numeros:
            score = 1.0 if codigo_ok else 0.0
        else:
            score = texto_score
        puntuados.append((score, codigo, etiqueta))
    return _decidir(puntuados)


# --------------------------------------------------------------------------- pienso

def resolver_pienso(texto, piensos):
    """'crecimiento 31' / 'ce ce treinta y uno' -> 'CC-31'."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, numeros = _analizar(texto)
    vocab = set()
    for pienso in piensos:
        vocab.update(_tokens(pienso.get("Descripcion") or ""))
        vocab.add(re.match(r"([A-Za-z]*)", str(pienso.get("Pienso", ""))).group(1).lower())
    exactas = frozenset(p for p in palabras if p in vocab)
    vistos = set()
    puntuados = []
    for pienso in piensos:
        codigo = str(pienso.get("Pienso", "")).strip()
        if not codigo or codigo in vistos:  # el mismo código sale en varias etapas
            continue
        vistos.add(codigo)
        descripcion = str(pienso.get("Descripcion") or "")
        etiqueta = f"{codigo} - {descripcion}".rstrip(" -")
        m = re.match(r"([A-Za-z]*)\W*(\d*)", codigo)
        letras, digitos = m.group(1), m.group(2)
        palabras_desc = [t for t in _tokens(descripcion) if t not in STOPWORDS]
        extra = [letras.lower()] if letras else []
        texto_score = _puntuacion_texto(palabras, palabras_desc, extra, exactas) if palabras else None
        num_ok = None
        if numeros:
            num_ok = bool(digitos) and int(digitos) in numeros
        if texto_score is not None and num_ok is not None:
            score = 0.5 * texto_score + 0.5 if num_ok else 0.3 * texto_score
        elif num_ok is not None:
            score = 1.0 if num_ok else 0.0
        elif texto_score is not None:
            score = texto_score
        else:
            score = 0.0
        puntuados.append((score, codigo, etiqueta))
    return _decidir(puntuados)


# --------------------------------------------------------------------------- silo

def resolver_silo(texto, silos):
    """'silo dos' / 'el 2' / 'el segundo' -> '2'."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, numeros = _analizar(texto)
    puntuados = []
    for silo in silos:
        ident = str(silo.get("Silo", "")).strip()
        if not ident:
            continue
        etiqueta = f"{ident} - Silo {ident}"
        if ident.isdigit():
            coincide = int(ident) in numeros
        else:  # identificador no numérico (p. ej. 'A'): se compara por texto
            coincide = _sin_tildes(ident).lower() in palabras
        puntuados.append((1.0 if coincide else 0.0, ident, etiqueta))
    # "silo 2 y 3" -> dos silos con 1.0 -> "varios". Otros números ('6000 kilos') no molestan.
    return _decidir(puntuados)
