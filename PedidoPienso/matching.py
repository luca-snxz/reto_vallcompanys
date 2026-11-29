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
    "granja", "pienso", "silo", "siglo", "la", "el", "los", "las", "de", "del", "en", "a", "al",
    "numero", "n", "num", "para", "con", "por", "favor", "quiero", "es", "ese", "esa",
    "un", "una", "que", "se", "llama", "codigo", "numerito",
    "kilos", "kilo", "quilos", "kg", "mil", "toneladas", "pedido", "pide", "pon", "echa", "manda",
    # F2-13: palabras de otros campos que restaban puntos al pienso («CC-41 lote 3» preguntaba).
    "lote", "lotes", "etapa", "sitja", "kilitos", "quilitos", "kilogramos", "kgs",
}
# Palabras corrientes que también salen en el nombre de una granja. Se quitan de lo que dice
# el usuario, no del nombre: «quiero más pienso para la granja 3» dudaba entre la 0003 y
# Mas del Sol (F2-13). «Mas del Sol» sigue saliendo por «sol».
PALABRAS_CORRIENTES = {"mas"}

UNIDADES = {
    "cero": 0, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
    "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintidos": 22, "veintitres": 23,
    "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26, "veintisiete": 27,
    "veintiocho": 28, "veintinueve": 29,
    # Catalán (F2-13): «granja nou» o «sitja quatre» daban «no encuentro». La «u» va aparte
    # (_u_catalana): suelta no es un número.
    "dues": 2, "quatre": 4, "cinc": 5, "sis": 6, "set": 7, "vuit": 8, "nou": 9, "deu": 10,
    "dotze": 12, "tretze": 13,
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
# «ge» y «g»: la voz cambia «CC» por «GC» (registros del reloj); ver _letras_voz.
LETRAS = {"ce": "c", "ele": "l", "eme": "m", "ge": "g"}
# Palabras tras un número que lo marcan como cantidad («6000 kilos»), no como código.
CANTIDAD = {"kilos", "kilo", "quilos", "kg", "kgs", "mil", "toneladas", "tonelada",
            "kilitos", "quilitos", "kilogramos"}  # «5.000 kilitos» (registro del reloj, 29/11)
# La voz transcribe «silo» como «siglo» y entonces escribe el número en romanos («siglo XIII»).
SILO = {"silo", "silos", "siglo", "siglos"}
ROMANO = re.compile(r"(x{0,3})(ix|iv|v?i{0,3})")
ROMANOS = {"i": 1, "v": 5, "x": 10}


# --------------------------------------------------------------------------- normalización

def _sin_tildes(texto):
    descompuesto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def _tokens(texto):
    """Minúsculas, sin tildes, letras y cifras separadas ('cc31' -> 'cc', '31').
    El punto de los miles se quita: '34.300' es 34300, no 34 y 300."""
    texto = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", _sin_tildes(texto or "").lower())
    return re.findall(r"[a-z]+|\d+", texto)


def _romano(tok):
    """'xiii' -> 13 (de 1 a 39), None si no es un número romano."""
    if not tok or not ROMANO.fullmatch(tok):
        return None
    total = 0
    for i, letra in enumerate(tok):
        valor = ROMANOS[letra]
        siguiente = ROMANOS[tok[i + 1]] if i + 1 < len(tok) else 0
        total += -valor if valor < siguiente else valor
    return total


def _romanos_tras_silo(tokens):
    """'siglo xiii' -> 'siglo 13'. Solo justo después de silo/siglo: fuera de ahí 'vi' es texto."""
    return [str(_romano(t)) if i and tokens[i - 1] in SILO and _romano(t) else t
            for i, t in enumerate(tokens)]


def _numeros_en_letra(tokens, ordinales=True):
    """Convierte 'treinta y uno' -> '31', 'cero nueve' -> '09'. Deja el resto igual.
    Con ordinales=False, «el segundo» se queda en palabra: fuera de una elección no es el
    pienso CL-02 ni la granja 0002 (F2-13). Para el silo sí vale («el segundo silo»)."""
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
        elif tok in ORDINALES and ordinales:
            salida.append(str(ORDINALES[tok]))
        else:
            salida.append(tok)
        i += 1
    return salida


def _deletreo(texto, minimo=2):
    """'cece' -> ('cc', ''), 'ceea' -> ('c', 'ea'): nombres de letra seguidos (ce, ele, eme,
    ge) desde el principio, y lo que sobra. None si no empieza por `minimo` nombres o más."""
    letras, resto = "", texto
    while True:
        nombre = next((n for n in LETRAS if resto.startswith(n)), None)
        if not nombre:
            break
        letras += LETRAS[nombre]
        resto = resto[len(nombre):]
    return (letras, resto) if len(letras) >= minimo else None


def _letras_deletreadas(tokens):
    """La voz deletrea «C.E.C.E.21» (registro del reloj del 29/11, dos veces: preguntaba
    «¿Qué pienso: CC-21?») o lo pega («cece 41», que no se entendía). Es «cc»: varias letras
    sueltas seguidas se leen como nombres de letra (c + e = «ce»)."""
    salida, i = [], 0
    while i < len(tokens):
        j = i
        while j < len(tokens) and len(tokens[j]) == 1 and tokens[j].isalpha():
            j += 1
        leido = _deletreo("".join(tokens[i:j]), minimo=1) if j - i >= 2 else None
        if leido:
            salida.append(leido[0])
            salida.extend(leido[1])
            i = j
            continue
        tok = tokens[i]
        leido = _deletreo(tok) if tok.isalpha() and len(tok) >= 4 else None
        salida.append(leido[0] if leido and not leido[1] else tok)
        i += 1
    return salida


def _juntar_letras(tokens):
    """'ce ce' -> 'cc' (letras sueltas consecutivas se pegan)."""
    tokens = [LETRAS.get(t, t) for t in _letras_deletreadas(tokens)]
    salida = []
    for tok in tokens:
        if salida and len(tok) == 1 and tok.isalpha() and len(salida[-1]) <= 3 \
                and salida[-1].isalpha() and set(salida[-1]) <= set("clmg") and tok in "clmg":
            salida[-1] += tok
        else:
            salida.append(tok)
    return salida


# En catalán «u» es 1, y la voz lo pega a la palabra de antes: «granja u» llegó como
# «Granjaú» y «sitja u» como «Sitjaú» (prueba P31 del reloj, 29/11).
_TRAS_U = {"granja", "sitja", "silo", "lot", "lote"}


def _u_catalana(tokens):
    salida = []
    for tok in tokens:
        if tok.endswith("u") and tok[:-1] in _TRAS_U:
            salida += [tok[:-1], "1"]
        elif tok in ("u", "un") and salida and salida[-1] in _TRAS_U:
            salida.append("1")
        else:
            salida.append(tok)
    return salida


def _tokens_normalizados(texto, ordinales=True):
    tokens = _romanos_tras_silo(_u_catalana(_tokens(texto)))
    return _juntar_letras(_numeros_en_letra(tokens, ordinales))


def _analizar(texto, ordinales=True):
    """Devuelve (palabras, numeros) del texto del usuario, ya normalizados."""
    tokens = _tokens_normalizados(texto, ordinales)
    palabras = [t for t in tokens if t.isalpha() and t not in STOPWORDS and t != "y"]
    numeros = [int(t) for t in tokens if t.isdigit()]
    return palabras, numeros


def _numeros_sueltos(texto):
    """Números que no son una cantidad ('6000 kilos', 'seis mil kilos' no cuentan)."""
    tokens = _tokens_normalizados(texto)
    return [int(t) for i, t in enumerate(tokens)
            if t.isdigit() and not (i + 1 < len(tokens) and tokens[i + 1] in CANTIDAD)]


# Tras estas palabras el número es de otra cosa: «granja 9 silo 2» no es la granja 0002.
NO_ES_GRANJA = SILO | {"sitja", "sitjas", "lote", "lotes", "etapa", "etapas", "tono"}
GRANJA = {"granja", "granjas", "granges"}


def _letras_de_pienso(tok):
    """«cc», «cl», «cm» o como los cambia la voz («fc», «cf», «gc»...): el número que sigue es
    el del pienso. F2-13: «5000 kilos de CL-02» daba la granja 0002 sin preguntar."""
    if not (tok.isalpha() and len(tok) == 2):
        return False
    return tok.translate(_LETRAS_COMO_C).replace("g", "c") in {"cc", "cl", "cm"}


def _es_de_otro_campo(tokens, i):
    """¿El número tokens[i] es una cantidad («6000 kilos», «seis mil») o el de un pienso
    («CL-02»)? Entonces no es ni granja, ni silo, ni lote."""
    return (i + 1 < len(tokens) and tokens[i + 1] in CANTIDAD) or (i > 0 and _letras_de_pienso(tokens[i - 1]))


def _numeros_de_granja(texto):
    """(números que pueden ser la granja, todos los sueltos). Ni cantidades ni los que van tras
    «silo», «lote»... Si alguno va justo tras «granja», solo esos son la granja; los demás
    sueltos se devuelven aparte para la comprobación de «granja 9 y 2500»."""
    tokens = _tokens_normalizados(texto, ordinales=False)  # «el segundo» no es la 0002
    tras_granja, otros = [], []
    for i, t in enumerate(tokens):
        if not t.isdigit() or _es_de_otro_campo(tokens, i):
            continue
        anterior = tokens[i - 1] if i else ""
        if anterior in NO_ES_GRANJA:
            continue
        # «granja 3 y 4», «granja 9 o 2»: el segundo número también es una granja y hay que
        # preguntar cuál (regla 1). Antes solo contaba el 3 y salía la 0003 (F2-13).
        encadenado = (i >= 2 and anterior in ("y", "o", "u", "ni") and tokens[i - 2].isdigit()
                      and int(tokens[i - 2]) in tras_granja)
        (tras_granja if anterior in GRANJA or encadenado else otros).append(int(t))
    return (tras_granja or otros), tras_granja + otros


# Tras estas palabras el número no es del silo: «silo 2 lote 3» no duda entre el 2 y el 3.
NO_ES_SILO = GRANJA | {"lote", "lotes", "etapa", "etapas", "tono"}


def _numeros_de_silo(texto):
    """Números que pueden ser el silo. F2-13: «seis mil kilos» daba el silo 6 (la cantidad en
    letra) y «silo 2 de la granja 3» o «silo 2 lote 3» preguntaban «¿2 o 3?»."""
    tokens = _tokens_normalizados(texto)
    return [int(t) for i, t in enumerate(tokens)
            if t.isdigit() and not _es_de_otro_campo(tokens, i)
            and not (i > 0 and tokens[i - 1] in NO_ES_SILO)]


# Tras estas palabras el número no es del pienso («CC-41 silo 2» no es también el CL-02).
NO_ES_PIENSO = NO_ES_SILO | NO_ES_GRANJA


def _numeros_de_pienso(tokens):
    """Ni cantidades ni los números de silo, granja, lote o etapa (F2-13: «pienso 41 silo 2»
    o «CC-21 silo 22» preguntaban entre dos piensos)."""
    return [int(t) for i, t in enumerate(tokens)
            if t.isdigit() and not (i + 1 < len(tokens) and tokens[i + 1] in CANTIDAD)
            and not (i > 0 and tokens[i - 1] in NO_ES_PIENSO)]


def _pedir_confirmacion(resultado):
    """Un 'ok' que no es seguro pasa a 'varios' con los mismos candidatos: el agente pregunta."""
    if resultado["estado"] == "ok":
        return {"estado": "varios", "valor": None, "candidatos": resultado["candidatos"]}
    return resultado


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


# --------------------------------------------------------------------------- lote

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    # catalán
    "gener": 1, "febrer": 2, "marc": 3, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
    "setembre": 9, "novembre": 11, "desembre": 12,
}
NO_ES_LOTE = SILO | GRANJA | {"sitja", "sitjas", "etapa", "etapas", "tono"}


