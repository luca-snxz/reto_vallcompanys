import copy
import json
import re
import unicodedata
from datetime import datetime

# Reglas de negocio (Samuel) y matching (Héctor) viven en sus propios módulos.
# Mientras no estén en main usamos los stubs de abajo; en cuanto existan, se usan solos.
try:
    from .validaciones import a_kilos as _a_kilos
    from .validaciones import validar_pedido as _validar_pedido_real
except ModuleNotFoundError as error:
    if not (error.name or "").endswith("validaciones"):
        raise
    _validar_pedido_real = None
    _a_kilos = None

try:
    import importlib

    _matching_real = importlib.import_module(".matching", __package__)
except ModuleNotFoundError as error:
    if not (error.name or "").endswith("matching"):
        raise
    _matching_real = None

# Opcionales de Héctor: fecha de entrega, mensaje de la granja y listados para consultas.
from . import opcionales
from . import historial  # registro local de cada mensaje y copia en Telegram (PedidoPienso/historial.py)

# Tarjetas del reloj ([INFO], [ELIGE], [CONFIRMA], [OK], [ERROR]): investigación UX.
from . import tarjetas
from . import ruido_voz  # frases que la transcripción se inventa con ruido; «gracias» suelto
from . import bucles  # la misma respuesta dos veces seguidas: se orienta (F2-13)


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------

_NUMEROS = {
    "cero": "0", "uno": "1", "una": "1", "un": "1", "dos": "2", "tres": "3",
    "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7", "ocho": "8",
    "nueve": "9", "diez": "10", "once": "11", "doce": "12",
}

_PALABRAS_SALIR = {
    "salir", "sal", "salgo", "cancelar", "cancela", "cancelalo", "terminar", "termina",
    "terminamos", "adios", "dejalo", "olvidalo", "fuera", "menu", "acabar", "acaba",
    # Catalán (en Ponent la mitad habla catalán: investigación UX del reloj).
    "sortir", "surt", "cancella", "deixa-ho", "prou",
    "fin", "acabamos", "adeu",  # F2-13
}
# Cómo transcribe Brain a veces «salir» dicho al reloj (prueba real del 29/11: «Salud.»).
# Solo cuenta si es la frase entera: dentro de otra frase no se toca.
_SALIR_MAL_OIDO = {"salud", "salut"}
# F2-13: despedidas de más de una palabra, solo como frase entera (con «vale», «bueno»… delante).
# Recordatorios ya las tenía; aquí «hasta luego» solo salía si el LLM proponía PP_EXIT.
_SALIR_FRASES = {"hasta luego", "ya esta", "nada mas", "ja esta", "me voy", "dejalo estar",
                 "fins despres", "fins aviat"}
# F2-13: con estas, pedir un recordatorio deja el pedido a medias sin preguntar «¿Lo dejo?»
# («déjalo, ponme una alarma»). «sal» no está: «recuérdame echar sal» es la sal.
_DEJA_PEDIDO = {"salir", "sortir", "terminar", "cancela", "cancelar", "cancelalo", "dejalo",
                "olvidalo", "deixa-ho"}

_AFIRMATIVOS = {
    "si", "vale", "ok", "okay", "confirmo", "confirma", "confirmalo", "confirmar",
    "adelante", "correcto", "perfecto", "claro", "hazlo", "venga", "dale", "exacto",
    "de acuerdo", "si confirmo", "si por favor", "si vale", "vale si", "si adelante",
    "si correcto", "si confirmalo", "esta bien", "si esta bien", "todo bien", "si claro",
    # Catalán: «d'acord», «endavant», «vinga», «perfecte», «fes-ho».
    "d acord", "dacord", "endavant", "vinga", "perfecte", "correcte", "fes-ho", "si d acord",
    "sip", "clar",  # F2-13
}

# Regla 9 (issue #41): un «sí» dicho de otras formas («sí sí», «perfecto, gracias», «vale,
# créalo», «inténtalo otra vez»). Vale si la frase tiene al menos una palabra de «sí» y TODAS
# las demás son de esta lista: así «sí, ¿y cuándo llega?» o «gracias» no crean nada.
_SI_NUCLEO = {
    "si", "vale", "ok", "okay", "okey", "confirmo", "confirma", "confirmalo", "confirmar",
    "confirmado", "adelante", "correcto", "perfecto", "claro", "hazlo", "venga", "dale",
    "exacto", "genial", "bien", "crealo", "pidelo", "mandalo", "envialo", "intentalo",
    "reintentalo", "reintenta", "endavant", "vinga", "perfecte", "correcte", "fes-ho", "dacord",
    "sip", "clar",  # F2-13
}
_SI_FRASES = ("de acuerdo", "d acord", "esta bien", "por supuesto",
              "vuelve a intentarlo", "me parece bien")
_SI_RELLENO = {
    "pues", "bueno", "y", "ya", "el", "lo", "la", "pedido", "pedidos", "todo", "asi", "muy",
    "por", "favor", "gracias", "de", "acuerdo", "d", "acord", "esta", "supuesto",
    "eso", "es", "otra", "vez", "vuelve", "a", "intentarlo", "me", "parece", "crea", "haz",
    "pide", "manda", "envia", "mismo", "ese", "este",
    "senor", "senora",  # F2-13: «sí, señor»
}


# Lo que es del agente de Recordatorios. Brain solo elige agente al empezar la conversación
# (GUIA_PARTICIPANTES.md, «Conversación y cambio de agente»): si no cerramos, el granjero que
# pide una alarma se queda atrapado aquí, que es lo que pasaba en el reloj.
_OTRO_AGENTE = re.compile(
    r"\b(?:recordatorios?|recuerdame|recuerdamelo|recordarme|recuerdes|recordar|acuerdate"
    r"|alarmas?|alertas?|avisos?|avisame|avisarme|avises"
    r"|despiertame|despertarme|despertador|temporizador"
    # F2-13, catalán: «recordatori», «avisa'm», «recorda'm», «desperta'm» (el apóstrofo es un espacio).
    r"|recordatoris?|alarmes|avisa m|recorda m|desperta m)\b"
)


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^a-z0-9\- ]+", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


_UNIDAD_KILOS = re.compile(r"\s*(?:kgs?|kilos?|quilos?|kilogramos?|kilitos?|quilitos?)\.?\s*$")


def _entero_sin_mil(texto):
    """'6000', '6.000', '6000.0', '5000,0' -> int. '6,5' o '12.5' (no enteros) -> None.

    Mismo criterio que validaciones.a_kilos: el punto solo es de miles si va en grupos de 3
    ('6.000'); si no, es decimal. Antes se quitaban todos los puntos y comas, y '6000.0'
    daba 60000 (auditoría, bug 3).
    """
    if _a_kilos is not None:
        return _a_kilos(texto)
    texto = texto.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", texto):
        texto = texto.replace(".", "")
    return int(texto) if re.fullmatch(r"-?\d+", texto) else None