def resolver_lote(texto, candidatos):
    """Lote entre los ofrecidos en «¿Qué lote? 02 (entró 12/09/2025) o 03 (entró 18/06/2026)».
    candidatos = [{"valor": "02", "texto": "Lote 02 (entró 12/09/2025)"}, ...].

    'el 3', 'lote tres', 'el tercero' -> '03'; 'el de junio' -> el que entró en junio (la voz
    del reloj lo pregunta así). F2-13: antes contaban todos los números de la frase, y «El
    tercero, dos» (lote 3, silo 2) daba el lote 02; «el de junio» dependía del LLM. Ni los
    kilos, ni el silo, ni la granja son el lote. El ordinal de la lista («el segundo» = la
    segunda opción) lo mira antes el agente con indice_ordinal."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    tokens = _tokens_normalizados(texto)
    tras_lote, otros = [], []
    for i, t in enumerate(tokens):
        if not t.isdigit() or _es_de_otro_campo(tokens, i):
            continue
        anterior = tokens[i - 1] if i else ""
        if anterior in NO_ES_LOTE:
            continue
        (tras_lote if anterior in ("lote", "lotes", "lot") else otros).append(int(t))
    numeros = tras_lote or otros
    meses = {MESES[t] for t in tokens if t in MESES}
    puntuados = []
    for c in candidatos:
        valor = str(c.get("valor", "")).strip()
        if not valor:
            continue
        fecha = re.search(r"\d{1,2}/(\d{1,2})/\d{4}", str(c.get("texto") or ""))
        por_numero = valor.isdigit() and int(valor) in numeros
        por_mes = bool(fecha) and int(fecha.group(1)) in meses
        puntuados.append((1.0 if por_numero or por_mes else 0.0, valor, c.get("texto") or valor))
    return _decidir(puntuados)


# --------------------------------------------------------------------------- granja

# Brain guarda la localidad en catalán; mucha gente la dice en castellano (F2-13).
LOCALIDAD_EN_CASTELLANO = {"lerida": "lleida", "gerona": "girona"}

def resolver_granja(texto, farms):
    """'granja 9' / 'la nueve' / 'los olivos' -> '0009'."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, _ = _analizar(texto, ordinales=False)
    palabras = [LOCALIDAD_EN_CASTELLANO.get(p, p) for p in palabras if p not in PALABRAS_CORRIENTES]
    numeros, sueltos = _numeros_de_granja(texto)  # ni 'seis mil kilos' ni 'silo 2' son la granja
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
    if numeros and palabras_utiles and not any(ok for _, _, ok, _ in datos) \
            and not GRANJA & set(_tokens(texto)):
        # F2-13: el nombre y un número que no es de ninguna granja ni va tras «granja»
        # («6000 de CC-41 para Los Olivos»): el número es de otra cosa y no contradice nada.
        # Antes se quedaba en 0,65 y preguntaba «¿Qué granja: 0009?» sin motivo.
        numeros = []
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
    resultado = _decidir(puntuados)
    if resultado["estado"] == "ok" and numeros and not palabras_utiles:
        # Solo el número decide. Si la frase trae otro número que no es de ninguna granja
        # («34.300 germans jakesa ... número 2»), no está claro que el 2 sea la granja.
        codigos = {int(c) for c, _, _, _ in datos if c.isdigit()}
        if any(n not in codigos for n in sueltos):
            resultado = _pedir_confirmacion(resultado)
    return resultado


# --------------------------------------------------------------------------- pienso

# Cómo escribe la voz del reloj la «ce» de los códigos (pruebas por voz del 29/11): «CC-31»
# llegó como «FC 31», «FC-21» y «CF41» (3 de 4 veces). La F por C es tan constante que se
# corrige sin preguntar: el resumen enseña el código bueno y el granjero lo confirma (regla 9).
_LETRAS_COMO_C = str.maketrans({"f": "c", "s": "c", "z": "c"})
# Una letra sola («S21»: «ce ce vint-i-u» en catalán, prueba P31) puede ser otro código: se pregunta.
_LETRA_SOLA = {"s", "c", "f", "z", "se", "ce", "ese"}


def _letras_voz(palabras, prefijos):
    """Corrige las letras que la voz cambia. Devuelve (palabras, si hay que preguntar):

    - «fc», «cf», «sc» -> «cc»; «fm» -> «cm»: se da por buena (ver _LETRAS_COMO_C).
    - «gc» -> «cc», «gm» -> «cm»: no es segura, así que el resultado se pregunta.
    - «s» o «ce» sola -> «cc» (si existe): también se pregunta."""
    salida, corregido = [], False
    for palabra in palabras:
        if palabra not in prefijos and len(palabra) <= 3:
            cambiada = palabra.translate(_LETRAS_COMO_C)
            if cambiada != palabra and cambiada in prefijos:
                salida.append(cambiada)
                continue
            if "g" in palabra:
                cambiada = cambiada.replace("g", "c")
                if cambiada in prefijos:
                    salida.append(cambiada)
                    corregido = True
                    continue
            if palabra in _LETRA_SOLA and "cc" in prefijos:
                salida.append("cc")
                corregido = True
                continue
        salida.append(palabra)
    return salida, corregido