def _parse_kilos(valor):
    """'6000', '6.000', 6000, '6 mil', '0,5 mil', '5000kg' -> int. None si no se entiende."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return int(valor) if float(valor).is_integer() else None
    texto = _UNIDAD_KILOS.sub("", str(valor).strip().lower()).strip()
    # F2-13: el LLM a veces escribe los miles con coma («5,000»: daba 5 kg) o en toneladas
    # («5 toneladas»: volvía a preguntar los kilos). Una coma con tres cifras detrás no es un
    # decimal de kilos de pienso.
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", texto):
        texto = texto.replace(",", "")
    mil = re.fullmatch(r"(.*?)\s*(mil|toneladas?|tn)", texto)
    if mil:
        # «6 mil», «seis mil», «0,5 mil», «mil»: aquí la coma o el punto son decimales.
        cifra = mil.group(1).strip() or "1"
        cifra = _NUMEROS.get(_normalizar(cifra), cifra)
        decimal = re.fullmatch(r"(\d+)(?:[.,](\d+))?", cifra)
        if not decimal:
            return None
        return int(round(float(f"{decimal.group(1)}.{decimal.group(2) or 0}") * 1000))
    texto = _NUMEROS.get(_normalizar(texto), texto)
    return _entero_sin_mil(texto)


# ---------------------------------------------------------------------------
# Stubs temporales (se sustituyen solos por validaciones.py y matching.py)
# ---------------------------------------------------------------------------

def _stub_resolver(texto, opciones):
    """Matching mínimo: código exacto (con o sin ceros) o nombre contenido en el texto.

    opciones = [(valor, descripcion)]. Mismo contrato que matching.py.
    """
    norm = _normalizar(texto)
    palabras = [_NUMEROS.get(p, p) for p in norm.split()]
    cifras = {p.lstrip("0") or "0" for p in palabras if p.isdigit()}
    candidatos = []
    for valor, descripcion in opciones:
        valor_norm = _normalizar(valor)
        desc_norm = _normalizar(descripcion)
        if (
            valor_norm == norm
            or valor_norm in palabras
            or (valor_norm.isdigit() and (valor_norm.lstrip("0") or "0") in cifras)
            or (desc_norm and desc_norm in norm)
            or (valor_norm.replace("-", "") and valor_norm.replace("-", "") == norm.replace("-", "").replace(" ", ""))
        ):
            candidatos.append({"valor": valor, "texto": f"{valor} - {descripcion}".strip(" -")})
    if len(candidatos) == 1:
        return {"estado": "ok", "valor": candidatos[0]["valor"], "candidatos": candidatos}
    if candidatos:
        return {"estado": "varios", "valor": None, "candidatos": candidatos}
    return {"estado": "ninguno", "valor": None, "candidatos": []}


def _stub_resolver_granja(texto, farms):
    return _stub_resolver(texto, [(f["Granja"], f.get("Nombre", "")) for f in farms])


def _stub_resolver_pienso(texto, piensos):
    vistos = {}
    for p in piensos:
        vistos.setdefault(p["Pienso"], p.get("Descripcion", ""))
    return _stub_resolver(texto, list(vistos.items()))


def _stub_resolver_silo(texto, silos):
    return _stub_resolver(texto, [(str(s["Silo"]), "") for s in silos])


def _stub_validar_pedido(pedido, brain_api):
    """Stub de validaciones.validar_pedido: solo normaliza kilos y elige el lote si hay uno."""
    normalizado = copy.deepcopy(pedido)
    for linea in normalizado["Lineas"]:
        for lp in linea["LineasPienso"]:
            lp["Kilos"] = _parse_kilos(lp["Kilos"])
    lotes = brain_api["get_farm_lots"](pedido["Granja"]).get("lots") or []
    activos = [str(l["Lote"]) for l in lotes if l.get("Estado") is True]
    if not activos:
        return {"ok": False, "errores": ["La granja no tiene ningún lote activo."],
                "pregunta": None, "lotes_candidatos": [], "pedido_normalizado": normalizado}
    if normalizado.get("LoteGranja") not in activos:
        if len(activos) > 1:
            return {"ok": False, "errores": [],
                    "pregunta": f"Hay varios lotes activos: {', '.join(activos)}. ¿Cuál uso?",
                    "lotes_candidatos": activos, "pedido_normalizado": normalizado}
        normalizado["LoteGranja"] = activos[0]
    return {"ok": True, "errores": [], "pregunta": None, "lotes_candidatos": [],
            "pedido_normalizado": normalizado}


class _StubMatching:
    resolver_granja = staticmethod(_stub_resolver_granja)
    resolver_pienso = staticmethod(_stub_resolver_pienso)
    resolver_silo = staticmethod(_stub_resolver_silo)
    indice_ordinal = staticmethod(lambda texto, n: None)
    resolver_lote = staticmethod(lambda texto, candidatos: _stub_resolver(
        texto, [(c.get("valor"), "") for c in candidatos]))


_matching = _matching_real or _StubMatching
_validar_pedido = _validar_pedido_real or _stub_validar_pedido


class _PedidoNoListo(Exception):
    """El pedido no se puede validar todavía: falta un dato o hay que preguntar algo."""

    def __init__(self, texto, voz=None, pendiente=None, tarjeta=None):
        super().__init__(texto)
        self.texto = texto
        self.voz = voz or texto
        self.pendiente = pendiente
        # Con candidatos el reloj enseña la tarjeta [ELIGE]; si no, la que se diga.
        hay_opciones = bool(pendiente and pendiente.get("candidatos"))
        self.tarjeta = tarjeta or (tarjetas.ELIGE if hay_opciones else None)


class PedidoPiensoAgent:
    AGENT_NAME = "PedidoPienso"
    EXIT_STATES = {"PP_EXIT"}
    INFO_STATES = {
        "PP_INFO_FARMS",
        "PP_INFO_SILOS",
        "PP_INFO_PROGRAM",
        "PP_INFO_PEDIDO",
        "PP_INFO_PIENSOS",  # opcional 1: «consultar granjas, piensos, silos y programas»
    }
    VALID_STATES = {
        "PP_WAITING_REQUEST",
        "PP_CAPTURE",
        "PP_CONFIRM",
        "PP_CREATE",
        "PP_INFO_FARMS",
        "PP_INFO_SILOS",
        "PP_INFO_PROGRAM",
        "PP_INFO_PEDIDO",
        "PP_INFO_PIENSOS",
        "PP_EXIT",
    }

    def __init__(self, payload, brain_api, logger=None):
        self.payload = payload or {}
        self.brain_api = brain_api
        self.logger = logger

        self.userMessageText = (self.payload.get("user_text") or "").strip()
        self.prevState = self.load_previous_state()
        self.chatGPTResponse = self.prevState
        self.delete_conversation_requested = False

        self.accion = None  # "exit" | "info" | "create" | None, lo decide validateResponse
        self._cache = {}
        self._pendiente_prev = None  # pregunta de candidatos del mensaje anterior
        self._tarjeta = None  # etiqueta de la tarjeta del reloj para este mensaje
        self._llm_original = None  # lo que propuso el LLM, antes de corregirlo (historial)
        # Lo último que dijo el reloj, antes de que _cambio_de_agente toque prevState (bucles, F2-13).
        self._texto_anterior = (str(self.prevState.get("Message_text") or "")
                                if isinstance(self.payload.get("previous_state"), dict) else "")

    def run(self):
        raise NotImplementedError("app.py debe orquestar el flujo del agente.")

    def end_conversation(self):
        """Solicita a Brain que elimine el contexto al terminar esta respuesta."""
        self.delete_conversation_requested = True

    def build_default_pedido(self):
        return {
            "Granja": "",
            "FechaPedido": "",
            "LoteGranja": "",
            "Lineas": [],
            "Observaciones": "",
        }

    def build_default_state(self):
        return {
            "ModelName": self.AGENT_NAME,
            "ModelParms": {
                "Pedido": [],
                "Estado": "PP_WAITING_REQUEST",
                "Validado": "No",
            },
            "Message_text": "Hola. Indicame que quieres hacer con el pedido de pienso.",
            "Message_voice": "Hola. Indicame que quieres hacer con el pedido de pienso.",
        }

    def load_previous_state(self):
        previous_state = self.payload.get("previous_state")
        if not isinstance(previous_state, dict):
            return self.build_default_state()

        if str(previous_state.get("ModelName") or "").strip() != self.AGENT_NAME:
            return self.build_default_state()

        return previous_state

    def set_llm_response(self, llm_response):
        # Copia intacta para el historial: _normalizar_respuesta cambia el dict en su sitio.
        self._llm_original = copy.deepcopy(llm_response)
        self.chatGPTResponse = llm_response

    # ------------------------------------------------------------------
    # Log y acceso a Brain
    # ------------------------------------------------------------------

    def _log(self, mensaje, *args):
        if self.logger:
            self.logger.info("[PedidoPienso] " + mensaje, *args)

    def _brain(self, nombre, *args):
        """Llama a un helper de Brain una sola vez por petición."""
        clave = (nombre,) + args
        if clave not in self._cache:
            self._cache[clave] = self.brain_api[nombre](*args)
        return self._cache[clave]

    def _farms(self):
        # Todas (también no vigentes): así la validación puede decir «no vigente»
        # en lugar de «no la encuentro».
        return self._brain("get_farms", False).get("farms") or []

    def _nombre_granja(self, codigo):
        for farm in self._farms():
            if farm.get("Granja") == codigo:
                return farm.get("Nombre") or codigo
        return codigo

    # ------------------------------------------------------------------
    # Normalización de la respuesta del LLM
    # ------------------------------------------------------------------

    @staticmethod
    def _texto(valor):
        if valor is None:
            return ""
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        return str(valor).strip()

    # Frases que sí son una indicación para la entrega («que llamen antes», «urgente»...).
    _PISTAS_OBSERVACION = re.compile(
        r"\b(?:observaci\w*|nota|apunta\w*|anota\w*|anade|ponle|pon|di(?:le|les)|"
        r"que (?:llame\w*|avise\w*|venga\w*|traiga\w*|deje\w*|entre\w*|pase\w*|llegue\w*|toque\w*)|"
        r"llam\w* antes|avis\w* antes|urgente|importante|cuidado|entrega\w*|descarga\w*|"
        r"puerta|camion\w*|chofer|conductor|transportista|horario|antes de las|despues de las|"
        r"por la (?:manana|tarde))\b"
    )

    def _conservar_observaciones(self, pedido):
        """A6: «te paso el plomo por whatsapp luego» (dicho a otra persona) acababa en
        Observaciones. Si lo ÚNICO que cambia es Observaciones y la frase no suena a una
        indicación para la entrega, se queda la de antes (como R6 en Recordatorios)."""
        previo = self._pedido_prev()
        if not previo or not isinstance(pedido, dict):
            return
        nuevo = self._normalizar_pedido(copy.deepcopy(pedido))
        if nuevo["Observaciones"] == previo["Observaciones"]:
            return
        # ¿Trae algo más? (un campo vacío no cuenta: el LLM a veces no copia el lote o la fecha)
        otro_cambio = any(nuevo[c] and nuevo[c] != previo[c] for c in ("Granja", "FechaPedido", "LoteGranja"))
        if otro_cambio or (nuevo["Lineas"] and nuevo["Lineas"] != previo["Lineas"]):
            return  # también cambia otra cosa: la frase habla del pedido
        if self._PISTAS_OBSERVACION.search(_normalizar(self.userMessageText)):
            return
        self._log("Observaciones ignoradas (frase sin indicación de entrega): %r", nuevo["Observaciones"])
        pedido["Observaciones"] = previo["Observaciones"]

    _OBS_VACIAS = {"", "-", "--", "n a", "na", "no", "nada", "ninguna", "ninguno", "ningunas",
                   "none", "null", "sin observaciones", "sin observacion", "no hay",
                   "ninguna observacion", "sin notas"}

    @staticmethod
    def _codigo_lote(valor):
        """«lote 3», «Lote 03», «el tres», «Lote 03 (entró 18/06/2026)» -> «03». Si no es eso, igual."""
        texto = _normalizar(re.sub(r"\(.*?\)", " ", valor))
        m = re.fullmatch(r"(?:el |la )?(?:lote |lot )?(?:numero |n )?([a-z0-9]+)", texto)
        numero = _NUMEROS.get(m.group(1), m.group(1)) if m else ""
        return numero.zfill(2) if numero.isdigit() else valor

    @staticmethod
    def _juntar_dato_suelto(pedido):
        """Banco C5: «Van en el silo 1» -> «De la granja 1, 5000 kilos de CC-21». El prompt pide
        rellenar la línea suelta, pero el LLM a veces crea otra al lado y salía «¿Qué pienso
        quieres?» aunque lo acababa de decir. Una línea sin pienso y otra con pienso que se
        completan (cada dato solo en una de las dos) son la misma línea."""
        lineas = pedido.get("Lineas") or []
        sueltas = [l for l in lineas if not l["Pienso"]]
        con_pienso = [l for l in lineas if l["Pienso"]]
        if len(sueltas) != 1 or len(con_pienso) != 1 or len(sueltas[0]["LineasPienso"]) != 1:
            return
        suelta, linea = sueltas[0]["LineasPienso"][0], con_pienso[0]
        if not linea["LineasPienso"]:
            linea["LineasPienso"] = [suelta]
        elif len(linea["LineasPienso"]) == 1:
            lp = linea["LineasPienso"][0]
            if any(lp[c] and suelta[c] for c in ("Kilos", "Silo")):
                return  # los dos dicen kilos o silo: son dos repartos, no se juntan
            for c in ("Kilos", "Silo"):
                lp[c] = lp[c] or suelta[c]
        else:
            return
        pedido["Lineas"] = [linea]

    def _silo_sin_decir_silo(self, pedido):
        """Reloj, 29/11 03:24: «5.000 kilos de CC31 para el número 2». El LLM puso «número 2» en el
        silo; otras veces lo pone en la granja (banco C2) y se pregunta. Con «La granja dos»
        después, el silo 2 quedaba puesto sin que el granjero dijera «silo».

        Un silo nuevo cuyo número va en la frase tras «número» o «para el/la», sin la palabra
        silo y sin que se le haya preguntado por el silo, se quita: luego se pregunta.
        """
        texto_prev = _normalizar(self.prevState.get("Message_text"))
        tokens = _matching._tokens_normalizados(self.userMessageText)
        if "silo" in texto_prev or set(tokens) & (_matching.SILO | {"sitja", "sitjas"}):
            return
        previo = self._pedido_prev() or {}
        silos_prev = {lp["Silo"] for l in previo.get("Lineas") or [] for lp in l["LineasPienso"]}
        dudosos = {tokens[i] for i in range(1, len(tokens)) if tokens[i].isdigit()
                   and (tokens[i - 1] in ("numero", "n") or (tokens[i - 1] in ("el", "la") and i > 1
                                                              and tokens[i - 2] == "para"))}
        for linea in pedido.get("Lineas") or []:
            for lp in linea["LineasPienso"]:
                if not lp["Silo"] or lp["Silo"] in silos_prev:
                    continue
                numero = [t for t in _matching._tokens_normalizados(lp["Silo"]) if t.isdigit()]
                if numero and numero[-1] in dudosos:
                    self._log("silo %r sin decir silo en %r: se pregunta", lp["Silo"], self.userMessageText)
                    lp["Silo"] = ""

    def _normalizar_pedido(self, pedido):
        if not isinstance(pedido, dict):
            pedido = {}
        limpio = self.build_default_pedido()
        for campo in ("Granja", "FechaPedido", "LoteGranja", "Observaciones"):
            limpio[campo] = self._texto(pedido.get(campo))
        # F2-13: el LLM rellena a veces Observaciones con «Ninguna», «N/A» o «-» (salía
        # «Obs: Ninguna.» y se mandaba a Brain) y escribe el lote como «lote 3» o «tres»
        # (volvía a preguntar el lote que acababa de decir).
        if _normalizar(limpio["Observaciones"]) in self._OBS_VACIAS:
            limpio["Observaciones"] = ""
        limpio["LoteGranja"] = self._codigo_lote(limpio["LoteGranja"])
        lineas = pedido.get("Lineas")
        if isinstance(lineas, dict):
            lineas = [lineas]
        for linea in lineas if isinstance(lineas, list) else []:
            if not isinstance(linea, dict):
                continue
            sub = linea.get("LineasPienso")
            if isinstance(sub, dict):
                sub = [sub]
            lineas_pienso = []
            for lp in sub if isinstance(sub, list) else []:
                if isinstance(lp, dict):
                    lineas_pienso.append({
                        "Kilos": self._texto(lp.get("Kilos")),
                        "Silo": self._texto(lp.get("Silo")),
                    })
            # El LLM a veces pone Kilos/Silo directamente en la línea.
            if not lineas_pienso and (linea.get("Kilos") or linea.get("Silo")):
                lineas_pienso.append({
                    "Kilos": self._texto(linea.get("Kilos")),
                    "Silo": self._texto(linea.get("Silo")),
                })
            limpio["Lineas"].append({
                "Pienso": self._texto(linea.get("Pienso")),
                "LineasPienso": lineas_pienso,
            })
        return limpio

    def _normalizar_respuesta(self):
        respuesta = self.chatGPTResponse
        if not isinstance(respuesta, dict):
            self._log("Respuesta del LLM no es un dict: %r", respuesta)
            respuesta = copy.deepcopy(self.prevState)
        respuesta["ModelName"] = self.AGENT_NAME

        model_parms = respuesta.get("ModelParms")
        if not isinstance(model_parms, dict):
            model_parms = {}
        pedidos = model_parms.get("Pedido")
        if isinstance(pedidos, dict):
            pedidos = [pedidos]
        if not isinstance(pedidos, list):
            pedidos = []
        pedidos = [self._normalizar_pedido(p) for p in pedidos if isinstance(p, dict)]

        estado = self._texto(model_parms.get("Estado")).upper()
        if estado not in self.VALID_STATES:
            estado = "PP_CAPTURE" if pedidos else "PP_WAITING_REQUEST"

        # Solo conservamos las claves que gestiona el código; Pendiente y PedidoValidado
        # se leen siempre del estado previo, nunca de lo que devuelva el LLM.
        respuesta["ModelParms"] = {"Pedido": pedidos, "Estado": estado, "Validado": "No"}
        respuesta["Message_text"] = self._texto(respuesta.get("Message_text"))
        respuesta["Message_voice"] = self._texto(respuesta.get("Message_voice")) or respuesta["Message_text"]
        self.chatGPTResponse = respuesta
        return respuesta["ModelParms"]

    # ------------------------------------------------------------------
    # Intención del usuario (el código no se fía solo del LLM)
    # ------------------------------------------------------------------

    def _usuario_quiere_salir(self):
        # Solo frases que son únicamente «salir» y relleno («quiero salir», «cancela el
        # pedido»). «Cancela la línea del silo 2» es una corrección: eso lo decide el LLM.
        crudo = self.userMessageText or ""
        # F2-13: «No, salir»: un «no» con pausa delante también es salir. «No quiero salir», no.
        pausa = re.match(r"\s*no\s*[,.;:!]+\s*(.+)$", crudo, re.IGNORECASE)
        texto = _normalizar(pausa.group(1) if pausa else crudo)
        texto = re.sub(r"\s+(?:muchas\s+)?gracias$", "", texto)  # «ya está, gracias», «adiós, gracias»
        # «Vale, hasta luego», «bueno, ya está»: frase de despedida entera, sin el relleno.
        sin_relleno = re.sub(r"^(?:(?:vale|si|bueno|pues|ok|venga)\s+)+", "", texto)
        if texto in _SALIR_MAL_OIDO or sin_relleno in _SALIR_MAL_OIDO | _SALIR_FRASES:
            return True
        # «La sal», «quiero la sal»: es sal, no salir (F2-13; antes salía).
        if re.search(r"\b(?:la|de|con|sin|mas|poca|algo de) sal\b", texto):
            return False
        palabras = set(texto.split())
        relleno = {"quiero", "el", "la", "lo", "pedido", "ya", "por", "favor", "todo",
                   "mejor", "nada", "de", "del", "al", "volver", "vamos", "y", "pues", "vale",
                   "si", "bueno", "ok", "venga"}  # F2-13: «sí, salir», «bueno, adiós»
        return bool(palabras & _PALABRAS_SALIR) and palabras <= (_PALABRAS_SALIR | relleno)

    def _usuario_afirma(self):
        """El usuario dice «sí» y nada más. Es lo ÚNICO que crea un pedido (regla 9): el
        `PP_CREATE` del LLM no cuenta (issue #41). Ante la duda, False: solo se repregunta."""
        texto = _normalizar(self.userMessageText)
        if texto in _AFIRMATIVOS:
            return True
        palabras = texto.split()
        # Una pregunta («vale, ¿y el precio?») nunca es un «sí».
        if not palabras or "?" in str(self.userMessageText or "") or self._usuario_niega():
            return False
        hay_si = bool(set(palabras) & _SI_NUCLEO) or any(f in texto for f in _SI_FRASES)
        return hay_si and set(palabras) <= (_SI_NUCLEO | _SI_RELLENO)

    def _usuario_niega(self):
        # Una duda en CUALQUIER parte de la frase («vale, no, espera») frena la creación.
        # Si se frena sin motivo, solo se vuelve a preguntar: es el lado seguro.
        texto = _normalizar(self.userMessageText)
        palabras = set(texto.split())
        dudas = {"no", "nop", "espera", "esperate", "cambia", "corrige", "todavia",
                 "nanai", "negativo"}  # F2-13
        # F2-13: «ni hablar» y «para» (la orden de parar, al final: «vale, para») también frenan.
        return (bool(palabras & dudas) or bool(re.search(r"(?:^|\s)para$", texto))
                or any(f in texto for f in ("un momento", "un segundo", "aun no", "ni hablar",
                                            "de ninguna manera")))

    # Un «no» sin nada más («no», «no, espera», «mejor no», «aún no»).
    _SOLO_NO = {"no", "nop", "espera", "esperate", "un", "momento", "segundo", "aun", "todavia",
                "asi", "mejor", "pues", "bueno", "eso", "esta", "mal", "lo", "creo", "que"}

    def _solo_niega(self):
        palabras = set(_normalizar(self.userMessageText).split())
        return bool(palabras & {"no", "nop"}) and palabras <= self._SOLO_NO

    def _menciona_salir(self):
        """Hay una palabra de salir en la frase («no, déjalo», «no quiero nada»)."""
        texto = _normalizar(self.userMessageText)
        return bool(set(texto.split()) & _PALABRAS_SALIR) or any(
            f in texto for f in ("no quiero nada", "no quiero ningun", "no hace falta", "nada mas",
                                 "hasta luego", "me voy")  # F2-13
        )

    def _pide_piensos(self):
        """«¿Qué piensos hay?», «qué piensos puedo pedir»: consulta, no captura (opcional 1)."""
        texto = _normalizar(self.userMessageText)
        return bool(re.search(
            r"\b(?:que|cuales|cuantos) (?:son los )?piensos\b"
            r"|\bpiensos (?:hay|puedo|tienes|tengo|disponibles|admite|valen|se pueden)\b"
            r"|\b(?:lista|listado) de piensos\b",
            texto,
        ))

    def _pide_consulta(self):
        """«¿Qué silos tiene la granja 9?», «¿Cuánto cabe en el silo 2?» -> PP_INFO_SILOS;
        «¿En qué etapa está la granja 1?» -> PP_INFO_PROGRAM. Solo preguntas sin kilos: «¿me
        pones 5000 kilos en el silo 2?» es un pedido. None si no es una de estas."""
        crudo = self.userMessageText
        texto = _normalizar(crudo)
        palabras = texto.split()
        interrogativas = {"que", "cuantos", "cuanto", "cuales", "cual", "en", "dime", "y"}
        if not palabras or ("?" not in crudo and palabras[0] not in interrogativas):
            return None
        if re.search(r"\b(?:kilos?|kg|quilos?|mil|toneladas?)\b", texto):
            return None
        if re.search(r"\b(?:que|cuantos|cuales) (?:silos|siglos)\b|\b(?:silos|siglos) (?:tiene|hay)\b"
                     r"|\bcuanto (?:cabe|caben|entra|entran|admite)\b", texto):
            return "PP_INFO_SILOS"
        if re.search(r"\b(?:en )?(?:que|cual es la) etapa\b|\b(?:que|cual es el) programa\b", texto):
            return "PP_INFO_PROGRAM"
        return None

    # Palabras que hacen que una pregunta sobre una granja sea de otra cosa (silos, piensos, un
    # pedido): entonces manda el LLM o los detectores de arriba.
    _NO_ES_FICHA = {"silo", "silos", "siglo", "pienso", "piensos", "piensas", "kilo", "kilos", "kg",
                    "quilos", "lote", "lotes", "pedido", "pedir", "quiero", "mil"}

    def _pregunta_por_granja(self):
        """«¿Qué es el Robledal?», «¿Qué tal Los Olivos?», «Háblame de Can Rovira»: ficha de esa
        granja (etapa, lo que cabe y programa), sin depender del LLM (banco B6b, F2-10: unas
        veces enseñaba todas las granjas y otras preguntaba «¿consultar o pedir?»).

        Solo si nombra la granja por su nombre (no por número: «la 2» puede ser un silo) y no
        habla de silos, piensos, kilos, lotes ni pedidos. Devuelve el código o None."""
        texto = _normalizar(self.userMessageText)
        palabras = set(_matching._tokens(self.userMessageText))
        es_pregunta = "?" in self.userMessageText or re.match(
            r"(?:que|como|cual|donde|hablame|dime|cuentame)\b", texto)
        if not es_pregunta or palabras & self._NO_ES_FICHA or any(p.isdigit() for p in palabras):
            return None
        try:
            res = _matching.resolver_granja(self.userMessageText, self._farms())
        except Exception:
            return None
        if (res or {}).get("estado") != "ok":
            return None
        codigo = str(res["valor"])
        farm = next((f for f in self._farms() if str(f.get("Granja")) == codigo), {})
        nombre = {p for p in _matching._tokens(farm.get("Nombre", "")) if len(p) > 3}
        return codigo if palabras & nombre else None

    def _pide_resumen(self):
        """«¿Qué llevo?», «repíteme el pedido», «què porto?»: vuelve a enseñar el resumen."""
        texto = _normalizar(self.userMessageText)
        return bool(re.fullmatch(
            r"(?:y )?(?:que (?:llevo|llevamos|tengo|has apuntado|porto|portem)"
            r"|repite(?:me)?(?: el)?(?: pedido| resumen)?|repitelo|como va(?: el pedido)?"
            r"|(?:dime|ensename) el (?:pedido|resumen))",
            texto,
        ))

    _DEL_PEDIDO = {
        "granja", "granjas", "pienso", "piensos", "piensas", "silo", "silos", "siglo", "lote",
        "lotes", "kilo", "kilos", "kg", "quilos", "pedido", "pedidos", "etapa", "etapas",
        "programa", "capacidad", "entrega", "llega", "fecha", "cc", "cm", "cl", "medicado",
    }

    def _pregunta_fuera_de_tema(self, pedido):
        """«¿Cómo se insemina una vaca?» a mitad de pedido: una pregunta sin nada del pedido
        (ni números ni palabras de pedido) que no ha cambiado nada. Solo cambia el mensaje."""
        crudo = self.userMessageText
        texto = _normalizar(crudo)
        palabras = texto.split()
        numeros = set(_NUMEROS) - {"un", "una"}  # «una vaca» no es un número
        if not palabras or re.search(r"\d", texto) or set(palabras) & (self._DEL_PEDIDO | numeros):
            return False
        if any(p.startswith(("cc-", "cm-", "cl-")) for p in palabras):
            return False
        interrogativas = {"como", "que", "cual", "cuales", "donde", "cuando", "quien", "cuanto",
                          "cuanta", "sabes", "puedes", "por"}
        if "¿" not in crudo and "?" not in crudo and palabras[0] not in interrogativas:
            return False
        previo = self._pedido_prev()
        if not previo:
            return False
        clave = lambda p: (p["Granja"], p["LoteGranja"], json.dumps(p["Lineas"], sort_keys=True))
        return clave(previo) == clave(self._normalizar_pedido(pedido))

    def _pide_otro_agente(self):
        """«Quiero poner un recordatorio», «avísame mañana», «pon una alarma»: es de Recordatorios."""
        return bool(_OTRO_AGENTE.search(_normalizar(self.userMessageText)))

    def _cambio_de_agente(self, model_parms, prev):
        """El granjero pide lo del otro agente. Devuelve True si ya está decidido el turno.

        Sin nada a medias se cierra ya, para que Brain elija Recordatorios con el mensaje
        siguiente (el agente no puede pasarle la frase). Con un pedido a medias, antes se
        pregunta «¿Lo dejo?», para no perderlo por una frase mal entendida. Se guarda el
        estado de antes en `CambioAgente` para volver a él si dice que no.
        """
        cambio = prev.get("CambioAgente") if isinstance(prev.get("CambioAgente"), dict) else None
        if cambio:
            texto = _normalizar(self.userMessageText)
            primera = texto.split()[0] if texto else ""
            # «¿Lo dejo?» -> «no hace falta» (dejarlo): se sigue. Con «déjalo» o «cancela»
            # además, sí se deja (límite 8 del log de Eric, igual en Recordatorios).
            resto = re.sub(r"^(?:no\s+)?no hace falta\b", "", texto).strip()
            no_hace_falta = resto != texto and not (set(resto.split()) & _PALABRAS_SALIR)
            deja = not no_hace_falta and (
                self._usuario_afirma() or self._menciona_salir() or self._pide_otro_agente()
                or (primera in {"si", "vale", "ok", "claro", "venga", "dale"}
                    and not self._usuario_niega()))
            if deja:
                self.accion = "otro_agente"
                return True
            guardado = copy.deepcopy(cambio.get("parms") or {})
            if self._usuario_niega():
                # Sigue con el pedido donde estaba, con su misma pregunta.
                self.chatGPTResponse["ModelParms"] = guardado
                pregunta = cambio.get("texto") or "¿Qué pienso quieres?"
                self.set_message(f"Vale, seguimos. {pregunta}",
                                 f"Vale, seguimos. {cambio.get('voz') or pregunta}")
                self.accion = "nada"
                return True
            # Contesta otra cosa («el lote 3»): se sigue el pedido con esta frase, como si la
            # pregunta del cambio no se hubiera hecho.
            self.prevState["ModelParms"] = guardado
            self.prevState["Message_text"] = cambio.get("texto") or ""
            return False

        if not self._pide_otro_agente():
            return False
        previo = self._pedido_prev()
        a_medias = bool(previo and self._tiene_datos(previo)) or isinstance(prev.get("PedidoValidado"), dict)
        # «Déjalo, ponme una alarma»: ya ha dicho que lo deja, no se le pregunta (F2-13).
        deja = bool(set(_normalizar(self.userMessageText).split()) & _DEJA_PEDIDO)
        if not a_medias or deja:
            self.accion = "otro_agente"
            self._deja_pedido = a_medias
            return True
        guardado = {k: copy.deepcopy(v) for k, v in prev.items() if k != "CambioAgente"}
        model_parms.clear()
        model_parms.update({
            "Pedido": [previo] if previo else [],
            "Estado": "PP_CAPTURE",  # nunca PP_CONFIRM: un «sí» aquí no puede crear el pedido
            "Validado": "No",
            "CambioAgente": {
                "parms": guardado,
                "texto": self._texto(self.prevState.get("Message_text")),
                "voz": self._texto(self.prevState.get("Message_voice")),
            },
        })
        if isinstance(prev.get("PedidosCreados"), list):
            model_parms["PedidosCreados"] = prev["PedidosCreados"]
        self.set_message("Tienes un pedido de pienso a medias. ¿Lo dejo para el recordatorio?",
                         "Tienes un pedido a medias. ¿Lo dejo?")
        self.accion = "nada"
        return True

    def _pedido_prev(self):
        """Pedido del estado anterior (ya con códigos oficiales), o None."""
        pedidos = self._prev_parms().get("Pedido")
        if isinstance(pedidos, list) and pedidos and isinstance(pedidos[0], dict):
            return self._normalizar_pedido(pedidos[0])
        return None

    def _prev_parms(self):
        parms = self.prevState.get("ModelParms")
        return parms if isinstance(parms, dict) else {}

    # ------------------------------------------------------------------
    # validateResponse: decide el estado real
    # ------------------------------------------------------------------

    def validateResponse(self):
        """Normaliza la propuesta del LLM y decide el estado siguiente.

        El LLM solo propone. Se mira en este orden, y el primero que encaja decide (cada
        bloque de abajo lleva su comentario):
        1. ruido de la voz («Subtítulos por…», «gracias» suelto): no cambia nada;
        2. cambio de agente (pide un recordatorio): cierra o pregunta «¿Lo dejo?»;
        3. salir (regla 10), pero un «no» al resumen no es salir;
        4. consultas que no tocan el pedido: piensos, «¿qué llevo?», silos, ficha de granja;
        5. «sí» al resumen (regla 9): crea exactamente `PedidoValidado`, revalidado;
        6. pedido dividido a medias (#43): solo crear lo que falta o salir;
        7. «no» al resumen sin datos nuevos: «¿Qué quieres cambiar?»;
        8. captura: una granja (regla 1), matching (regla 7) y validación (reglas 3-6 y 8).
           Con errores o dudas se queda en PP_CAPTURE; con todo bien, PP_CONFIRM y el resumen.
        Nunca se crea por lo que diga el LLM (`PP_CREATE`) sin el «sí» del punto 5.
        """
        model_parms = self._normalizar_respuesta()
        # Ruido que la transcripción convierte en «Subtítulos por la comunidad de Amara.org», o
        # un «gracias» suelto (pruebas R09 y P15 del reloj): no cambia nada, se repite lo último.
        ruido = ruido_voz.respuesta(self.userMessageText,
                                     self.prevState if self.payload.get("previous_state") else None)
        if ruido:
            texto, voz, cerrar = ruido
            if not cerrar:
                self.chatGPTResponse["ModelParms"] = copy.deepcopy(self._prev_parms())
            self.set_message(texto, voz)
            self.accion = "ruido"
            if cerrar:
                self.end_conversation()
            return
        # Pide lo del agente de Recordatorios: se cierra (o se pregunta «¿Lo dejo?»). Va antes
        # que todo, también antes del «sí» al resumen: «sí» a «¿Lo dejo?» nunca crea nada.
        if self._cambio_de_agente(model_parms, self._prev_parms()):
            if self.accion == "otro_agente":
                model_parms["Estado"] = "PP_EXIT"
            return
        prev = self._prev_parms()  # puede ser el de antes del «¿Lo dejo?»
        estado_prev = self._texto(prev.get("Estado")).upper()
        estado_llm = model_parms["Estado"]
        self._log("estado previo=%s | LLM propone=%s", estado_prev, estado_llm)

        # Opcional 2: si un pedido dividido se quedó a medias, los trozos ya creados se
        # recuerdan en TODOS los mensajes (también tras un «no» o una consulta). Si no, al
        # volver a confirmar se crearían otra vez.
        creados = prev.get("PedidosCreados")
        if isinstance(creados, list) and creados:
            model_parms["PedidosCreados"] = creados
            # Y el pedido del que son (issue #43): si pide cambiarlo, se le ofrece ese.
            if isinstance(prev.get("PedidoValidado"), dict):
                model_parms["PedidoValidado"] = prev["PedidoValidado"]

        # Regla 10: salir en cualquier momento. El LLM a veces propone PP_EXIT ante un simple
        # «no» al resumen: eso es corregir, no salir (decisión de la PR #13, igual que en
        # Recordatorios). Con un «no» solo se sale si además dice «déjalo», «cancela»…
        llm_sale = estado_llm in self.EXIT_STATES and (
            not self._usuario_niega() or self._menciona_salir()
        )
        if llm_sale or self._usuario_quiere_salir():
            model_parms["Estado"] = "PP_EXIT"
            self.accion = "exit"
            return
        if estado_llm in self.EXIT_STATES:
            # Salida ignorada: también su mensaje («Hasta luego») y, si el LLM vació el
            # pedido al «salir», se recupera el que había.
            estado_llm = model_parms["Estado"] = "PP_CAPTURE"
            self.set_message("", "")
            if not any(self._tiene_datos(p) for p in model_parms["Pedido"]):
                previo = self._pedido_prev()
                model_parms["Pedido"] = [previo] if previo else []

        # Consultas informativas: no tocan el pedido.
        if estado_llm not in self.INFO_STATES and self._pide_piensos():
            estado_llm = model_parms["Estado"] = "PP_INFO_PIENSOS"
        # «¿Qué llevo?»: repite el resumen sin cambiar nada (chat borrado, una alarma que
        # interrumpe, un despiste). Investigación UX del reloj.
        if estado_llm not in self.INFO_STATES and self._pide_resumen():
            estado_llm = model_parms["Estado"] = "PP_INFO_PEDIDO"
        # F2-13 (P24, P25): «¿Qué silos tiene la granja 9?» a mitad de pedido. Con PP_CAPTURE el
        # LLM cambiaba la granja del pedido y salía un error de etapa en vez de los silos.
        if estado_llm not in self.INFO_STATES and self._pide_consulta():
            estado_llm = model_parms["Estado"] = self._pide_consulta()
        # «¿Qué es el Robledal?»: la ficha de esa granja. El LLM unas veces lista todas
        # (PP_INFO_FARMS) y otras pregunta (PP_WAITING_REQUEST); los otros estados los respeta.
        if estado_llm in ("PP_WAITING_REQUEST", "PP_INFO_FARMS") and self._pregunta_por_granja():
            estado_llm = model_parms["Estado"] = "PP_INFO_PROGRAM"
        # F2-13: un «sí» solo al resumen es un «sí» aunque el LLM conteste con una consulta
        # (PP_INFO_PEDIDO: «te repito el pedido»); si no, unas veces se creaba y otras no.
        si_al_resumen = (estado_prev == "PP_CONFIRM" and isinstance(prev.get("PedidoValidado"), dict)
                         and self._usuario_afirma())
        if estado_llm in self.INFO_STATES and not si_al_resumen:
            self.accion = "info"
            return

        # Regla 9: si el usuario dice «sí» a un resumen, se crea exactamente ese resumen
        # (revalidado), aunque el LLM haya tocado algo del JSON.
        validado_prev = prev.get("PedidoValidado")
        if estado_prev == "PP_CONFIRM" and isinstance(validado_prev, dict) and self._usuario_afirma():
            self._pasar_a_crear(copy.deepcopy(validado_prev), model_parms)
            return
        # Issue #43: pedido dividido a medias (algún trozo ya existe en Brain). Cambiarlo
        # volvería a crear lo que ya está, así que solo se puede crear lo que falta o salir.
        if estado_prev == "PP_CONFIRM" and isinstance(validado_prev, dict) and self._ids_creados():
            self._a_medias_sin_cambios(validado_prev, model_parms)
            return
        # F2-13 (P20): ante un «no» solo al resumen el LLM unas veces deja el pedido, otras vacía
        # las líneas, la granja o el pedido entero; salía «¿Qué pienso quieres?» o «¿Para qué
        # granja es?» y se perdía el pedido. Un «no» sin ningún dato nuevo no cambia nada: abajo
        # se contesta «¿Qué quieres cambiar?». Va después del «sí» y de salir («no, déjalo»).
        if estado_prev == "PP_CONFIRM" and isinstance(validado_prev, dict) and self._solo_niega():
            model_parms["Pedido"] = [self._normalizar_pedido(copy.deepcopy(validado_prev))]

        pedidos = model_parms["Pedido"]
        if not any(self._tiene_datos(p) for p in pedidos):
            model_parms["Pedido"] = []
            if estado_llm == "PP_WAITING_REQUEST" and self.chatGPTResponse["Message_text"]:
                return  # saludo o petición poco clara: vale el mensaje del LLM
            model_parms["Estado"] = "PP_CAPTURE"
            self.set_message(
                "¿Para qué granja es el pedido de pienso?",
                "¿Para qué granja es el pedido?",
            )
            return

        # Regla 1: una sola granja por pedido.
        if len(pedidos) > 1:
            granjas = {self._codigo_granja(p["Granja"]) for p in pedidos if p["Granja"]}
            if len(granjas) > 1:
                model_parms["Estado"] = "PP_CAPTURE"
                self.set_message(
                    "Cada pedido es de una sola granja. ¿Para cuál lo hacemos?",
                    "Solo una granja por pedido. ¿Cuál?",
                    tarjetas.ERROR,
                )
                return
            # Se juntan en el que tiene la granja (antes era siempre el primero y, si ese no
            # la tenía, se perdía: auditoría, bug 13). Los campos vacíos se toman de los otros.
            base = next((p for p in pedidos if p["Granja"]), pedidos[0])
            por_pienso = {linea["Pienso"]: linea for linea in base["Lineas"] if linea["Pienso"]}
            for otro in pedidos:
                if otro is base:
                    continue
                for linea in otro["Lineas"]:
                    mismo = por_pienso.get(linea["Pienso"]) if linea["Pienso"] else None
                    if mismo is not None:
                        mismo["LineasPienso"].extend(linea["LineasPienso"])
                    else:
                        base["Lineas"].append(linea)
                        if linea["Pienso"]:
                            por_pienso[linea["Pienso"]] = linea
                for campo in ("FechaPedido", "LoteGranja", "Observaciones"):
                    if not base[campo] and otro[campo]:
                        base[campo] = otro[campo]
            model_parms["Pedido"] = pedidos = [base]

        pedido = pedidos[0]
        self._conservar_observaciones(pedido)
        self._juntar_dato_suelto(pedido)
        self._silo_sin_decir_silo(pedido)
        pendiente_prev = prev.get("Pendiente") if isinstance(prev.get("Pendiente"), dict) else None
        self._pendiente_prev = pendiente_prev

        try:
            pedido = self._preparar_pedido(pedido)
        except _PedidoNoListo as falta:
            model_parms["Pedido"] = [pedido]
            model_parms["Estado"] = "PP_CAPTURE"
            if falta.pendiente:
                model_parms["Pendiente"] = falta.pendiente
            if self._pregunta_fuera_de_tema(pedido):
                self.set_message(f"Eso no lo sé, solo llevo pedidos de pienso. {falta.texto}",
                                 f"Solo llevo pedidos de pienso. {falta.voz}", falta.tarjeta)
                return
            self.set_message(falta.texto, falta.voz, falta.tarjeta)
            return
        except Exception:
            if self.logger:
                self.logger.exception("[PedidoPienso] Error consultando Brain")
            model_parms["Pedido"] = [pedido]
            model_parms["Estado"] = "PP_CAPTURE"
            self.set_message(
                "No puedo consultar los datos ahora. Repítemelo en un momento.",
                "No puedo consultar los datos. Repítelo.",
                tarjetas.ERROR,
            )
            return
        model_parms["Pedido"] = [pedido]

        # Regla 9: solo se crea si el usuario confirma el MISMO resumen que se le enseñó, y
        # eso ya se ha mirado arriba con _usuario_afirma(). Aquí NUNCA se crea: aunque el LLM
        # diga PP_CREATE, «¿y cuándo llega el camión?» o «gracias» no son un «sí» (issue #41).
        sin_respuesta = False
        if estado_prev == "PP_CONFIRM" and isinstance(validado_prev, dict):
            mismo = self._canon(pedido) == self._canon(validado_prev)
            if mismo and self._usuario_niega():
                model_parms["Estado"] = "PP_CAPTURE"
                self.set_message("Vale. ¿Qué quieres cambiar?", "Vale, ¿qué cambio?")
                return
            # Mismo pedido y ni «sí» ni «no»: se vuelve a enseñar el resumen (abajo).
            # Si cambió algo, se revalida abajo y se enseña un resumen nuevo.
            sin_respuesta = mismo

        # Captura / corrección: validar y, si está bien, enseñar el resumen.
        # Los lotes ofrecidos eran de una granja concreta: si ha cambiado, no valen.
        if (pendiente_prev and pendiente_prev.get("campo") == "LoteGranja"
                and pendiente_prev.get("granja", pedido["Granja"]) == pedido["Granja"]):
            self._aplicar_eleccion_lote(pedido, pendiente_prev)
        pedido_ok = self._validar_y_preguntar(pedido, model_parms)
        if pedido_ok is None:
            return
        # Issue #43: tras una consulta, otro pedido distinto del que se quedó a medias.
        hechas = {c.get("Clave") for c in model_parms.get("PedidosCreados") or [] if isinstance(c, dict)}
        if hechas and not hechas <= set(self._claves_trozos(self._trozos(pedido_ok))):
            self._a_medias_sin_cambios(prev.get("PedidoValidado"), model_parms)
            return
        model_parms["Pedido"] = [pedido_ok]
        model_parms["PedidoValidado"] = pedido_ok
        model_parms["Estado"] = "PP_CONFIRM"
        model_parms["Validado"] = "Si"
        texto, voz = self._resumen(pedido_ok)
        if sin_respuesta:
            texto = f"Aún no está creado. {texto}"
            voz = f"Aún no lo he creado. {voz}"
        ultimo = self._ultimo_creado()
        if ultimo and ultimo.get("Clave") == self._clave_trozo(pedido_ok):
            # Otro igual al que se acaba de crear (el LLM puede rehacerlo con un «sí» de más): se
            # puede, pero que se vea antes del «sí».
            ya = self._texto_ultimo_creado(ultimo)
            texto = f"Ojo: es igual que {ya}, que ya está creado. {texto}"
            voz = f"Ojo, es igual que {ya}, que ya está creado. {voz}"
        self.set_message(texto, voz, tarjetas.CONFIRMA)

    def _pasar_a_crear(self, pedido, model_parms):
        """Revalida el pedido confirmado justo antes de crearlo."""
        pedido_ok = self._validar_y_preguntar(pedido, model_parms)
        if pedido_ok is None:
            return
        model_parms["Pedido"] = [pedido_ok]
        model_parms["PedidoValidado"] = pedido_ok
        model_parms["Estado"] = "PP_CREATE"
        model_parms["Validado"] = "Si"
        self.accion = "create"

    @staticmethod
    def _fecha_txt(fecha):
        """«20261207» -> «lun 07/12». Con el día de la semana se ve que «para el sábado» ha
        pasado al lunes (prueba P28 del reloj: «07/12» solo no lo dejaba claro)."""
        try:
            dia = datetime.strptime(fecha, "%Y%m%d")
        except (TypeError, ValueError):
            return fecha
        return f"{('lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom')[dia.weekday()]} {dia:%d/%m}"

    def _lineas_txt(self, pedido):
        """«CC-31 5000 kg silo 1; CC-21 3000 kg silo 3» (lo que haya, aunque falten datos)."""
        partes = []
        for linea in pedido.get("Lineas") or []:
            pienso = linea.get("Pienso") or "pienso sin decir"
            repartos = []
            for lp in linea.get("LineasPienso") or []:
                kilos = _parse_kilos(lp.get("Kilos"))
                silo = lp.get("Silo")
                repartos.append(" ".join(x for x in (f"{kilos} kg" if kilos else "", f"silo {silo}" if silo else "") if x))
            partes.append(f"{pienso} {', '.join(r for r in repartos if r)}".strip())
        return "; ".join(partes)

    @staticmethod
    def _falta_txt(pendiente):
        """La pregunta que estaba pendiente, dicha otra vez: «Falta el lote: 02 o 03.»"""
        if not isinstance(pendiente, dict):
            return ""
        campo = {"LoteGranja": "el lote", "Granja": "la granja", "Pienso": "el pienso",
                 "Silo": "el silo"}.get(pendiente.get("campo"), "un dato")
        opciones = [str(c.get("valor")) for c in pendiente.get("candidatos") or []
                    if isinstance(c, dict) and c.get("valor")]
        if opciones:
            return f"Falta {campo}: {', '.join(opciones[:-1]) + ' o ' if len(opciones) > 1 else ''}{opciones[-1]}."
        return f"Falta {campo}."

    def _ids_creados(self):
        """Ids de los trozos de un pedido dividido que ya existen en Brain (opcional 2)."""
        prev = self._prev_parms()
        cambio = prev.get("CambioAgente") if isinstance(prev.get("CambioAgente"), dict) else {}
        for parms in (self.chatGPTResponse.get("ModelParms"), prev, cambio.get("parms")):
            creados = parms.get("PedidosCreados") if isinstance(parms, dict) else None
            ids = [c.get("PedidoId") for c in creados if isinstance(c, dict)
                   and c.get("PedidoId") is not None] if isinstance(creados, list) else []
            if ids:
                return ids
        return []

    def _ya_creados(self, ids):
        """«El pedido 31 ya está creado» / «Los pedidos 31 y 32 ya están creados»."""
        if len(ids) == 1:
            return f"El pedido {ids[0]} ya está creado"
        return f"Los pedidos {self._lista(ids)} ya están creados"

    def _a_medias_sin_cambios(self, original, model_parms):
        """Pedido dividido a medias: no se deja cambiar (se repetirían los trozos ya creados).
        Se vuelve al resumen del pedido original: «sí» crea lo que falta y «salir» sale."""
        ya = self._ya_creados(self._ids_creados())
        if not isinstance(original, dict):  # no debería pasar: siempre se guarda con el trozo
            model_parms["Estado"] = "PP_CAPTURE"
            self.set_message(f"{ya} y no se puede cambiar. Para dejarlo así, di salir.",
                             f"{ya}. Di salir para dejarlo así.", tarjetas.ERROR)
            return
        model_parms["Pedido"] = [original]
        model_parms["PedidoValidado"] = original
        model_parms["Estado"] = "PP_CONFIRM"
        model_parms["Validado"] = "Si"
        self.set_message(f"{ya} y no se puede cambiar. ¿Creo lo que falta tal cual? Si no, di salir.",
                         f"{ya}. ¿Creo lo que falta?", tarjetas.CONFIRMA)

    @staticmethod
    def _tiene_datos(pedido):
        return bool(pedido["Granja"] or pedido["Lineas"])

    def _validar_y_preguntar(self, pedido, model_parms):
        """Llama a validatePedido. Devuelve el pedido normalizado o None (y deja el mensaje)."""
        # Opcional 2: trozos de un pedido dividido que ya se crearon en Brain. Se conservan
        # para que al reintentar no se vuelvan a crear.
        creados = self._prev_parms().get("PedidosCreados")
        if isinstance(creados, list) and creados:
            model_parms["PedidosCreados"] = creados
        try:
            resultado = self.validatePedido(pedido)
        except Exception:
            if self.logger:
                self.logger.exception("[PedidoPienso] Error validando el pedido")
            model_parms["Estado"] = "PP_CAPTURE"
            self.set_message(
                "No he podido comprobar el pedido. Repítemelo en un momento.",
                "No he podido comprobarlo. Repítelo.",
                tarjetas.ERROR,
            )
            return None

        normalizado = resultado.get("pedido_normalizado") or pedido
        model_parms["Pedido"] = [normalizado]
        if resultado.get("pregunta"):
            model_parms["Estado"] = "PP_CAPTURE"
            lotes = [str(l) for l in resultado.get("lotes_candidatos") or []]
            granja = normalizado.get("Granja", "")
            texto, voz, candidatos = self._pregunta_lotes(granja, lotes, resultado["pregunta"])
            model_parms["Pendiente"] = {"campo": "LoteGranja", "candidatos": candidatos, "granja": granja}
            self.set_message(texto, voz, tarjetas.ELIGE)
            return None
        if not resultado.get("ok"):
            model_parms["Estado"] = "PP_CAPTURE"
            errores = [e for e in resultado.get("errores") or [] if e] or ["El pedido no es válido."]
            texto = " ".join(errores[:2]) + self._pista_etapa(normalizado, errores) + " ¿Qué cambio?"
            voz = errores[0] + " ¿Qué cambio?"
            anterior = self._texto(self.prevState.get("Message_text"))
            previo = self._pedido_prev()
            cambiado = bool(previo) and self._canon(previo) != self._canon(normalizado)
            repartos = sum(len(l.get("LineasPienso") or []) for l in normalizado.get("Lineas") or [])
            if cambiado and (repartos > 1 or anterior.endswith(texto)):
                # Reloj, 29/11 (Can Rovira): el granjero cambiaba de silo y el LLM se quedaba con
                # la línea vieja («11000 kg silo 2»); el error no cambiaba y no se veía por qué.
                # Decir lo que hay apuntado deja ver la línea que sobra.
                texto = f"Llevo: {self._lineas_txt(normalizado)}. " + texto
            elif anterior.endswith(texto):
                # Insiste con lo mismo («me dan igual las restricciones»): repetir el error tal
                # cual parece que no le hemos oído. Se le dice que la regla no se puede saltar.
                texto = "Esa regla no me la puedo saltar. " + texto
                voz = "No puedo saltarme esa regla. " + voz
            self.set_message(texto, voz, tarjetas.ERROR)
            return None
        return normalizado

    def _pista_etapa(self, pedido, errores):
        """Si el pedido falla por la etapa de engorde, dice qué pienso toca ahora: en el reloj
        el granjero no sabía qué pedir después de «no está disponible en la etapa actual»."""
        if not any("etapa" in e.lower() for e in errores):
            return ""
        codigo = pedido.get("Granja") or ""
        farm = self._farm(codigo)
        if not farm:
            return ""
        try:
            programa = self._brain("get_farm_program", codigo).get("program") or {}
            info = opcionales.info_granja(farm, programa)
        except Exception:
            return ""
        if info.get("etapa") is None or not info.get("pienso"):
            return ""
        return f" Ahora toca {info['pienso']} (etapa {info['etapa']})."

    _MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
              "septiembre", "octubre", "noviembre", "diciembre")

    def _pregunta_lotes(self, granja, lotes, pregunta):
        """«¿Qué lote? 02 (entró 12/09/2025) o 03 (entró 18/06/2026)».

        El granjero no recuerda los códigos de lote, pero sí cuándo entraron los animales
        (investigación UX del reloj). Se deja el código: «el 03» o «el segundo» siguen
        valiendo, y el LLM puede traducir «el de junio» con el texto del candidato.
        Si no hay fechas, la pregunta de siempre.
        """
        try:
            datos = self._brain("get_farm_lots", granja).get("lots") or []
        except Exception:
            datos = []
        fechas = {}
        for lote in datos:
            entrada = str(lote.get("FechaEntrada") or "")[:10]
            try:
                fechas[str(lote.get("Lote"))] = datetime.strptime(entrada, "%Y-%m-%d").date()
            except ValueError:
                continue
        if not lotes or any(l not in fechas for l in lotes):
            candidatos = [{"valor": l, "texto": f"Lote {l}"} for l in lotes]
            return pregunta, pregunta, candidatos
        candidatos = [{"valor": l, "texto": f"Lote {l} (entró {fechas[l]:%d/%m/%Y})"} for l in lotes]
        opciones = [f"{l} (entró {fechas[l]:%d/%m/%Y})" for l in lotes]
        texto = f"¿Qué lote? {' o '.join(opciones)}"
        voz = "¿Qué lote: " + " o ".join(
            f"el {l}, de {self._MESES[fechas[l].month - 1]}" for l in lotes) + "?"
        return texto, voz, candidatos

    def _aplicar_eleccion_lote(self, pedido, pendiente):
        """Si el usuario dijo «el 3» o «la segunda», lo traducimos a uno de los lotes ofrecidos."""
        validos = [c["valor"] for c in pendiente.get("candidatos") or [] if isinstance(c, dict)]
        if not validos:
            return
        # F2-13: manda lo que dice el granjero, no el LoteGranja que haya puesto el LLM. Con
        # «El 2» el LLM unas veces pone el 02 y otras el 03 (el segundo); con «El tercero, dos.»
        # (reloj, 29/11) puso el 03 y, vacío, salía el 02. Si la frase apunta a dos lotes, se
        # vuelve a preguntar. Si no dice ningún número («el de junio»), vale lo del LLM.
        de_la_frase, dudosa = self._lote_de_la_frase(validos)
        if de_la_frase or dudosa:
            pedido["LoteGranja"] = de_la_frase or ""
            return
        if pedido["LoteGranja"] in validos:
            return
        for texto in (pedido["LoteGranja"], self.userMessageText):
            indice = _matching.indice_ordinal(texto, len(validos))
            if indice is not None:
                pedido["LoteGranja"] = validos[indice]
                return
        # F2-13: con matching.resolver_lote no cuentan los números del silo ni los kilos («El
        # tercero, dos» daba el lote 02) y vale «el de junio», como lo pregunta la voz.
        candidatos = [c for c in pendiente.get("candidatos") or [] if isinstance(c, dict)]
        res = _matching.resolver_lote(pedido["LoteGranja"] or self.userMessageText, candidatos)
        if res["estado"] != "ok":
            res = _matching.resolver_lote(self.userMessageText, candidatos)
        if res["estado"] == "ok":
            pedido["LoteGranja"] = res["valor"]

    _NO_ES_LOTE = {"silo", "silos", "siglo", "siglos", "sitja", "sitjas", "granja", "granjas",
                   "etapa", "etapas"}

    def _lote_de_la_frase(self, validos):
        """(lote, dudosa) según la frase del usuario al contestar «¿Qué lote? 02 o 03».

        «la segunda» es la 2.ª opción; «el 3», «el 03», «el tercero» (no hay tercera) o «lote
        tres» son el 03. Los números de kilos o de silo no cuentan. Si apunta a dos lotes
        distintos («el segundo, el 2») o a uno que no está («el quinto»), dudosa=True.
        """
        frase = self.userMessageText
        indice = _matching.indice_ordinal(frase, len(validos))
        elegidos = {validos[indice]} if indice is not None else set()
        if indice is not None:  # el ordinal ya ha elegido: no se vuelve a leer como número
            frase = " ".join(t for t in _matching._tokens(frase) if t not in _matching.ORDINALES_ELECCION)
        tokens = _matching._tokens_normalizados(frase)
        fuera = False
        for i, tok in enumerate(tokens):
            if not tok.isdigit() or (i + 1 < len(tokens) and tokens[i + 1] in _matching.CANTIDAD):
                continue
            if i and tokens[i - 1] in self._NO_ES_LOTE:
                continue
            coinciden = {v for v in validos if str(v).isdigit() and int(v) == int(tok)}
            elegidos |= coinciden
            # Un ordinal que no está entre las opciones («el quinto» de dos) y no es un lote.
            fuera = fuera or (not coinciden and any(t in _matching.ORDINALES for t in _matching._tokens(frase)))
        if len(elegidos) == 1 and not fuera:
            return elegidos.pop(), False
        return None, bool(elegidos) or fuera

    # ------------------------------------------------------------------
    # Matching + datos que faltan (antes de las reglas de negocio)
    # ------------------------------------------------------------------

    @staticmethod
    def _matchear(tipo, texto, opciones):
        if tipo == "granja":
            return _matching.resolver_granja(texto, opciones)
        if tipo == "pienso":
            return _matching.resolver_pienso(texto, opciones)
        return _matching.resolver_silo(texto, opciones)

    def _elegir_de_pendiente(self, tipo, texto, opciones, campo):
        """Si en el mensaje anterior se preguntó «¿Qué granja: A o B?», la respuesta se busca
        primero entre esos candidatos. «La segunda» es el 2.º candidato, no la granja 0002
        ni el pienso CL-02 (auditoría, bug 7). Devuelve el código o None."""
        pendiente = self._pendiente_prev
        if not pendiente or pendiente.get("campo") != campo:
            return None
        candidatos = [str(c.get("valor")) for c in pendiente.get("candidatos") or []
                      if isinstance(c, dict) and c.get("valor") not in (None, "")]
        if not candidatos:
            return None
        # F2-13 (auditoría de matching): si la respuesta nombra sin dudas otra opción («No, la
        # nueve» a «¿Qué granja: 0002?»), vale esa aunque el LLM haya copiado el código de antes.
        dicho = self._matchear(tipo, self.userMessageText, opciones) if opciones else None
        if (dicho and dicho.get("estado") == "ok" and dicho.get("valor") not in (None, "")
                and _matching.indice_ordinal(self.userMessageText, len(candidatos)) is None):
            return str(dicho["valor"])
        clave = {"granja": "Granja", "pienso": "Pienso", "silo": "Silo"}[tipo]
        entre = [o for o in opciones if str(o.get(clave, "")).strip() in candidatos]
        # F2-13: elige la frase del usuario. El estado guarda el código del candidato y el
        # prompt dice «si ya hay un código, déjalo»: con «No» o «¿Cómo?» el LLM lo copiaba y se
        # daba por elegido (banco C2 a medias: «¿Qué granja: 0002?» -> «No» -> la 0002).
        de_la_frase = self._candidato_de_la_frase(tipo, candidatos, entre)
        if de_la_frase:
            return de_la_frase
        del_llm = texto if texto in candidatos else None
        indice = _matching.indice_ordinal(texto, len(candidatos))
        if del_llm is None and indice is not None:
            del_llm = candidatos[indice]
        res = self._matchear(tipo, texto, entre) if entre and del_llm is None else None
        if res and res.get("estado") == "ok" and res.get("valor") not in (None, ""):
            del_llm = str(res["valor"])
        if del_llm is None:
            return None  # el LLM ha puesto otra cosa («la granja 34300»): matching de siempre
        # El LLM apunta a un candidato que la frase no elige: se vuelve a preguntar.
        textos = [str(c.get("texto") or c.get("valor")) for c in pendiente.get("candidatos")
                  if isinstance(c, dict) and c.get("valor") not in (None, "")]
        inicio = "Vale. " if self._usuario_niega() else ""
        raise _PedidoNoListo(
            f"{inicio}¿Qué {tipo}: {' o '.join(textos[:3])}? Si no, dime cuál.",
            f"{inicio}¿Qué {tipo}? Dímelo otra vez.",
            pendiente=copy.deepcopy(pendiente),
        )

    # Respuestas que aceptan el único candidato ofrecido («¿Qué granja: 0002?» -> «Sí, esa»).
    _SI_CANDIDATO = {"si", "vale", "ok", "claro", "correcto", "exacto", "esa", "ese", "eso", "esta",
                     "este", "perfecto", "venga", "dale", "d", "dacord", "endavant"}

    def _candidato_de_la_frase(self, tipo, candidatos, entre):
        """El candidato que elige la frase del usuario («la segunda», «sí» si solo hay uno, «El
        Robledal», «la 2»), o None si la frase no elige ninguno."""
        frase = self.userMessageText
        indice = _matching.indice_ordinal(frase, len(candidatos))
        if indice is not None:
            return candidatos[indice]
        if self._usuario_niega():
            return None
        # Solo un «sí» sin nada más: «sí, pero la granja 3» no elige la 0002.
        palabras = set(_normalizar(frase).split())
        si = self._SI_CANDIDATO | _SI_NUCLEO
        if (len(candidatos) == 1 and palabras & si and palabras <= si | _SI_RELLENO
                and "?" not in frase):
            return candidatos[0]
        try:
            res = self._matchear(tipo, frase, entre) if entre else None
        except Exception:
            res = None
        if res and res.get("estado") == "ok" and res.get("valor") not in (None, ""):
            return str(res["valor"])
        return None

    def _codigo_granja(self, texto):
        """Código oficial si el texto se reconoce sin dudas; si no, el texto normalizado."""
        try:
            res = _matching.resolver_granja(texto, self._farms())
        except Exception:
            res = None
        if res and res.get("estado") == "ok" and res.get("valor"):
            return str(res["valor"])
        return _normalizar(texto)

    def _resolver(self, tipo, texto, opciones, campo, pregunta_ninguno):
        elegido = self._elegir_de_pendiente(tipo, texto, opciones, campo)
        if elegido:
            self._log("matching %s %r -> %s (candidato pendiente)", tipo, texto, elegido)
            return elegido
        res = self._matchear(tipo, texto, opciones)
        self._log("matching %s %r -> %s", tipo, texto, res)
        estado = (res or {}).get("estado")
        if estado == "ok" and res.get("valor") not in (None, ""):
            return str(res["valor"])
        if estado == "varios":
            candidatos = res.get("candidatos") or []
            nombres = [c.get("texto") or c.get("valor") for c in candidatos[:3]]
            raise _PedidoNoListo(
                f"¿Qué {tipo}: {' o '.join(nombres)}?",
                f"¿Qué {tipo}? Hay varias opciones.",
                pendiente={"campo": campo, "candidatos": candidatos},
            )
        raise _PedidoNoListo(pregunta_ninguno, pregunta_ninguno, tarjeta=tarjetas.ERROR)

    def _granja_dudosa_en_la_frase(self, codigo, granja_texto):
        """Regla 7: la granja tiene que ser fiable en lo que dijo el usuario, no solo en el trozo
        que el LLM ha recortado.

        Banco C2 (F2-10): «5000 kilos de CC-31 para 34.300 germans jakesa colomé cb número 2».
        Si el LLM deja la frase entera en Granja, el matching duda y pregunta; si recorta
        «número 2» (o «2»), salía la 0002 sin preguntar. Unas veces sí y otras no, según el LLM.

        Ahora, en el primer mensaje del pedido, un número suelto solo vale como granja si la
        frase dice «granja» o algo del nombre o la localidad de esa granja. Si no, se pregunta
        «¿Qué granja: 0002 - El Robledal?», como cuando el LLM deja la frase entera.

        No se mira si ya había pedido en curso: entonces el número suele ser la respuesta a
        «¿Para qué granja es?» o la granja que el LLM copia del mensaje anterior.
        """
        if not codigo or self._pendiente_prev and self._pendiente_prev.get("campo") == "Granja":
            return
        previo = self._pedido_prev()
        if previo and (previo.get("Granja") or previo.get("Lineas")):
            return
        palabras = set(_matching._tokens(self.userMessageText))
        # F2-13: si la frase entera duda entre varias granjas («granja 3 y 4», «la 9 o la 8»,
        # «Los Olivos, la 2»), que el LLM haya recortado una no lo resuelve: se pregunta.
        try:
            dicha = _matching.resolver_granja(self.userMessageText, self._farms())
        except Exception:
            dicha = {}
        opciones = [c for c in dicha.get("candidatos") or [] if isinstance(c, dict)]
        if dicha.get("estado") == "varios" and len(opciones) > 1                 and codigo in {str(c.get("valor")) for c in opciones}:
            self._log("granja %s del LLM, pero la frase %r duda: se pregunta", codigo, self.userMessageText)
            raise _PedidoNoListo(
                f"¿Qué granja: {' o '.join(c.get('texto') or c.get('valor') for c in opciones[:3])}?",
                "¿Qué granja? Hay varias opciones.",
                pendiente={"campo": "Granja", "candidatos": opciones},
            )
        if palabras & {"granja", "granjas", "granges"}:
            return
        # Solo si ese número está suelto en la frase (no «silo 1», «5000 kilos» ni «CC-21»).
        # Si el número no aparece, la granja viene de otro sitio y esto no puede juzgarla.
        numeros, _ = _matching._numeros_de_granja(self.userMessageText)
        if not codigo.isdigit() or int(codigo) not in numeros:
            return
        farm = next((f for f in self._farms() if str(f.get("Granja")) == codigo), {})
        nombre = set(_matching._tokens(f"{farm.get('Nombre', '')} {farm.get('Localidad', '')}"))
        if palabras & {p for p in nombre if len(p) > 3}:  # «olivos», «robledal», no «el» ni «los»
            return
        self._log("granja %s del LLM por un número suelto en %r: se pregunta", codigo, self.userMessageText)
        texto = f"{codigo} - {farm.get('Nombre', '')}".strip(" -")
        raise _PedidoNoListo(
            f"¿Qué granja: {texto}?",
            "¿Qué granja? Dímela otra vez.",
            pendiente={"campo": "Granja", "candidatos": [{"valor": codigo, "texto": texto}]},
        )

    def _preparar_pedido(self, pedido):
        """Pasa los textos dichos por el usuario a códigos oficiales y comprueba que no falte nada.

        Lanza _PedidoNoListo con la pregunta que hay que hacer. Deja en `pedido` los códigos
        ya resueltos para que el siguiente mensaje parta de ellos.
        """
        if not pedido["Granja"]:
            raise _PedidoNoListo("¿Para qué granja es el pedido?", "¿Para qué granja?")
        granja_texto = pedido["Granja"]
        try:
            pedido["Granja"] = self._resolver(
                "granja", granja_texto, self._farms(), "Granja",
                f'No encuentro la granja "{granja_texto}". ¿Cuál es?',
            )
        except _PedidoNoListo as falta:
            if falta.pendiente:
                raise
            pedido["Granja"] = ""
            raise self._granja_no_encontrada(granja_texto)
        self._granja_dudosa_en_la_frase(pedido["Granja"], granja_texto)

        # Regla 4: el lote es de una granja. Si la granja ha cambiado y el lote es el que se
        # arrastra del mensaje anterior, se olvida: si no, la 0002 (dos lotes activos) se
        # quedaba con el 03 de la 0001 sin preguntar (auditoría, bug 1). Si el usuario dice
        # un lote en este mismo mensaje, se respeta.
        previo = self._pedido_prev()
        if (previo and previo["Granja"] and previo["Granja"] != pedido["Granja"]
                and pedido["LoteGranja"] == previo["LoteGranja"]
                and "lote" not in _normalizar(self.userMessageText).split()):
            pedido["LoteGranja"] = ""

        # Granja dada de baja: se dice ya, antes de pedir el pienso (la validación de Samuel
        # también lo comprueba al final).
        farm = self._farm(pedido["Granja"])
        if farm and farm.get("Vigente") is False:
            codigo = pedido["Granja"]
            pedido["Granja"] = ""
            raise _PedidoNoListo(
                f"La granja {codigo} no está vigente. ¿Para qué granja es el pedido?",
                "Esa granja no está vigente. ¿Cuál es?",
                tarjeta=tarjetas.ERROR,
            )

        if not pedido["Lineas"]:
            # Opcional 5: después de reconocer la granja, su etapa, pienso y pendiente.
            raise _PedidoNoListo(
                f"{self._mensaje_granja(pedido['Granja'])} ¿Qué pienso quieres?",
                "¿Qué pienso quieres?",
                tarjeta=tarjetas.INFO,  # «qué toca»: etapa, pienso y pendiente
            )

        piensos = self._brain("get_piensos").get("piensos") or []
        silos = self._brain("get_farm_silos", pedido["Granja"]).get("silos") or []
        for i, linea in enumerate(pedido["Lineas"]):
            if not linea["Pienso"]:
                raise _PedidoNoListo("¿Qué pienso quieres?", "¿Qué pienso?")
            pienso_texto = linea["Pienso"]
            try:
                linea["Pienso"] = self._resolver(
                    "pienso", pienso_texto, piensos, f"Lineas[{i}].Pienso",
                    f'No encuentro el pienso "{pienso_texto}". ¿Cuál es?',
                )
            except _PedidoNoListo as falta:
                if not falta.pendiente:
                    linea["Pienso"] = ""
                raise
            if not linea["LineasPienso"]:
                raise _PedidoNoListo(
                    f"¿Cuántos kilos de {linea['Pienso']} y en qué silo?",
                    "¿Cuántos kilos y en qué silo?",
                )
            for j, lp in enumerate(linea["LineasPienso"]):
                # El silo se comprueba antes que los kilos: «silo 7» en una granja de 2 silos
                # se rechaza ya, no un mensaje después (lo vio Luca en el reloj).
                if lp["Silo"]:
                    silo_texto = lp["Silo"]
                    try:
                        lp["Silo"] = self._resolver(
                            "silo", silo_texto, silos, f"Lineas[{i}].LineasPienso[{j}].Silo",
                            f'La granja no tiene el silo "{silo_texto}". ¿Cuál es?',
                        )
                    except _PedidoNoListo as falta:
                        if falta.pendiente:
                            raise
                        lp["Silo"] = ""
                        raise self._silo_no_encontrado(pedido["Granja"], silo_texto, silos)
                kilos = _parse_kilos(lp["Kilos"])
                if kilos is None:
                    raise _PedidoNoListo(
                        f"¿Cuántos kilos de {linea['Pienso']}?", "¿Cuántos kilos?",
                    )
                if kilos <= 0:
                    lp["Kilos"] = ""
                    raise _PedidoNoListo(
                        "Los kilos tienen que ser más de cero. ¿Cuántos?", "¿Cuántos kilos?",
                        tarjeta=tarjetas.ERROR,
                    )
                lp["Kilos"] = str(kilos)
                if not lp["Silo"]:
                    raise _PedidoNoListo(
                        f"¿En qué silo van los {kilos} kg de {linea['Pienso']}?", "¿En qué silo?",
                    )

        try:
            pedido["FechaPedido"] = self._fecha_entrega(pedido["FechaPedido"])
        except _PedidoNoListo:
            pedido["FechaPedido"] = ""
            raise
        return pedido

    def _granja_no_encontrada(self, texto):
        """Primera vez: «No encuentro la granja X». Si se repite, la lista de las vigentes:
        en el reloj se repetía la misma pregunta seis veces sin dar ninguna pista."""
        pendiente = self._pendiente_prev or {}
        veces = int(pendiente.get("no_encontrada") or 0) if pendiente.get("campo") == "Granja" else 0
        # Sin candidatos: con 9 granjas, «la octava» sería la 0009 y no la 0008. Se contesta
        # con el número o el nombre, y lo resuelve el matching de siempre.
        nuevo = {"campo": "Granja", "candidatos": [], "no_encontrada": veces + 1}
        if not veces:
            return _PedidoNoListo(
                f'No encuentro la granja "{texto}". ¿Cuál es? Dime su número o su nombre.',
                "No encuentro esa granja. ¿Cuál es?",
                pendiente=nuevo,
                tarjeta=tarjetas.ERROR,
            )
        vigentes = [f for f in self._farms() if f.get("Vigente") is not False]
        lista = ", ".join(f"{f.get('Granja')} {f.get('Nombre')}" for f in vigentes)
        return _PedidoNoListo(
            f'Tampoco encuentro "{texto}". Tus granjas son: {lista}. Dime el número.',
            "No la encuentro. Te enseño tus granjas. Dime el número.",
            pendiente=nuevo,
            tarjeta=tarjetas.ELIGE,
        )

    def _silo_no_encontrado(self, granja, texto, silos):
        """«El Robledal no tiene el silo 3. Tiene los silos 1 y 2. ¿En cuál van?»"""
        codigos = sorted({str(s.get("Silo")) for s in silos if s.get("Silo") not in (None, "")},
                         key=lambda c: (len(c), c))
        nombre = self._nombre_granja(granja)
        # El LLM a veces copia «silo 3» (o «siglo 3») entero: sin esto salía
        # «no tiene el silo "silo 3"».
        texto = re.sub(r"^\s*(?:el\s+)?(?:silo|siglo|sitja)s?\s+", "", str(texto or ""),
                       flags=re.IGNORECASE).strip() or texto
        if not codigos:
            return _PedidoNoListo(f'{nombre} no tiene el silo "{texto}". ¿En qué silo van?',
                                  "Ese silo no existe. ¿En cuál van?", tarjeta=tarjetas.ERROR)
        tiene = f"el silo {codigos[0]}" if len(codigos) == 1 else f"los silos {self._lista(codigos)}"
        return _PedidoNoListo(
            f'{nombre} no tiene el silo "{texto}". Tiene {tiene}. ¿En cuál van?',
            f"Ese silo no existe. Tiene {tiene}.",
            tarjeta=tarjetas.ERROR,
        )

    def _fecha_entrega(self, fecha_texto):
        """Opcional 6: fecha de entrega en YYYYMMDD.

        - Sin fecha: la calcula opcionales.fecha_entrega (corte a las 13:00, días laborables).
        - Con fecha: si ya pasó («el día 25» cuando hoy es 28), la siguiente vez que haya un día
          25; si cae en fin de semana, al lunes (o martes si son más de las 13:00).
        """
        if not fecha_texto:
            return opcionales.formato_fecha(opcionales.fecha_entrega())
        # F2-13: el prompt pide YYYYMMDD, pero el LLM a veces escribe 2026-12-05 o 05/12/2026 y
        # salía «No entiendo la fecha de entrega» en vez del resumen.
        iso = re.fullmatch(r"\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\s*", fecha_texto)
        europea = re.fullmatch(r"\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*", fecha_texto)
        if iso or europea:
            anio, mes, dia = iso.groups() if iso else europea.groups()[::-1]
            fecha_texto = f"{anio}{int(mes):02d}{int(dia):02d}"
        try:
            pedida = datetime.strptime(fecha_texto, "%Y%m%d").date()
        except ValueError:
            raise _PedidoNoListo("No entiendo la fecha de entrega. ¿Qué día?", "¿Qué día de entrega?",
                                 tarjeta=tarjetas.ERROR)
        if pedida < opcionales.ahora_espana().date():
            pedida = opcionales.fecha_desde_dia(pedida.day)
            if pedida is None:
                raise _PedidoNoListo("Esa fecha ya ha pasado. ¿Qué día quieres la entrega?",
                                     "¿Qué día de entrega?", tarjeta=tarjetas.ERROR)
        return opcionales.formato_fecha(opcionales.ajustar_fecha(pedida))

    def _farm(self, codigo):
        for farm in self._farms():
            if farm.get("Granja") == codigo:
                return farm
        return None

    def _mensaje_granja(self, codigo):
        """«Los Almendros: etapa 2, pienso CC-21, pendiente 2900 kg.» (o lo básico si falla)."""
        farm = self._farm(codigo) or {"Granja": codigo, "Nombre": codigo}
        try:
            programa = self._brain("get_farm_program", codigo).get("program") or {}
            return opcionales.mensaje_granja(farm, programa)
        except Exception:
            if self.logger:
                self.logger.exception("[PedidoPienso] No se pudo preparar el mensaje de la granja")
            return f"Granja {farm.get('Nombre') or codigo}."

    @staticmethod
    def _canon(pedido):
        """Forma comparable de un pedido para saber si cambió desde el resumen."""
        lineas = []
        for linea in pedido.get("Lineas") or []:
            for lp in linea.get("LineasPienso") or []:
                lineas.append((str(linea.get("Pienso")), str(lp.get("Silo")), _parse_kilos(lp.get("Kilos"))))
        return (
            str(pedido.get("Granja") or ""),
            str(pedido.get("LoteGranja") or ""),
            str(pedido.get("FechaPedido") or ""),
            str(pedido.get("Observaciones") or "").strip(),
            tuple(sorted(lineas)),
        )

    def _resumen(self, pedido):
        partes = []
        total = 0
        for linea in pedido["Lineas"]:
            repartos = []
            for lp in linea["LineasPienso"]:
                kilos = _parse_kilos(lp["Kilos"]) or 0
                total += kilos
                repartos.append(f"{kilos} kg silo {lp['Silo']}")
            partes.append(f"{linea['Pienso']}: {', '.join(repartos)}")
        fecha = pedido["FechaPedido"]
        fecha_txt = self._fecha_txt(fecha)
        nombre = self._nombre_granja(pedido["Granja"])
        trozos = self._trozos(pedido)
        if len(trozos) > 1:
            # Opcional 2: «Son 40000 kg: haré 2 pedidos de 20000 kg.»
            texto = (
                f"Granja {pedido['Granja']} {nombre}, lote {pedido['LoteGranja']}, entrega {fecha_txt}. "
                f"Son {total} kg: haré {len(trozos)} pedidos de {self._kilos_trozos(trozos)} kg. "
                f"{'. '.join(partes)}."
            )
            voz = f"Son {total} kilos para {nombre}, en {len(trozos)} pedidos. ¿Lo confirmo?"
        else:
            texto = (
                f"Granja {pedido['Granja']} {nombre}, lote {pedido['LoteGranja']}, entrega {fecha_txt}. "
                f"{'. '.join(partes)}. Total {total} kg."
            )
            voz = f"Pedido de {total} kilos para {nombre}. ¿Lo confirmo?"
        if pedido.get("Observaciones"):
            texto += f" Obs: {pedido['Observaciones']}."
        # Opcional 2: si ya se creó algún trozo de un pedido dividido, que el granjero lo sepa.
        creados = self.chatGPTResponse.get("ModelParms", {}).get("PedidosCreados") or []
        ids = [c.get("PedidoId") for c in creados if isinstance(c, dict) and c.get("PedidoId") is not None]
        if ids:
            ya = (f"Ya está creado el pedido {ids[0]}." if len(ids) == 1
                  else f"Ya están creados los pedidos {self._lista(ids)}.")
            texto = f"{ya} {texto}"
            voz = f"{ya} {voz}"
        texto += " ¿Confirmo?"
        return texto, voz

    # ------------------------------------------------------------------
    # processResponse: efectos reales
    # ------------------------------------------------------------------

    def processResponse(self):
        model_parms = self.chatGPTResponse["ModelParms"]
        if self.accion == "ruido":  # ya contestado en validateResponse; nada que hacer en Brain
            return

        if self.accion == "exit":
            previo = self._pedido_prev()
            ids = self._ids_creados()
            ultimo = self._ultimo_creado()
            if ultimo and not ids:
                # La conversación sigue tras crear: «no se ha pedido nada» sería mentira.
                ya = self._texto_ultimo_creado(ultimo)
                if previo and self._tiene_datos(previo):
                    self.set_message(f"Salgo. Lo último no lo he pedido; {ya} sí está creado.",
                                     "Salgo. Lo último no lo he pedido.", tarjetas.OK)
                else:
                    self.set_message(f"Salgo. {ya[0].upper()}{ya[1:]} está creado.", "Vale, salgo.",
                                     tarjetas.OK)
            elif ids:
                # Issue #43: un trozo de un pedido dividido ya existe en Brain. «No se ha pedido
                # nada» sería mentira: el granjero tiene que saberlo.
                ya = self._ya_creados(ids)
                self.set_message(f"Salgo. Ojo: {ya[0].lower()}{ya[1:]}; el resto no.",
                                 f"Salgo. {ya}.", tarjetas.INFO)
            elif previo and self._tiene_datos(previo):
                self.set_message("Pedido cancelado. No se ha pedido nada.",
                                 "Cancelado. No he pedido nada.", tarjetas.OK)
            else:  # no había ningún pedido empezado: «cancelado» no tiene sentido
                self.set_message("Salgo. No se ha pedido nada.", "Vale, salgo.", tarjetas.OK)
            self.end_conversation()
            return

        if self.accion == "otro_agente":
            # Brain elige agente con el mensaje siguiente: hay que repetir la frase.
            inicio = ("Vale, dejo el pedido."
                      if self._prev_parms().get("CambioAgente") or getattr(self, "_deja_pedido", False)
                      else "Esto es para pedidos de pienso.")
            voz_inicio = ""
            ids = self._ids_creados()
            if ids:  # issue #43: igual que al salir
                ya = self._ya_creados(ids)
                inicio += f" Ojo: {ya[0].lower()}{ya[1:]}; el resto no."
                voz_inicio = f"{ya}. "
            self.set_message(
                f"{inicio} Dime otra vez lo del recordatorio y te atiende el agente de "
                "recordatorios.",
                f"{voz_inicio}Dime otra vez lo del recordatorio.",
            )
            self.end_conversation()
            return

        if self.accion == "info":
            self.handle_info_state(model_parms["Estado"])
            return

        if self.accion != "create":
            return

        pedido = model_parms.get("PedidoValidado")
        if model_parms.get("Estado") != "PP_CREATE" or model_parms.get("Validado") != "Si" or not pedido:
            # No debería pasar: validateResponse solo pone accion=create con todo validado.
            model_parms["Estado"] = "PP_CAPTURE"
            self.set_message("Falta revisar el pedido. ¿Lo repasamos?", "Falta revisar el pedido.",
                             tarjetas.ERROR)
            return

        trozos = self._trozos(pedido)
        if len(trozos) > 1:
            self._crear_trozos(trozos, model_parms)
            return

        try:
            resultado = self.createPedido(pedido)
            pedido_id = (resultado.get("pedido") or {}).get("pedido_id")
            if pedido_id is None:
                raise ValueError(f"Brain no devolvió pedido_id: {resultado}")
        except Exception:
            if self.logger:
                self.logger.exception("[PedidoPienso] No se pudo crear el pedido")
            model_parms["Estado"] = "PP_CONFIRM"
            self.set_message(
                "No he podido crear el pedido. No lo des por hecho. ¿Lo intento otra vez?",
                "No he podido crearlo. ¿Lo intento otra vez?",
                tarjetas.ERROR,
            )
            return

        creado = resultado["pedido"]
        kilos = creado.get("kilos_totales")
        kilos_txt = f"{int(kilos)} kg" if isinstance(kilos, (int, float)) else ""
        self._log("Pedido creado: %s", creado)
        self._despues_de_crear(resultado, [pedido_id], pedido,
                               f"Pedido {pedido_id} creado. {kilos_txt}".strip(),
                               f"Pedido {pedido_id} creado.")

    # Tras crear, la conversación sigue abierta (decisión 2026-11-29-no-cerrar-tras-crear): así lo
    # siguiente («¿Qué es el Robledal?», otro pedido) va a este agente y no a la charla de Brain.
    SIGUE_TRAS_CREAR = "¿Algo más? Di salir para terminar."

    def _despues_de_crear(self, resultado, ids, pedido, texto, voz):
        """Anuncia lo creado y deja el estado vacío, con UltimoCreado para avisar si se pide otro
        igual. Con el estado vacío, un «sí» después no puede crear nada: crear exige que el
        mensaje anterior fuera el resumen (PP_CONFIRM con PedidoValidado)."""
        if self.should_end_conversation_after_create(resultado):
            self.set_message(texto, voz, tarjetas.OK)
            self.end_conversation()
            return
        self.set_message(f"{texto}\n{self.SIGUE_TRAS_CREAR}", f"{voz} ¿Algo más?", tarjetas.OK)
        nuevo = self.build_default_state()
        nuevo["ModelParms"]["UltimoCreado"] = {"Ids": [str(i) for i in ids],
                                               "Clave": self._clave_trozo(pedido)}
        nuevo["Message_text"] = self.chatGPTResponse["Message_text"]
        nuevo["Message_voice"] = self.chatGPTResponse["Message_voice"]
        self.chatGPTResponse = nuevo

    def _ultimo_creado(self):
        """Lo último creado en esta conversación ({"Ids", "Clave"}) o None."""
        for parms in (self.chatGPTResponse.get("ModelParms"), self._prev_parms()):
            ultimo = parms.get("UltimoCreado") if isinstance(parms, dict) else None
            if isinstance(ultimo, dict) and ultimo.get("Ids"):
                return ultimo
        return None

    def _texto_ultimo_creado(self, ultimo):
        ids = ultimo["Ids"]
        return f"el pedido {ids[0]}" if len(ids) == 1 else f"los pedidos {self._lista(ids)}"

    def validatePedido(self, pedido):
        """Reglas de negocio: las aplica validaciones.validar_pedido (Samuel).

        Devuelve {"ok", "errores", "pregunta", "lotes_candidatos", "pedido_normalizado"}.
        Si pasa de 27000 kg (opcional 2) se valida entero para dividirlo, y el resultado
        lleva también `pedidos` con los trozos.
        """
        if _validar_pedido_real and self._total_kilos(pedido) > opcionales.KILOS_MAX:
            return _validar_pedido_real(copy.deepcopy(pedido), self.brain_api, dividir=True)
        return _validar_pedido(copy.deepcopy(pedido), self.brain_api)

    # ------------------------------------------------------------------
    # Opcional 2: pedidos de más de 27000 kg en varios pedidos
    # ------------------------------------------------------------------

    @staticmethod
    def _total_kilos(pedido):
        return sum(_parse_kilos(lp.get("Kilos")) or 0
                   for linea in pedido.get("Lineas") or [] for lp in linea.get("LineasPienso") or [])

    def _trozos(self, pedido):
        """Pedidos que se crearán para `pedido`. dividir_pedido siempre reparte igual el mismo
        pedido, así que el resumen, la validación y la creación ven los mismos trozos."""
        if self._total_kilos(pedido) <= opcionales.KILOS_MAX:
            return [pedido]
        return opcionales.dividir_pedido(pedido)

    def _kilos_trozos(self, trozos):
        """«20000» si todos pesan igual; si no, «18001, 18000 y 18000»."""
        kilos = [str(self._total_kilos(t)) for t in trozos]
        if len(set(kilos)) == 1:
            return kilos[0]
        return self._lista(kilos)

    def _clave_trozo(self, trozo):
        return json.dumps(self._canon(trozo), ensure_ascii=False)

    def _claves_trozos(self, trozos):
        # La posición va en la clave: dos trozos pueden ser iguales (60000 kg en un silo son
        # 3 de 20000) y cada uno es un pedido distinto que hay que crear.
        return [f"{n}/{len(trozos)} {self._clave_trozo(t)}" for n, t in enumerate(trozos, 1)]

    def _crear_trozos(self, trozos, model_parms):
        """Crea los trozos uno a uno. Los ya creados (PedidosCreados) no se repiten.

        Si uno falla: no se anuncia éxito, se dice qué se creó, se sigue en PP_CONFIRM y
        se guarda lo creado. Solo se cierra la conversación cuando están todos.
        """
        creados = [c for c in model_parms.get("PedidosCreados") or [] if isinstance(c, dict)]
        hechos = {c.get("Clave"): c.get("PedidoId") for c in creados}
        ids = []
        for numero, (trozo, clave) in enumerate(zip(trozos, self._claves_trozos(trozos)), 1):
            if clave in hechos:
                ids.append(hechos[clave])
                continue
            try:
                resultado = self.createPedido(trozo)
                pedido_id = (resultado.get("pedido") or {}).get("pedido_id")
                if pedido_id is None:
                    raise ValueError(f"Brain no devolvió pedido_id: {resultado}")
            except Exception:
                if self.logger:
                    self.logger.exception("[PedidoPienso] No se pudo crear el pedido %s de %s",
                                          numero, len(trozos))
                model_parms["Estado"] = "PP_CONFIRM"
                if creados:
                    model_parms["PedidosCreados"] = creados
                if ids:
                    hecho = (f"Creado el pedido {ids[0]}." if len(ids) == 1
                             else f"Creados los pedidos {self._lista(ids)}.")
                    self.set_message(f"{hecho} El {numero} ha fallado. ¿Lo intento otra vez?",
                                     f"El pedido {numero} ha fallado. ¿Lo intento otra vez?",
                                     tarjetas.ERROR)
                else:
                    self.set_message("No he podido crear el pedido. No lo des por hecho. "
                                     "¿Lo intento otra vez?",
                                     "No he podido crearlo. ¿Lo intento otra vez?", tarjetas.ERROR)
                return
            self._log("Pedido %s de %s creado: %s", numero, len(trozos), resultado.get("pedido"))
            creados.append({"Clave": clave, "PedidoId": pedido_id})
            model_parms["PedidosCreados"] = creados
            ids.append(pedido_id)

        total = sum(self._total_kilos(t) for t in trozos)
        # El pedido entero (no los trozos) es lo que se compara si luego se pide otro igual.
        pedido = self.chatGPTResponse["ModelParms"].get("PedidoValidado") or {}
        self._despues_de_crear({"pedidos": ids}, ids, pedido,
                               f"Creados {len(ids)} pedidos: {self._lista(ids)}. Total {total} kg.",
                               f"Creados {len(ids)} pedidos.")

    @staticmethod
    def _lista(valores):
        valores = [str(v) for v in valores]
        return valores[0] if len(valores) == 1 else ", ".join(valores[:-1]) + " y " + valores[-1]

    def handle_info_state(self, estado):
        """Opcional 1: consultas. Solo leen de Brain; nunca crean ni cambian el pedido."""
        model_parms = self.chatGPTResponse["ModelParms"]
        model_parms["Validado"] = "No"
        pedidos = model_parms.get("Pedido") or []
        pedido = pedidos[0] if pedidos else None
        previo = self._pedido_prev()
        # Granja por la que pregunta: la que acaba de decir (el LLM la pone en el pedido) o la
        # del pedido en curso.
        # (Copia del previo: _granja_de_consulta escribe en él y el pedido en curso no se toca.)
        fuente = pedido if pedido and pedido.get("Granja") else copy.deepcopy(previo)
        if previo and previo.get("Granja") and self._numero_es_de_silo():
            # «¿Y cuánto cabe en el 2?»: si el LLM pone el 2 de granja, manda la de antes.
            fuente = copy.deepcopy(previo)
        if previo and self._tiene_datos(previo):
            # La consulta no cambia el pedido en curso: preguntar por los silos de la granja 9
            # a mitad de un pedido de la 0001 dejaba el pedido en la 0009 (auditoría, bug 2).
            model_parms["Pedido"] = [previo]
            model_parms["Estado"] = "PP_CAPTURE"
            # Ni la pregunta que estaba pendiente («¿Qué lote? 02 o 03»): tras «¿qué llevo?» se
            # perdía y el «el 3» siguiente ya no elegía el lote (prueba P26 del reloj).
            pendiente_prev = self._prev_parms().get("Pendiente")
            if isinstance(pendiente_prev, dict) and "Pendiente" not in model_parms:
                model_parms["Pendiente"] = copy.deepcopy(pendiente_prev)
        else:
            # Después de la consulta se sigue donde estaba: con pedido a medias, capturando.
            model_parms["Estado"] = "PP_CAPTURE" if pedido and self._tiene_datos(pedido) else "PP_WAITING_REQUEST"

        try:
            if estado == "PP_INFO_PIENSOS":
                piensos = self._brain("get_piensos").get("piensos") or []
                codigo = self._granja_de_consulta(fuente)
                if codigo:
                    farm = self._farm(codigo) or {"Granja": codigo, "Nombre": codigo}
                    programa = self._brain("get_farm_program", codigo).get("program") or {}
                    self.set_message(opcionales.piensos_de_granja(farm, programa, piensos),
                                     f"Te muestro los piensos de {self._nombre_granja(codigo)}.",
                                     tarjetas.INFO)
                else:
                    self.set_message(f"Piensos: {opcionales.listar_piensos(piensos)}.",
                                     "Te muestro los piensos en pantalla.", tarjetas.INFO)
            elif estado == "PP_INFO_FARMS":
                granjas = self._brain("get_farms", True).get("farms") or []
                self.set_message(f"Granjas: {opcionales.listar_granjas(granjas)}.",
                                 "Te muestro las granjas en pantalla.", tarjetas.INFO)
            elif estado == "PP_INFO_PEDIDO":
                validado = self._prev_parms().get("PedidoValidado")
                if isinstance(validado, dict) and self._texto(self._prev_parms().get("Estado")) == "PP_CONFIRM":
                    # Se vuelve a enseñar el mismo resumen: seguimos esperando su «sí».
                    model_parms["Pedido"] = [validado]
                    model_parms["PedidoValidado"] = validado
                    model_parms["Estado"] = "PP_CONFIRM"
                    model_parms["Validado"] = "Si"
                    texto, voz = self._resumen(validado)
                    self.set_message(texto, voz, tarjetas.CONFIRMA)
                elif previo and previo.get("Granja"):
                    # Prueba P26 del reloj: decía «aún sin completar. ¿Qué falta?» y le
                    # preguntaba al granjero lo que tenía que decirle el reloj.
                    nombre = self._nombre_granja(previo["Granja"])
                    lineas = self._lineas_txt(previo)
                    falta = self._falta_txt(self._prev_parms().get("Pendiente"))
                    texto = f"Llevas un pedido para {nombre}"
                    texto += f": {lineas}." if lineas else ", sin piensos todavía."
                    texto += f" {falta}" if falta else " Aún no está completo."
                    self.set_message(texto, f"Llevas un pedido para {nombre}. {falta or 'Sigue.'}",
                                     tarjetas.INFO)
                else:
                    self.set_message("Aún no hay un pedido completo. ¿Para qué granja es?",
                                     "Aún no hay pedido. ¿Para qué granja?")
            else:  # PP_INFO_SILOS / PP_INFO_PROGRAM: hacen falta los datos de una granja
                codigo = self._granja_de_consulta(fuente)
                if not codigo:
                    self.set_message("¿De qué granja?", "¿De qué granja?")
                    return
                nombre = self._nombre_granja(codigo)
                if estado == "PP_INFO_SILOS":
                    silos = self._brain("get_farm_silos", codigo).get("silos") or []
                    uno = self._silo_preguntado(silos)
                    if uno:
                        # «¿Y cuánto cabe en el 2?»: solo ese silo, que en el reloj se lee mejor.
                        kilos = int(float(uno.get("Capacidad") or 0))
                        self.set_message(f"El silo {uno['Silo']} de {nombre} admite {kilos} kg.",
                                         f"En el silo {uno['Silo']} caben {kilos} kilos.", tarjetas.INFO)
                    else:
                        self.set_message(f"Silos de {nombre}: {opcionales.listar_silos(silos)}.",
                                         f"Te muestro los silos de {nombre}.", tarjetas.INFO)
                else:
                    programa = self._brain("get_farm_program", codigo).get("program") or {}
                    self.set_message(
                        f"{self._mensaje_granja(codigo)} {opcionales.listar_programa(programa)}.",
                        f"Te muestro el programa de {nombre}.",
                        tarjetas.INFO,
                    )
        except _PedidoNoListo as falta:
            self.set_message(falta.texto, falta.voz, falta.tarjeta)
        except Exception:
            if self.logger:
                self.logger.exception("[PedidoPienso] Error en la consulta %s", estado)
            self.set_message("No puedo consultar los datos ahora. Prueba otra vez.",
                             "No puedo consultarlo ahora.", tarjetas.ERROR)

    _NUMERO_SUELTO = r"(?:\d+|" + "|".join(sorted(set(_NUMEROS) - {"un", "una"}, key=len, reverse=True)) + r")"

    def _numero_es_de_silo(self):
        """«¿Y cuánto cabe en el 2?»: el número habla de un silo, no de otra granja.

        Visto con el LLM real: tras ver los silos de la 0009, el «2» llegaba como granja y
        enseñaba los silos de la 0002. Cuenta como silo si dice «silo» o «el/del N» y no dice
        «granja» ni «la N» («¿y la 9?» sí cambia de granja).
        """
        frase = _normalizar(self.userMessageText)
        if re.search(r"\bgranjas?\b|\bla\s+" + self._NUMERO_SUELTO + r"\b", frase):
            return False
        return bool(re.search(r"\b(?:silos?|siglos?|sitjas?)\b|\b(?:el|del)\s+" + self._NUMERO_SUELTO + r"\b",
                              frase))

    def _silo_preguntado(self, silos):
        """El silo concreto por el que pregunta («cuánto cabe en el 2», «el silo 3»), o None."""
        if not self._numero_es_de_silo():
            return None
        frase = _normalizar(self.userMessageText)
        m = re.search(r"\b(?:silos?|siglos?|sitjas?|el|del)\s+(" + self._NUMERO_SUELTO + r")\b", frase)
        if not m:
            return None
        numero = _NUMEROS.get(m.group(1), m.group(1))
        for silo in silos:
            if str(silo.get("Silo", "")).lstrip("0") == numero.lstrip("0"):
                return silo
        return None

    def _granja_de_consulta(self, pedido):
        """Código de la granja por la que pregunta (la que acaba de decir o la del pedido en curso)."""
        # Primero la frase del usuario: con el LLM real, «qué silos tiene la granja 9» a mitad
        # de un pedido de la 0002 llegaba con la 0002 en el pedido y enseñaba sus silos.
        try:
            dicha = _matching.resolver_granja(self.userMessageText, self._farms())
        except Exception:
            dicha = None
        # Pero un número de silo no cambia la granja que ya se sabe (ver _numero_es_de_silo).
        if self._numero_es_de_silo() and (pedido or {}).get("Granja"):
            dicha = None
        if dicha and dicha.get("estado") == "ok" and dicha.get("valor"):
            if pedido is not None:
                pedido["Granja"] = str(dicha["valor"])
            return str(dicha["valor"])
        texto = (pedido or {}).get("Granja") or ""
        if not texto:
            return None
        codigo = self._resolver("granja", texto, self._farms(), "Granja",
                                f'No encuentro la granja "{texto}". ¿Cuál es?')
        pedido["Granja"] = codigo  # solo se guarda si no había pedido en curso (ver arriba)
        return codigo

    def createPedido(self, pedido):
        """Aplana Lineas -> lines y crea el pedido en Brain. Lanza excepción si falla."""
        lines = []
        for linea in pedido["Lineas"]:
            for lp in linea["LineasPienso"]:
                lines.append({
                    "pienso": linea["Pienso"],
                    "kilos": _parse_kilos(lp["Kilos"]),
                    "silo": str(lp["Silo"]),
                })
        self._log("create_pedido granja=%s lote=%s fecha=%s lines=%s",
                  pedido["Granja"], pedido["LoteGranja"], pedido["FechaPedido"], lines)
        return self.brain_api["create_pedido"](
            granja=pedido["Granja"],
            fecha_pedido=pedido["FechaPedido"],
            lote_granja=pedido["LoteGranja"],
            lines=lines,
            metadata={"origen": "reloj", "agente": self.AGENT_NAME},
            observaciones=pedido.get("Observaciones", ""),
        )

    def should_end_conversation_after_create(self, created_result):
        # No se cierra al crear (docs/decisiones/2026-11-29-no-cerrar-tras-crear.md): si se
        # cerrara, Brain volvería a elegir agente con la frase siguiente y las consultas sueltas
        # se las queda él (F2-09). Un «sí» repetido no crea dos veces: el estado queda vacío.
        return False

    def set_message(self, message_text, message_voice=None, tarjeta=None):
        """tarjeta: tarjetas.INFO/ELIGE/CONFIRMA/OK/ERROR o None ([SIGO], página tranquila).

        La etiqueta no se guarda en el estado: se pone solo en `reply` (build_result).
        """
        self.chatGPTResponse["Message_text"] = tarjetas.quitar(message_text)
        self.chatGPTResponse["Message_voice"] = tarjetas.quitar(message_voice or message_text)
        self._tarjeta = tarjeta

    def _evitar_bucle(self):
        """F2-13: si el reloj iba a repetir lo mismo que en el mensaje anterior, se dice qué se
        espera con un ejemplo y «di salir para terminar» (PedidoPienso/bucles.py). Solo cambia
        el texto; el estado y el pedido siguen igual. No en las consultas (repetir la lista es
        la respuesta), ni con ruido (ya avisa), ni al cerrar."""
        estado = str((self.chatGPTResponse.get("ModelParms") or {}).get("Estado") or "")
        if (self.delete_conversation_requested or self.accion in ("ruido", "info")
                or estado in self.INFO_STATES or estado in self.EXIT_STATES):
            return
        nuevo = bucles.orientar(self.chatGPTResponse.get("Message_text"),
                                self.chatGPTResponse.get("Message_voice"),
                                self._texto_anterior, bucles.pista_pienso)
        if nuevo:
            self.chatGPTResponse["Message_text"], self.chatGPTResponse["Message_voice"] = nuevo

    def build_result(self):
        self._evitar_bucle()
        # UltimoCreado sigue mientras la conversación siga abierta (el LLM no lo copia).
        parms = self.chatGPTResponse.get("ModelParms")
        ultimo = self._prev_parms().get("UltimoCreado")
        if (isinstance(parms, dict) and isinstance(ultimo, dict) and "UltimoCreado" not in parms
                and not self.delete_conversation_requested):
            parms["UltimoCreado"] = ultimo
        reply_text = tarjetas.quitar(self.chatGPTResponse.get("Message_text") or "").strip()
        reply_voice = tarjetas.quitar(self.chatGPTResponse.get("Message_voice") or reply_text).strip()
        result = {
            # Sin tarjeta propia, [SIGO]: el reloj distingue así lo nuestro de Brain charlando.
            "reply": tarjetas.poner(reply_text or "No tengo una respuesta valida ahora mismo.",
                                    self._tarjeta or tarjetas.SIGO),
            "voice_reply": reply_voice or reply_text,
            "delete_conversation": self.delete_conversation_requested,
            "agent_state": self.chatGPTResponse,
        }
        historial.registrar(
            self.AGENT_NAME, self.payload, result,
            llm=self._llm_original, nombres=self._nombres_para_historial(),
        )
        return result

    def _nombres_para_historial(self):
        """Nombres de granjas y piensos que ya se pidieron a Brain en este mensaje (sin
        llamadas nuevas), para que el historial de Telegram diga «Lleixa Colomé (34300)»."""
        granjas, piensos = {}, {}
        for clave, valor in self._cache.items():
            if not isinstance(valor, dict):
                continue
            if clave[0] == "get_farms":
                for farm in valor.get("farms") or []:
                    if isinstance(farm, dict) and farm.get("Granja") and farm.get("Nombre"):
                        granjas[str(farm["Granja"])] = str(farm["Nombre"])
            elif clave[0] == "get_piensos":
                for pienso in valor.get("piensos") or []:
                    if isinstance(pienso, dict) and pienso.get("Pienso") and pienso.get("Descripcion"):
                        piensos[str(pienso["Pienso"])] = str(pienso["Descripcion"])
        return {"granjas": granjas, "piensos": piensos}