def _partir_alternativa(texto):
    """'cc 33, si no, 31' -> ('cc 33', '31'). None si no hay «si no» / «sino»."""
    tokens = _tokens(texto)
    for i, tok in enumerate(tokens):
        if tok == "sino" or (tok == "si" and i + 1 < len(tokens) and tokens[i + 1] == "no"):
            fin = i + (1 if tok == "sino" else 2)
            primero = tokens[:i - 1] if i and tokens[i - 1] in ("y", "o") else tokens[:i]
            return " ".join(primero), " ".join(tokens[fin:])
    return None


def resolver_pienso(texto, piensos):
    """'crecimiento 31' / 'ce ce treinta y uno' -> 'CC-31'.

    «GC 33, si es que hay, si no, 31»: si el primero no existe, se propone la alternativa
    (como 'varios', para que el usuario la confirme)."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    partes = _partir_alternativa(texto)
    if partes and partes[1].strip() and partes[0].split()[:1] == ["no"]:
        # «No CC-31 sino CC-32»: es una corrección, quiere el segundo (F2-13: preguntaba
        # «¿Qué pienso: CC-31?», justo el que acababa de descartar).
        return _resolver_pienso(partes[1], piensos)
    if partes and partes[1].strip():
        primero = _resolver_pienso(partes[0], piensos)
        if primero["estado"] != "ninguno":
            return primero
        return _pedir_confirmacion(_resolver_pienso(partes[1], piensos))
    return _resolver_pienso(texto, piensos)


def _resolver_pienso(texto, piensos):
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, _ = _analizar(texto, ordinales=False)  # «el primero» no es el CL-01 (F2-13)
    numeros = _numeros_de_pienso(_tokens_normalizados(texto, ordinales=False))
    vocab = set()
    prefijos = set()
    for pienso in piensos:
        vocab.update(_tokens(pienso.get("Descripcion") or ""))
        prefijo = re.match(r"([A-Za-z]*)", str(pienso.get("Pienso", ""))).group(1).lower()
        vocab.add(prefijo)
        prefijos.add(prefijo)
    palabras, corregido = _letras_voz(palabras, prefijos - {""})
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
    resultado = _decidir(puntuados)
    if not palabras and numeros and all(n < 10 for n in numeros):
        # F2-13: un «1», «2» o «3» suelto daba CL-01/02/03 sin preguntar, y suele ser otra
        # cosa (el silo, el lote) que el LLM ha puesto en el pienso. «CL 1» sí vale.
        corregido = True
    return _pedir_confirmacion(resultado) if corregido else resultado


# --------------------------------------------------------------------------- silo

def resolver_silo(texto, silos):
    """'silo dos' / 'el 2' / 'el segundo' -> '2'."""
    if _vacio(texto):
        return {"estado": "ninguno", "valor": None, "candidatos": []}
    palabras, _ = _analizar(texto)
    numeros = _numeros_de_silo(texto)  # ni «seis mil kilos» ni «lote 3» son el silo (F2-13)
    if len(palabras) == 1 and _romano(palabras[0]) and not numeros:
        # El LLM quita el «siglo» y deja solo «II» / «el XIII»: el texto entero es el silo.
        numeros = [_romano(palabras[0])]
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
