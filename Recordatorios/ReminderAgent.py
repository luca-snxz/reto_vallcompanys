import copy
import re
from datetime import datetime, time, timedelta

from PedidoPienso import ruido_voz  # ruido que la transcripción convierte en frases; «gracias» suelto
from PedidoPienso import bucles  # la misma respuesta dos veces seguidas: se orienta (F2-13)
from PedidoPienso import tarjetas  # [INFO] [ELIGE] [CONFIRMA] [OK] [ERROR] (investigación UX)
from Recordatorios import consultas, fechas
from PedidoPienso import historial  # registro local de cada mensaje y copia en Telegram (PedidoPienso/historial.py)

# El día de la semana va siempre escrito: «mañana» o «el 29» se confunden; «dom 29» no.
DIAS_CORTOS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

# Frases que, dichas solas, significan salir del agente (texto sin acentos ni signos).
RE_SALIR = re.compile(
    r"^(?:quiero |vamos a |me quiero )?"
    r"(?:salir|sal|salgo|terminar|termina|terminamos|acabar|adios|hasta luego|fin|"
    r"cancelar|cancela|cancelalo|olvidalo|dejalo|nada|nada mas|ya esta|volver|atras|"
    r"sortir|surt|prou|deixa ho|"
    # F2-13: faltaban estas (y en catalán «ja està», «adéu»).
    r"ja esta|adeu|fins despres|fins aviat|me voy|dejalo estar|acabamos|salut|"
    r"salud)"  # «salir» mal transcrito por Brain (prueba real del 29/11); solo como frase entera
    r"(?: por favor| del agente| de aqui| de recordatorios| gracias| muchas gracias)*$"
)
RE_SI = re.compile(
    r"^(?:(?:pues|bueno|y|ah) )?"
    r"(?:si+|vale|ok|okay|okey|confirmo|confirmar|confirmado|correcto|adelante|"
    r"de acuerdo|perfecto|hazlo|crealo|creala|venga|claro|exacto|eso es|dale|bien|"
    r"ponlo|ponla|ponmelo|ponmela|por supuesto|genial|estupendo|afirmativo|"
    r"me parece bien|esta bien|igualmente|"
    r"d acord|endavant|vinga|perfecte|correcte|fes ho|"
    r"confirma|confirmalo|confirmala|sip|clar)\b"  # F2-13: «confírmalo» no creaba
)
# F2-13: palabras de salir que nunca son un «sí» («vale, salir» creaba o cancelaba si el LLM no
# proponía REM_EXIT). Sin «cancela»: «vale, cancela» a «¿Cancelo el #12?» sí es cancelarlo.
RE_SALIR_NO_SI = re.compile(
    r"\b(?:salir|sal|salgo|sortir|surt|terminar|termina|adios|adeu|hasta luego|me voy|"
    r"dejalo|dejala|olvidalo|olvidala|deixa ho|prou)\b"
)
# F2-13: con estas, «quiero pedir pienso» deja el recordatorio a medias sin preguntar «¿Lo dejo?»
# («déjalo, quiero pedir pienso»). «sal» no está: «recuérdame echar sal» es la sal.
RE_DEJA = re.compile(
    r"\b(?:salir|sortir|terminar|dejalo|dejala|olvidalo|olvidala|deixa ho|cancela|cancelalo|cancelala)\b"
)
RE_NO = re.compile(r"^(?:no|nop|negativo|incorrecto|mal)\b")
# Palabras de salir dentro de una frase más larga («no, quiero salir»).
# Con estas, un «no» sí es salir («no, cancélalo», «déjalo, no quiero nada»): revisión de Luca.
RE_SALIR_PALABRA = re.compile(
    r"\b(?:salir|sal|salgo|terminar|termina|adios|hasta luego|"
    r"cancela|cancelar|cancelalo|cancelala|dejalo|dejala|olvidalo|olvidala|"
    r"no quiero (?:ningun|ninguno|nada)|no hace falta)\b"
)
# «¿Lo dejo?» -> «no hace falta»: no hace falta dejarlo, se sigue (límite 8 del log de Eric).
RE_NO_HACE_FALTA = re.compile(r"^(?:no\s+)?no hace falta\b")
# Cancelar un recordatorio YA creado («cancela el recordatorio 12», «borra la alarma»,
# «cancela el de regar»). «cancelar» a secas sigue siendo salir (regla 6).
RE_CANCELAR_UNO = re.compile(
    r"\b(?:cancela|cancelar|cancelame|anula|anular|borra|borrar|quita|quitar|elimina|eliminar)\w*\b"
    r".*\b(?:recordatorio|recordatorios|alarma|aviso|numero|el de|la de|lo de)\b"
)
# Respuesta a «¿Cancelo el #12?» que manda cancelar ESE: «bórralo», «quítalo ya», «borra ese»,
# «cancela el 12». Lo reconoce el código: que el LLM diga REM_CANCEL no basta (F2-03).
RE_ORDEN_CANCELAR = re.compile(
    r"^(?:cancela|borra|quita|elimina|anula)(?:lo|la|melo|mela)?"
    r"(?:\s+(?:ese|esa|eso|este|esta|ya|tambien|por favor|(?:(?:el|la)\s+)?(?:numero\s+)?\d+))*$"
)
# «Cancela ESTE recordatorio» mientras se está creando uno: es no crearlo (salir), no
# buscar uno ya creado para cancelarlo (auditoría).
RE_ESTE_RECORDATORIO = re.compile(
    r"\b(?:este|esta|ese|esa|el nuevo|la nueva)\s+(?:recordatorio|alarma|aviso)\b"
)
# Consultar («¿qué tengo mañana?», «¿qué recordatorios hay el viernes?», «¿tengo algo hoy?»).
# Anclada al principio: «recuérdame que tengo que regar» es crear, no consultar.
RE_CONSULTA = re.compile(
    r"^(?:y |oye |dime |a ver )*(?:"
    r"(?:que|cuales|cuantos|cuantas)(?: recordatorios| alarmas| avisos)? (?:tengo|hay)|"
    r"tengo (?:algo|algun|alguna|recordatorios|alarmas|avisos)|"
    # F2-13: «lista mis alarmas», «muéstrame los recordatorios», «dime mis recordatorios de
    # mañana»: antes dependía del LLM (con REM_WAITING_REQUEST contestaba «Dime qué
    # recordatorio quieres crear»).
    r"(?:lista(?:me)?|muestra(?:me)?|ensena(?:me)?|lee(?:me)?|repasa(?:me)?|dime|di|mira)"
    r"(?: todos| todas)? (?:mis|los|las) (?:recordatorios|alarmas|avisos)"
    r")\b"
)
# Pedir que se cree algo: con esto no es una consulta («tengo algo mañana a las 9,
# recuérdamelo» es crear, no listar).
# Solo órdenes: «¿qué tengo programado / apuntado mañana?» sigue siendo consultar.
RE_CREAR = re.compile(
    r"\b(?:recuerda(?:me|melo|lo)?|avisa(?:me|melo)?|apunta(?:me|lo)?|anota(?:me|lo)?|"
    r"pon(?:me|lo)?|crea(?:me|lo)?|programa(?:me|lo)?)\b"
)
# R1: lo que es del agente de PedidoPienso. Brain solo elige agente al empezar la conversación
# (GUIA_PARTICIPANTES.md, «Conversación y cambio de agente»): si no se cierra, el granjero que
# pide pienso se queda atrapado aquí. Lo decide el código con palabras clave, no el LLM.
# «grajas»: así escribió la voz «granjas» en el reloj (29/11, «Dime cuántas grajas tengo»).
# F2-13: «¿Qué piensas hay?» (así escribió la voz «¿qué piensos hay?», registro de Luca 01:08),
# «hacer un pedido» y en catalán «pinso», «sitja», «quilos de». «¿Qué piensas?» a secas no.
RE_OTRO_AGENTE = re.compile(
    r"\b(?:piensos?|kilos de|granjas?|grajas?|silos?|pinsos?|sitjas?|sitges|quilos de"
    r"|piensas (?:hay|ahi|tienes|tengo|tiene|puedo)|(?:hacer|haz|hazme) un pedido)\b"
)
# Con estas palabras sí es un recordatorio aunque hable de pienso («recuérdame pedir pienso
# mañana»). Mismas palabras que usa PedidoPienso para mandar al granjero aquí.
RE_ES_RECORDATORIO = re.compile(
    r"\b(?:recordatorios?|recuerdame|recuerdamelo|recordarme|recuerdes|recordar|acuerdate"
    r"|alarmas?|alertas?|avisos?|avisame|avisamelo|avisarme|avises"
    r"|despiertame|despertarme|despertador|temporizador)\b"
)
# Hablar del texto del aviso («que diga pedir pienso») tampoco es pedir pienso.
RE_HABLA_DEL_TEXTO = re.compile(r"\b(?:texto|mensaje|que diga|que ponga)\b")

# R6: en el resumen, qué frases cambian algo. Una frase suelta («te paso el plomo por
# whatsapp») no cambia el recordatorio validado aunque el LLM la meta en el texto.
RE_TONO = re.compile(r"\btono\b")
RE_OTRO_DIA = re.compile(r"\b(?:hoy|semana|(?:en|dentro de) (?:un|una|\d+) dias?)\b")
RE_CAMBIO_TEXTO = re.compile(
    r"\b(?:texto|mensaje|que diga|que ponga|que sea|pon|ponle|cambia\w*|corrige\w*|"
    r"en vez de|en lugar de|mejor|recuerda\w*|avisa\w*|llamalo|llamala|titulo|nombre|"
    r"sustituye\w*|reemplaza\w*)\b"
)

# Funcionalidad 3: mover o posponer uno que ya existe («pasa el de regar a las 10», «retrasa
# el de vacunar media hora»). Hace falta un verbo de mover y decir cuál.
_VERBOS_MOVER = (
    r"pasa|pasalo|pasala|mueve|muevelo|muevela|cambia|cambialo|cambiala|"
    r"retrasa|retrasalo|retrasala|atrasa|atrasalo|atrasala|pospon|posponlo|posponla|"
    r"aplaza|aplazalo|aplazala|adelanta|adelantalo|adelantala|"
    # Infinitivos y la 1.ª persona que escribe la voz («retraso el de regar media hora»,
    # prueba R24 del reloj, 29/11).
    r"retraso|atraso|adelanto|retrasar|atrasar|adelantar|aplazar|posponer|mover|cambiar"
)
RE_MOVER = re.compile(r"\b(?:" + _VERBOS_MOVER + r")\b")
# «Avísame cuando pasa el del gas mañana a las 10» lleva «pasa» y «el del», pero pide CREAR
# uno (fallo 1 del log de Eric). Con estos verbos no es mover, salvo que diga el número.
RE_PIDE_CREAR = re.compile(
    r"\b(?:recuerda(?:me|melo)|avisa(?:me|melo)|despiertame|apunta(?:me|melo)|anota(?:me|melo)"
    r"|ponme|creame)\b"
)
# Cuál: «el de regar», «la de las 9», «el 14», «el recordatorio 14», «#14».
RE_REF_CONCRETA = re.compile(
    r"\b(?:el|la|lo) del?\b"
    r"|\b(?:el|la) (?:numero |recordatorio )?#?(?:\d{1,4}|" + "|".join(fechas.NUMEROS) + r")\b"
    r"|\brecordatorio \d+|#\d+"
)
RE_REF_DE = re.compile(r"\b(?:el|la|lo) del?\b")
# Cambiar el tono o el texto de uno ya creado (límite 2 del log de Eric): «cambia el tono del
# de regar a tono 2», «cambia el texto del 12 por regar el huerto».
RE_TONO_NUEVO = re.compile(r"\s*\b(?:al?\s+|con\s+(?:el\s+)?)?(?:el\s+)?tono\s+(?:numero\s+)?(1|2|3|uno|dos|tres)\b")
RE_TEXTO_NUEVO_POR = re.compile(
    r"\b(?:texto|nombre|mensaje)\b.*?(?P<corte>\s(?:por|que diga|que ponga)\s+)(?P<nuevo>.+)$")
RE_TEXTO_NUEVO_A = re.compile(r"\b(?:texto|nombre|mensaje)\b.*?(?P<corte>\sa\s+)(?P<nuevo>.+)$")
_TONO_LETRA = {"uno": "1", "dos": "2", "tres": "3"}
RE_REF_GENERICA = re.compile(r"\b(?:el recordatorio|la alarma|el aviso)\b")
RE_MOVER_ID = re.compile(
    r"\b(?:" + _VERBOS_MOVER + r")\s+(?:el|la)\s+(?:numero\s+|recordatorio\s+)?#?(\d{1,4})\b"
)

# Respuesta a «¿Cuál cancelo?» / «¿Cuál muevo?» que no elige ninguno (prueba R21 del reloj,
# 29/11: «Ninguno.» volvía a enseñar la lista).
RE_NINGUNO = re.compile(
    r"^(?:pues |no,? )?(?:ninguno|ninguna|ningun|ni uno|nada|no)"
    r"(?: de (?:los|las) dos| de ellos| de ellas| de esos| de estos| de esas| de estas)?"
    r"(?: por favor| gracias)?$"
)
# Respuesta a «¿Cancelo el #12?» que pide otro sin decir cuál: «no, el otro», «la otra».
RE_EL_OTRO = re.compile(r"\b(?:el|la|lo) otr[oa]\b|\botr[oa] (?:recordatorio|alarma|aviso)\b")
# Respuesta a «¿Cuál cancelo?»: «el 12», «12», «el número 12».
RE_SOLO_NUMERO = re.compile(r"^(?:el |la )?(?:numero |recordatorio )?#?(\d+)$")
# Dudas en cualquier parte del mensaje: «vale, no, espera», «ok mejor no», «sí... para».
# «para» solo es duda si es la orden de parar («para», «para, no», «vale para»): en «sí, créalo
# para mañana» es una preposición y frenaba la creación (auditoría).
RE_DUDA = re.compile(
    r"\b(?:no|espera|esperate|para(?=\s*$|\s+(?:para|ya|espera|no)\b)|un momento|un segundo|"
    r"todavia|aun no|mejor no|ni hablar|de ninguna manera|nanai|"
    r"cambia|cambialo|cambiar|corrige|olvida)\b"
)


def normalizar_frase(texto):
    texto = fechas.quitar_acentos(texto)
    texto = re.sub(r"[^\w\s:]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


class ReminderAgent:
    AGENT_NAME = "Recordatorios"
    EXIT_STATES = {"REM_EXIT"}
    INFO_STATES = {"REM_INFO_LIST"}
    VALID_STATES = {
        "REM_WAITING_REQUEST",
        "REM_CAPTURE",
        "REM_CONFIRM",
        "REM_CREATE",
        "REM_INFO_LIST",
        "REM_CANCEL",
        "REM_EXIT",
    }
    VALID_TONES = {"tono1", "tono2", "tono3"}
    REMINDER_KEYS = ("ReminderId", "Texto", "Fecha", "Hora", "Tono")

    def __init__(self, payload, brain_api, logger=None):
        self.payload = payload or {}
        self.brain_api = brain_api
        self.logger = logger

        self.userMessageText = (self.payload.get("user_text") or "").strip()
        self.prevState = self.load_previous_state()
        self.chatGPTResponse = self.prevState
        self.delete_conversation_requested = False
        self.cancelar_id = ""             # id que se quiere cancelar en este mensaje
        self.cancelar_confirmado = False  # True solo tras «sí» a «¿Cancelo el #N?»
        self.id_del_llm = ""              # ReminderId que propuso el LLM (F2-13: solo vale si se dice)
        self.cancelar_excluir = ""        # «no, el otro»: el que se preguntó y no es (F2-13)
        self._tarjeta = None              # tarjeta del reloj para este mensaje (tarjetas.py)
        self._llm_original = None         # lo que propuso el LLM, antes de corregirlo (historial)
        self.prefijo = ""               # «No te he entendido.» delante del resumen (R6)
        self.repetir_tal_cual = False     # resumen restaurado: no se vuelve a avisar de duplicados
        self.mover = None                 # qué hacer en processResponse para mover uno (funcionalidad 3)
        # Lo último que dijo el reloj, antes de que cambio_de_agente toque prevState (bucles, F2-13).
        self.texto_anterior = (str(self.prevState.get("Message_text") or "")
                               if isinstance(self.payload.get("previous_state"), dict) else "")

    def end_conversation(self):
        """Solicita a Brain que elimine el contexto al terminar esta respuesta."""
        self.delete_conversation_requested = True

    def build_default_reminder(self):
        return {
            "ReminderId": "",
            "Texto": "",
            "Fecha": "",
            "Hora": "",
            "Tono": "tono1",
        }

    def build_default_state(self):
        return {
            "ModelName": self.AGENT_NAME,
            "ModelParms": {
                "Estado": "REM_WAITING_REQUEST",
                "Validado": "No",
                "Reminder": self.build_default_reminder(),
            },
            "Message_text": "Hola. Dime que recordatorio quieres crear o consultar.",
            "Message_voice": "Hola. Dime que recordatorio quieres crear o consultar.",
        }

    def load_previous_state(self):
        previous_state = self.payload.get("previous_state")
        if not isinstance(previous_state, dict):
            return self.build_default_state()

        if str(previous_state.get("ModelName") or "").strip() != self.AGENT_NAME:
            return self.build_default_state()

        return previous_state

    def set_llm_response(self, llm_response):
        # Copia intacta para el historial, antes de que el código la corrija.
        self._llm_original = copy.deepcopy(llm_response)
        self.chatGPTResponse = llm_response

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    def ahora(self):
        """Instante actual. Se separa en un método para poder fijarlo en los tests."""
        return datetime.now()

    def log(self, mensaje, *args):
        if self.logger:
            self.logger.info("[Recordatorios] " + mensaje, *args)

    def prev_parms(self):
        parms = self.prevState.get("ModelParms")
        return parms if isinstance(parms, dict) else {}

    def prev_reminder(self):
        reminder = self.prev_parms().get("Reminder")
        base = self.build_default_reminder()
        if isinstance(reminder, dict):
            base.update({k: reminder.get(k, base[k]) for k in self.REMINDER_KEYS})
        return base

    def merge_reminder(self, llm_reminder):
        """Reminder propuesto por el LLM; los campos que no traiga se toman del estado previo."""
        reminder = self.prev_reminder()
        if isinstance(llm_reminder, dict):
            for key in self.REMINDER_KEYS:
                if key in llm_reminder and llm_reminder[key] is not None:
                    reminder[key] = str(llm_reminder[key]).strip()
        for key in self.REMINDER_KEYS:
            reminder[key] = str(reminder.get(key) or "").strip()
        return reminder

    @staticmethod
    def mismo_reminder(a, b):
        campos = ("Texto", "Fecha", "Hora", "Tono")
        return all(str(a.get(k) or "").strip() == str(b.get(k) or "").strip() for k in campos)

    def es_salida(self):
        crudo = self.userMessageText or ""
        # F2-13: «No, salir»: un «no» con pausa delante también es salir. «No quiero salir», no.
        m = re.match(r"\s*no\s*[,.;:!]+\s*(.+)$", crudo, re.IGNORECASE)
        texto = normalizar_frase(m.group(1) if m else crudo)
        # «Vale, salir», «sí, salir», «bueno, adiós»: sin el relleno de delante. «Vale, cancela»
        # no: a «¿Cancelo el #12?» es cancelarlo (F2-03).
        sin_relleno = re.sub(r"^(?:(?:vale|si|bueno|pues|ok|okey|venga)\s+)+", "", texto)
        if sin_relleno != texto and sin_relleno.startswith("cancel"):
            sin_relleno = texto
        return bool(RE_SALIR.match(sin_relleno))

    def es_afirmacion(self):
        texto = normalizar_frase(self.userMessageText)
        # F2-13: no es un «sí» si dice salir («vale, salir»), pone una condición («sí, pero…») o
        # pregunta («sí, ¿y a qué hora suena?»): se vuelve a preguntar, como en PedidoPienso.
        if (RE_SALIR_NO_SI.search(texto) or re.search(r"\bpero\b", texto)
                or "?" in (self.userMessageText or "")):
            return False
        return bool(RE_SI.match(texto))

    def es_negacion(self):
        """«no», o cualquier duda («vale, no, espera»): no se confirma."""
        texto = normalizar_frase(self.userMessageText)
        return bool(RE_NO.match(texto) or RE_DUDA.search(texto))

    # ------------------------------------------------------------------
    # R1: lo de PedidoPienso dicho aquí
    # ------------------------------------------------------------------

    def pide_otro_agente(self, texto):
        """«Quiero pedir 5000 kilos de pienso»: es de PedidoPienso. Con «recuérdame», «avísame»,
        «alarma», «recordatorio»… sigue siendo un recordatorio («recuérdame pedir pienso»)."""
        return bool(
            RE_OTRO_AGENTE.search(texto)
            and not RE_ES_RECORDATORIO.search(texto)
            and not RE_HABLA_DEL_TEXTO.search(texto)
            and not RE_CANCELAR_UNO.search(texto)     # «cancela el de pedir pienso»
            and not (RE_MOVER.search(texto)           # «pasa el de pedir pienso a las 10»
                     and (RE_REF_CONCRETA.search(texto) or RE_REF_GENERICA.search(texto)))
        )

    def hay_recordatorio_a_medias(self):
        previo = self.prev_reminder()
        return bool(previo["Fecha"] or previo["Hora"] or previo["Texto"]
                    or self.prev_parms().get("PendienteHora"))

    def cambio_de_agente(self, texto):
        """R1. Devuelve lo decidido ('dejar', 'seguir', 'preguntar') o None (flujo normal).

        Brain no cambia de agente a mitad de conversación y el agente no le puede pasar la
        frase: hay que cerrar y pedir que la repita. Sin nada a medias se cierra ya. Con un
        recordatorio a medias, antes se pregunta «¿Lo dejo?» y se guarda el estado de antes en
        `CambioAgente` (como en PedidoPienso):
        - «sí» / «déjalo» / «salir» / otra vez pienso -> 'dejar' (se cierra, nunca se crea);
        - «no» -> 'seguir': vuelve al estado de antes tal cual (también al resumen);
        - otra cosa («de la tarde») -> se sigue el recordatorio con esa frase, como si la
          pregunta no se hubiera hecho.
        """
        cambio = self.prev_parms().get("CambioAgente")
        if isinstance(cambio, dict):
            resto = RE_NO_HACE_FALTA.sub("", texto)
            if resto != texto and not RE_SALIR_PALABRA.search(resto) and not self.pide_otro_agente(resto):
                return "seguir"
            if (RE_SALIR_PALABRA.search(texto) or self.es_salida() or self.pide_otro_agente(texto)
                    or (self.es_afirmacion() and not self.es_negacion())):
                return "dejar"
            if self.es_negacion():
                return "seguir"
            self.prevState["ModelParms"] = copy.deepcopy(cambio.get("parms") or {})
            self.prevState["Message_text"] = str(cambio.get("texto") or "")
            self.prevState["Message_voice"] = str(cambio.get("voz") or "")
            return None
        parms = self.prev_parms()
        if (parms.get("PendienteCancelar") or parms.get("PendienteMover")
                or str(parms.get("Estado") or "") == "REM_CANCEL"):
            return None  # habla de los ya creados («el de pedir pienso»)
        if not self.pide_otro_agente(texto):
            return None
        # «Déjalo, quiero pedir pienso»: ya ha dicho que lo deja, no se le pregunta (F2-13).
        return "preguntar" if self.hay_recordatorio_a_medias() and not RE_DEJA.search(texto) else "dejar"

    def aplicar_cambio_de_agente(self, decision):
        parms = self.chatGPTResponse["ModelParms"]
        cambio = self.prev_parms().get("CambioAgente")
        if decision == "dejar":
            self.set_estado("REM_EXIT")  # processResponse cierra la conversación
            dejado = isinstance(cambio, dict) or self.hay_recordatorio_a_medias()
            inicio = "Vale, dejo el recordatorio." if dejado else "Esto es para recordatorios."
            self.set_message(
                f"{inicio} Dime otra vez lo del pienso y te atiende el agente de pedidos.",
                "Dime otra vez lo del pienso.",
            )
        elif decision == "seguir":
            self.chatGPTResponse["ModelParms"] = copy.deepcopy(cambio.get("parms") or {})
            pregunta = str(cambio.get("texto") or "") or "Dime qué recordatorio quieres crear."
            voz = str(cambio.get("voz") or "") or pregunta
            self.set_message(f"Vale, seguimos. {pregunta}", f"Vale, seguimos. {voz}")
            self.repetir_tal_cual = True  # el resumen guardado ya traía su aviso de duplicados
        elif decision == "preguntar":
            parms["Reminder"] = self.prev_reminder()
            parms["CambioAgente"] = {
                "parms": {k: copy.deepcopy(v) for k, v in self.prev_parms().items() if k != "CambioAgente"},
                "texto": str(self.prevState.get("Message_text") or ""),
                "voz": str(self.prevState.get("Message_voice") or ""),
            }
            self.set_estado("REM_CAPTURE")  # nunca REM_CONFIRM: un «sí» aquí no puede crear nada
            self.set_message("Tienes un recordatorio a medias. ¿Lo dejo para el pedido de pienso?",
                             "Tienes un recordatorio a medias. ¿Lo dejo?")

    # ------------------------------------------------------------------
    # R6: en el resumen, solo cambia lo que el usuario cambia
    # ------------------------------------------------------------------

    def trae_cambio(self, texto):
        """True si la frase cambia algo del recordatorio: fecha, hora, tono o el texto dicho
        claramente («que diga…», «cambia el texto…», «mejor…»)."""
        original = fechas.quitar_acentos(self.userMessageText)
        return bool(
            fechas.hora_dicha(texto) is not None
            or fechas.hora_suelta(texto) is not None
            or fechas.minutos_relativos(texto) is not None
            or fechas.dia_explicito(texto, original)
            or RE_OTRO_DIA.search(texto)
            or fechas.franja(texto, estricta=True)
            or fechas.hora_sin_numero(texto)          # «a medianoche» (F2-13)
            or RE_TONO.search(texto)
            or RE_CAMBIO_TEXTO.search(texto)
        )

    def set_estado(self, estado, validado=False):
        parms = self.chatGPTResponse["ModelParms"]
        parms["Estado"] = estado
        parms["Validado"] = "Si" if validado else "No"

    def describir(self, instante, reminder):
        """Resumen corto para pantalla y voz."""
        texto = reminder["Texto"]
        # Comillas rectas: el reloj no puede dibujar « » (las muestra como "?").
        etiqueta = f'"{texto}"' if texto else "Alarma sin texto"
        pantalla = (
            f"{etiqueta}\n{DIAS_CORTOS[instante.weekday()]} {fechas.fecha_legible(instante)} a las "
            f"{fechas.hora_legible(instante)}, {reminder['Tono']}."
        )
        voz_fecha = (f"el {DIAS[instante.weekday()]} {instante.day} de {MESES[instante.month - 1]} "
                     f"a las {fechas.hora_legible(instante)}")
        voz = f"{texto}, {voz_fecha}" if texto else f"Alarma {voz_fecha}"
        return pantalla, voz

    # ------------------------------------------------------------------
    # Validación
    # ------------------------------------------------------------------

    def validateResponse(self):
        """Normaliza la propuesta del LLM y decide el estado siguiente.

        El LLM solo propone. El estado lo decide este código:
        - salir siempre es posible;
        - datos incompletos o erróneos -> REM_CAPTURE;
        - datos válidos -> REM_CONFIRM con resumen;
        - REM_CREATE solo si el estado previo era REM_CONFIRM, los datos no han
          cambiado y el usuario confirma.

        Se mira en este orden, y el primero que encaja decide:
        1. ruido de la voz: no cambia nada;
        2. cambio de agente (pide pienso): cierra o pregunta «¿Lo dejo?»;
        3. mover, cancelar y listar (los reconoce el código): solo un «sí» cancela o mueve;
        4. salir (regla 6), pero un «no» al resumen no es salir;
        5. en el resumen, una frase sin datos nuevos no toca lo validado;
        6. día y hora: «en 10 minutos» y la hora de la frase los calcula el código;
        7. validar (reglas 1-4): con errores o dudas, REM_CAPTURE y se pregunta;
        8. «no» al resumen: qué cambiar; «sí» al resumen (regla 5): crear;
        9. datos nuevos o corregidos: REM_CONFIRM con el resumen.
        """
        respuesta = self.chatGPTResponse if isinstance(self.chatGPTResponse, dict) else {}
        # Ruido que la transcripción convierte en «Subtítulos por la comunidad de Amara.org», o
        # un «gracias» suelto (pruebas R09 y P15 del reloj): no cambia nada, se repite lo último.
        ruido = ruido_voz.respuesta(self.userMessageText,
                                     self.prevState if self.payload.get("previous_state") else None)
        if ruido:
            texto, voz, cerrar = ruido
            parms = copy.deepcopy(self.prev_parms()) if not cerrar else {}
            parms.setdefault("Estado", "REM_WAITING_REQUEST")
            parms.setdefault("Validado", "No")
            parms.setdefault("Reminder", self.build_default_reminder())
            self.chatGPTResponse = {"ModelName": self.AGENT_NAME, "ModelParms": parms}
            self.set_message(texto, voz)
            self.ruido = True
            if cerrar:
                self.end_conversation()
            return
        llm_parms = respuesta.get("ModelParms")
        llm_parms = llm_parms if isinstance(llm_parms, dict) else {}
        llm_estado = str(llm_parms.get("Estado") or "").strip().upper()
        if llm_estado not in self.VALID_STATES:
            llm_estado = ""

        # R1: «quiero pedir 5000 kilos de pienso» es de PedidoPienso. Va antes que todo: un «sí»
        # a «¿Lo dejo?» nunca crea nada. Si contesta otra cosa, cambia prevState al de antes.
        texto = normalizar_frase(self.userMessageText)
        cambio_agente = self.cambio_de_agente(texto)

        prev_estado = str(self.prev_parms().get("Estado") or "")
        reminder = self.merge_reminder(llm_parms.get("Reminder"))

        self.chatGPTResponse = {
            "ModelName": self.AGENT_NAME,
            "ModelParms": {
                "Estado": "REM_CAPTURE",
                "Validado": "No",
                "Reminder": reminder,
            },
            "Message_text": self.texto_para_reloj(str(respuesta.get("Message_text") or "")).strip(),
            "Message_voice": self.texto_para_reloj(str(respuesta.get("Message_voice") or "")).strip(),
        }
        self.log("prev=%s llm=%s reminder=%s", prev_estado, llm_estado, reminder)
        if cambio_agente:
            self.aplicar_cambio_de_agente(cambio_agente)
            return

        # Listar y cancelar (opcionales): el código reconoce también la petición, para no
        # depender de que el LLM no la confunda con «salir».
        llm_id = str((llm_parms.get("Reminder") or {}).get("ReminderId") or "").strip() \
            if isinstance(llm_parms.get("Reminder"), dict) else ""
        self.cancelar_id = llm_id if llm_id.isdigit() else ""
        self.id_del_llm = self.cancelar_id
        self.cancelar_confirmado = False
        # Funcionalidad 3: mover uno que ya existe. Lo reconoce el código, no el LLM.
        if self.gestionar_mover(texto, self.cancelar_id):
            return
        if self.gestionar_cancelacion(prev_estado, texto):
            return
        previo = self.prev_reminder()
        creando = prev_estado in ("REM_CAPTURE", "REM_CONFIRM") and bool(
            previo["Fecha"] or previo["Hora"] or previo["Texto"]
        )
        if creando and RE_CANCELAR_UNO.search(texto) and RE_ESTE_RECORDATORIO.search(texto):
            # «No, cancela este recordatorio» con uno a medias: no crearlo y salir (regla 6),
            # no listar los ya creados para cancelar otro.
            self.set_estado("REM_EXIT")
            self.set_message("Vale, no lo creo. Salgo de recordatorios.", "Vale, no lo creo. Hasta luego.",
                             tarjetas.OK)
            return
        if RE_CANCELAR_UNO.search(texto):
            llm_estado = "REM_CANCEL"
        elif (RE_CONSULTA.search(texto) and not RE_CREAR.search(texto)
              and fechas.hora_dicha(texto) is None):
            # «¿Qué tengo mañana?»: el LLM a veces lo toma por un recordatorio para mañana.
            llm_estado = "REM_INFO_LIST"

        # Regla 6: salir en cualquier momento.
        # El LLM a veces propone REM_EXIT ante un simple «no» («claro que no», «mejor no»).
        # Un «no» al resumen no es salir: se pregunta qué cambiar. Solo se sale con un «no»
        # si además dice «salir», «terminar», «adiós»…
        llm_quiere_salir = llm_estado == "REM_EXIT" and (
            not self.es_negacion() or RE_SALIR_PALABRA.search(texto)
        )
        if self.es_salida() or llm_quiere_salir:
            self.set_estado("REM_EXIT")
            self.set_message("Salgo de recordatorios. Hasta luego.", "Hasta luego.", tarjetas.OK)
            return
        if llm_estado == "REM_EXIT":
            # Se ignora la salida propuesta: también su mensaje («Hasta luego»).
            llm_estado = ""
            self.chatGPTResponse["Message_text"] = ""
            self.chatGPTResponse["Message_voice"] = ""

        if llm_estado in ("REM_INFO_LIST", "REM_CANCEL"):
            # Consultar o cancelar no toca el recordatorio que se estuviera creando.
            self.chatGPTResponse["ModelParms"]["Reminder"] = self.prev_reminder()
            self.set_estado(llm_estado)
            return

        # R6: en el resumen, una frase sin fecha, hora, tono ni cambio de texto claro («te paso
        # el plomo por whatsapp») no toca el recordatorio validado, aunque el LLM lo cambie.
        # Con «sí» se crea ese; con «no» se pregunta qué cambiar; con otra cosa, se repite.
        resumen_sin_cambios = prev_estado == "REM_CONFIRM" and not self.trae_cambio(texto)
        if resumen_sin_cambios:
            reminder = self.prev_reminder()
            self.chatGPTResponse["ModelParms"]["Reminder"] = reminder

        # «en 10 minutos», «dentro de 2 horas»: lo calcula el código desde ahora (no el LLM).
        # Salvo que sea parte del mensaje («mañana a las 8 que el camión llega en una hora»):
        # entonces manda la hora que el usuario dijo.
        minutos = fechas.minutos_relativos(texto)
        if minutos is not None and self.relativo_es_parte_del_mensaje(reminder, texto):
            minutos = None
        if minutos is not None:
            instante = fechas.sumar_minutos(self.ahora(), minutos)
            reminder["Fecha"] = instante.strftime(fechas.FORMATO_FECHA)
            reminder["Hora"] = instante.strftime(fechas.FORMATO_HORA)
            pendiente = None  # una hora relativa no es ambigua: no se pregunta mañana/tarde
        else:
            # «para el 1»: el código pone la próxima vez que llega ese día (no el LLM).
            self.resolver_dia_sin_mes(reminder)
            # F2-13: «mañana», «el lunes», «el 1 de enero» también los calcula el código, y una
            # hora que el usuario no ha dicho («recuérdame regar mañana») no vale.
            self.corregir_dia_nombrado(reminder, texto)
            self.descartar_hora_no_dicha(reminder, texto)
            # «a las 2»: ¿de la mañana o de la tarde? («a las 12»: ¿del mediodía o de la noche?)
            # Lo decide el código mirando el texto.
            pendiente = self.resolver_franja(reminder)
            self.corregir_medianoche_repetida(reminder, texto)
        if pendiente:
            self.chatGPTResponse["ModelParms"]["PendienteHora"] = pendiente
            reminder["Hora"] = ""
            resultado = self.validateReminder(reminder)
            self.chatGPTResponse["ModelParms"]["Reminder"] = resultado["reminder"]
            self.set_estado("REM_CAPTURE")
            if reminder["Fecha"] and not resultado["reminder"]["Fecha"]:
                self.set_message(resultado["mensaje"], tarjeta=tarjetas.ERROR)  # la fecha tampoco vale
            else:
                self.set_message(fechas.pregunta_franja(pendiente))
            return

        sin_datos = not (reminder["Fecha"] or reminder["Hora"] or reminder["Texto"])
        if sin_datos and llm_estado in ("", "REM_WAITING_REQUEST"):
            self.set_estado("REM_WAITING_REQUEST")
            if not self.chatGPTResponse["Message_text"]:
                self.set_message("Dime qué recordatorio quieres crear.")
            return

        resultado = self.validateReminder(reminder)
        self.chatGPTResponse["ModelParms"]["Reminder"] = resultado["reminder"]
        reminder = resultado["reminder"]

        if not resultado["ok"]:
            if resumen_sin_cambios and self.reproponer_hora_pasada(self.prev_reminder()):
                return
            self.set_estado("REM_CAPTURE")
            # Sin datos todavía es una pregunta («¿A qué hora?»); con un dato malo, un error.
            self.set_message(resultado["mensaje"], tarjeta=self.tarjeta_de_error(resultado["mensaje"]))
            return

        en_confirmacion = prev_estado == "REM_CONFIRM" and self.mismo_reminder(
            reminder, self.prev_reminder()
        )
        if en_confirmacion and self.es_negacion():
            self.set_estado("REM_CAPTURE")
            self.set_message(
                "Vale, no lo creo. ¿Qué quieres cambiar? Di salir para terminar.",
                "Vale. ¿Qué quieres cambiar?",
            )
            return
        if en_confirmacion and self.es_afirmacion():
            # Solo un «sí» del usuario crea (regla 5): no basta con que el LLM proponga
            # REM_CREATE ante una frase que no es una confirmación.
            self.set_estado("REM_CREATE", validado=True)
            return

        # Datos nuevos, corregidos o sin confirmar todavía -> resumen y confirmación.
        pantalla, voz = self.describir(resultado["instante"], reminder)
        self.set_estado("REM_CONFIRM", validado=True)
        if resumen_sin_cambios:
            self.prefijo = "No te he entendido."  # R6: se repite el mismo resumen
        # Lo que es parte del aviso no cuenta como otra hora: «dar de comer a las 2 vacas».
        frase = normalizar_frase(self.userMessageText)
        texto_aviso = normalizar_frase(reminder["Texto"])
        if texto_aviso:
            frase = frase.replace(texto_aviso, " ")
        ultimo = self.ultimo_creado()
        if ultimo and self.mismo_reminder(reminder, ultimo):
            # Otro igual al que se acaba de crear (el LLM puede rehacerlo con un «sí» de más): se
            # puede, pero que se vea antes del «sí».
            igual = f"Ojo: es igual que el #{ultimo['ReminderId']}, que ya está creado."
            self.set_message(f"{igual}\n{pantalla}\n¿Lo creo?", f"{igual} {voz}. ¿Lo creo?")
            return
        if fechas.varias_horas(fechas.quitar_cantidades(frase)):  # «a las 2 vacas» no es otra hora (F2-13)
            # El agente crea uno cada vez: se avisa para que el otro no se pierda en silencio.
            aviso = "Creo uno cada vez; el otro pídemelo después."
            self.set_message(f"{aviso}\n{pantalla}\n¿Lo creo?", f"{aviso} {voz}. ¿Lo creo?")
            return
        self.set_message(f"{pantalla}\n¿Lo creo?", f"{voz}. ¿Lo creo?")

    # Hasta cuánto tiempo pasado se entiende que la hora caducó mientras se confirmaba.
    MARGEN_HORA_PASADA = timedelta(minutes=10)
    # La hora nueva que se propone: ahora + esto (lo que tarda otro «sí» con margen).
    MINUTOS_REPROPUESTA = 2

    def reproponer_hora_pasada(self, reminder):
        """«Pon una alarma de aquí un minuto» → resumen 03:28 → «sí» a las 03:28:04: la hora ya
        ha pasado mientras el granjero confirmaba (prueba en el reloj del 29/11, cada mensaje
        tarda ~30 s). En vez de «ya ha pasado, dime otra», se propone ahora + 2 minutos y se
        vuelve a confirmar: no se crea nada distinto de lo confirmado (regla 5) ni en el pasado
        (regla 3). Solo con un «sí» y si pasó hace poco. Devuelve True si ha contestado."""
        if not self.es_afirmacion() or self.es_negacion():
            return False
        try:
            antes = fechas.combinar(fechas.parse_fecha(reminder["Fecha"]), fechas.parse_hora(reminder["Hora"]))
        except Exception:
            return False
        ahora = self.ahora()
        if not ahora - self.MARGEN_HORA_PASADA <= antes <= ahora:
            return False
        nuevo = fechas.sumar_minutos(ahora, self.MINUTOS_REPROPUESTA)
        reminder = dict(reminder, Fecha=nuevo.strftime(fechas.FORMATO_FECHA),
                        Hora=nuevo.strftime(fechas.FORMATO_HORA))
        resultado = self.validateReminder(reminder)
        if not resultado["ok"]:
            return False
        self.chatGPTResponse["ModelParms"]["Reminder"] = resultado["reminder"]
        self.set_estado("REM_CONFIRM", validado=True)  # falta otro «sí» a la hora nueva
        pantalla, voz = self.describir(resultado["instante"], resultado["reminder"])
        aviso = f"Las {fechas.hora_legible(antes)} ya han pasado mientras lo confirmabas."
        self.set_message(f"{aviso} ¿La pongo a las {fechas.hora_legible(nuevo)}?\n{pantalla}",
                         f"Esa hora ya ha pasado. ¿La pongo a las {fechas.hora_legible(nuevo)}?",
                         tarjetas.CONFIRMA)
        self.repetir_tal_cual = True  # processResponse no añade avisos de coincidencias
        return True

    def corregir_medianoche_repetida(self, reminder, texto):
        """«A las 12 de la noche» llega como 24:00 y validateReminder lo pasa al día siguiente
        a las 00:00. Si en un mensaje posterior el LLM repite «24:00» sobre la fecha YA movida
        (la del estado), se movería otro día (05-12 -> 06-12: auditoría). En ese caso se
        deja la hora del estado (00:00). Si el usuario nombra un día, manda lo que diga.
        Igual con minutos («a las 12 y media de la noche»: 24:30 -> 00:30)."""
        fin_de_dia = fechas.hora_fin_de_dia(reminder.get("Hora"))
        if not fin_de_dia:
            return
        previo = self.prev_reminder()
        if previo["Hora"] != fin_de_dia or not previo["Fecha"]:
            return
        if fechas.dia_explicito(texto, fechas.quitar_acentos(self.userMessageText)):
            return
        hoy = self.ahora().date()
        if fechas.parse_fecha(reminder.get("Fecha"), hoy) == fechas.parse_fecha(previo["Fecha"], hoy):
            reminder["Hora"] = fin_de_dia

    @staticmethod
    def relativo_es_parte_del_mensaje(reminder, texto):
        """True si «en una hora» NO es cuándo debe sonar, sino parte de lo que dice el aviso.

        - La expresión está dentro del Texto que ha extraído el LLM («el camión llega en una
          hora»), o
        - el usuario ha dicho además una hora concreta («a las 8», «a las 7 de la tarde»), o
        - ha nombrado un día concreto («mañana», «el viernes», «el 5 de diciembre»).
        En esos casos manda la fecha y hora explícitas, no «ahora + X».
        La hora y el día se buscan fuera del texto del aviso: en «en 10 minutos dar de comer
        a las 2 vacas» el «a las 2» no es una hora.
        """
        en_texto = fechas.minutos_relativos(normalizar_frase(reminder.get("Texto"))) is not None
        resto = ReminderAgent.quitar_aviso(reminder, texto)
        hora_explicita = fechas.hora_dicha(resto) is not None
        return en_texto or hora_explicita or fechas.dia_explicito(resto, resto)

    @staticmethod
    def quitar_aviso(reminder, texto):
        """El mensaje (normalizado) sin el texto del aviso que ha extraído el LLM, para buscar
        la hora fuera de él: en «dar de comer a las 2 vacas mañana a las 9» la hora es la 9."""
        aviso = normalizar_frase(reminder.get("Texto"))
        if not aviso or aviso not in texto:
            return texto
        return re.sub(r"\s+", " ", texto.replace(aviso, " ")).strip()

    # ------------------------------------------------------------------
    # Funcionalidad 3: mover o posponer uno que ya existe
    # ------------------------------------------------------------------
    # Brain no tiene «modificar»: mover es CREAR el nuevo y, solo si eso sale bien, CANCELAR
    # el viejo. Si se cancelara primero y fallara la creación, se perdería el recordatorio.
    # Mientras se pregunta, todo va en `PendienteMover` (Reminder se queda vacío, para que un
    # «sí» nunca pueda crear el nuevo sin cancelar el viejo por otro camino).

    def pide_mover(self, texto, llm_id):
        """«Pasa el de regar a las 10», «retrasa el 14 media hora». Devuelve (es_mover, id):
        el id solo si se dice el número."""
        if not RE_MOVER.search(texto) or RE_CANCELAR_UNO.search(texto) or re.search(r"\bque pasa\b", texto):
            return False, None
        m = RE_MOVER_ID.search(texto)
        rid = consultas.id_en_texto(texto) or (m.group(1) if m else None)
        if not rid and RE_PIDE_CREAR.search(texto):
            return False, None
        pendiente_cancelar = self.prev_parms().get("PendienteCancelar")
        if not rid and isinstance(pendiente_cancelar, dict) and pendiente_cancelar.get("id"):
            return True, str(pendiente_cancelar["id"])  # «¿Cancelo el #12?» -> «no, pásalo a las 10»
        concreta = RE_REF_CONCRETA.search(texto)
        if not (concreta or RE_REF_GENERICA.search(texto)):
            return False, None
        if not rid and concreta and not RE_REF_DE.search(texto) and llm_id:
            rid = llm_id  # «pasa el doce a las diez»: el número en palabras lo da el LLM
        previo = self.prev_reminder()
        creando = str(self.prev_parms().get("Estado") or "") in ("REM_CAPTURE", "REM_CONFIRM") and bool(
            previo["Fecha"] or previo["Hora"] or previo["Texto"])
        if creando and not rid:
            # «cambia el de las 9 a las 10» con uno a medias: es corregir ese, no mover otro.
            claves = consultas.palabras_clave(texto, consultas.VACIAS_MOVER)
            propias = set(re.findall(r"[a-zñ]+", fechas.quitar_acentos(previo["Texto"])))
            if not claves or claves <= propias:
                return False, None
        return True, rid

    def cambio_pedido(self, texto, llm_texto=""):
        """Tono o texto nuevos para uno ya creado. Devuelve ({"tono"/"texto": nuevo}, frase
        para buscar cuál es) o ({}, texto). Solo con verbo de cambiar/mover («cambia…»)."""
        if not RE_MOVER.search(texto):
            return {}, texto
        cambio, resto = {}, texto
        m = RE_TEXTO_NUEVO_POR.search(resto) or RE_TEXTO_NUEVO_A.search(resto)
        if m:
            nuevo = m.group("nuevo").strip()
            # Con tildes y mayúsculas si el LLM ha puesto ese mismo texto.
            cambio["texto"] = llm_texto.strip() if normalizar_frase(llm_texto) == nuevo else nuevo
            resto = resto[:m.start("corte")]
        m = RE_TONO_NUEVO.search(resto)
        if m:
            cambio["tono"] = "tono" + _TONO_LETRA.get(m.group(1), m.group(1))
            resto = resto[:m.start()] + " " + resto[m.end():]
        if not cambio:
            return {}, texto
        resto = re.sub(r"\b(?:el |la )?(?:texto|nombre|mensaje|tono)\b", " ", resto)
        resto = re.sub(r"\s+", " ", resto).strip()
        # «cambia del 12» -> «cambia el 12»; «cambia del de regar» -> «cambia el de regar»;
        # «cambia de regar» (lo que queda de «cambia el tono de regar», prueba R25 del reloj)
        # -> «cambia el de regar».
        resto = re.sub(r"^(\w+) del? (?=\d|del?\b)", r"\1 el ", resto)
        resto = re.sub(r"^(\w+) del? (?=[a-zñ])", r"\1 el de ", resto)
        return cambio, resto

    def trae_destino(self, texto):
        """True si la frase dice adónde moverlo: hora, día, «media hora más tarde»…"""
        return bool(
            fechas.minutos_relativos(texto) is not None
            or fechas.desplazamiento(texto) is not None
            or fechas.hora_con_minutos(texto)
            or fechas.hora_sin_numero(texto)          # «a mediodía» (F2-13)
            or fechas.dia_consultado(re.sub(r"\bal\b", "el", texto), self.ahora().date())
        )

    def gestionar_mover(self, texto, llm_id):
        """Decide el turno si hay que mover uno (lo de Brain se hace en processResponse).
        Devuelve True si ya está decidido.

        - Pregunta pendiente (`PendienteMover`): otra hora o día -> se recalcula; «sí» -> se
          mueve; «no» -> no se toca nada; «salir» -> sale; otra cosa -> se repite la pregunta.
        - «¿Cuál muevo?» y responde un número -> se busca ese.
        - Petición nueva («pasa el de regar a las 10») -> se busca en processResponse.
        """
        parms = self.chatGPTResponse["ModelParms"]
        pendiente = self.prev_parms().get("PendienteMover")
        otra_peticion = (RE_CONSULTA.search(texto) or RE_CANCELAR_UNO.search(texto)
                         or (RE_MOVER.search(texto) and RE_REF_CONCRETA.search(texto)))
        if isinstance(pendiente, dict) and pendiente.get("id") and not otra_peticion:
            if self.es_salida() or RE_SALIR_PALABRA.search(texto):
                return False  # regla 6: salir siempre se puede
            parms["Reminder"] = self.build_default_reminder()
            if self.trae_destino(texto):  # también «sí, a las 11»: se pregunta otra vez
                self.mover = {"accion": "calcular", "datos": pendiente, "texto": texto}
            elif pendiente.get("Fecha") and self.es_afirmacion() and not self.es_negacion():
                self.mover = {"accion": "confirmado", "datos": pendiente}
            elif self.es_negacion():
                self.set_estado("REM_WAITING_REQUEST")
                self.set_message("Vale, no lo muevo.")
                return True
            else:
                # Ni sí, ni no, ni otra hora: se repite la pregunta. Nunca se crea ni se cancela.
                parms["PendienteMover"] = copy.deepcopy(pendiente)
                self.set_estado(str(self.prev_parms().get("Estado") or "REM_CAPTURE"),
                                validado=bool(pendiente.get("Fecha")))
                previo = str(self.prevState.get("Message_text") or "").replace("No te he entendido.\n", "")
                previo_voz = str(self.prevState.get("Message_voice") or previo).replace("No te he entendido. ", "")
                self.set_message(f"No te he entendido.\n{previo}", f"No te he entendido. {previo_voz}")
                return True
            self.set_estado("REM_CAPTURE")
            return True
        if isinstance(pendiente, dict) and pendiente.get("elegir"):
            if RE_NINGUNO.match(texto):
                parms["Reminder"] = self.build_default_reminder()
                self.set_estado("REM_WAITING_REQUEST")
                self.set_message("Vale, no muevo ninguno.")
                return True
            m = RE_SOLO_NUMERO.match(texto)
            if m:
                parms["Reminder"] = self.build_default_reminder()
                self.mover = {"accion": "buscar", "texto": str(pendiente.get("frase") or ""), "id": m.group(1),
                              "cambio": pendiente.get("cambio") or {}}
                self.set_estado("REM_CAPTURE")
                return True
        llm_texto = str(((self.chatGPTResponse.get("ModelParms") or {}).get("Reminder") or {}).get("Texto") or "")
        cambio, frase = self.cambio_pedido(texto, llm_texto)
        es_mover, rid = self.pide_mover(frase, llm_id)
        if es_mover:
            parms["Reminder"] = self.build_default_reminder()
            self.mover = {"accion": "buscar", "texto": frase, "id": rid, "cambio": cambio}
            self.set_estado("REM_CAPTURE")
            return True
        return False

    def gestionar_cancelacion(self, prev_estado, texto):
        """Respuestas a una cancelación en curso. Devuelve True si ya ha decidido el estado.

        - Se había preguntado «¿Cancelo el #12…?» (`PendienteCancelar`):
          otro número («vale, cancela el 13») -> se pregunta por ese, sin cancelar ninguno;
          «sí» o una orden de cancelarlo («bórralo») -> se cancela; «no» -> no se toca nada;
          otra cosa -> flujo normal (una pregunta como «¿el 12 es el de regar?» vuelve a
          preguntar por el 12). Lo que proponga el LLM nunca cancela por sí solo.
        - Se había preguntado «¿Cuál cancelo?» y responde un número -> se busca ese.
        """
        pendiente = self.prev_parms().get("PendienteCancelar")
        parms = self.chatGPTResponse["ModelParms"]
        if isinstance(pendiente, dict) and pendiente.get("id"):
            otro = self.otro_numero_dicho(texto, str(pendiente["id"]))
            if otro:
                # F2-03 (#42): el «sí» de «vale, cancela el 13» no es para el #12 que se
                # preguntó. Se busca el 13 y se pregunta por él (handle_cancel_state): solo se
                # cancela lo que se ha preguntado. Va antes del «no»: «no, el 13» también es
                # elegir otro.
                parms["Reminder"] = self.prev_reminder()
                self.cancelar_id = otro
                self.set_estado("REM_CANCEL")
                return True
            if RE_EL_OTRO.search(texto) and not RE_SALIR_PALABRA.search(texto):
                # F2-13: «no, el otro» no es «no cancelo nada» (lo que contestaba antes): se
                # pregunta otra vez sin el que se había propuesto. Nada se cancela sin otro «sí».
                parms["Reminder"] = self.prev_reminder()
                self.cancelar_excluir = str(pendiente["id"])
                self.cancelar_id = ""
                self.set_estado("REM_CANCEL")
                return True
            # «Ninguno» a «¿Cancelo el #12?» también es que no (F2-13: volvía a enseñar la lista).
            if (self.es_negacion() or RE_NINGUNO.match(texto)) and not RE_SALIR_PALABRA.search(texto):
                parms["Reminder"] = self.prev_reminder()
                # No REM_CANCEL: processResponse volvería a buscar qué cancelar.
                a_medias = self.aviso_recordatorio_a_medias()
                self.set_estado("REM_CAPTURE" if a_medias else "REM_WAITING_REQUEST")
                self.set_message("Vale, no cancelo nada." + a_medias)
                return True
            # Solo con las palabras del usuario. Antes también valía que el LLM devolviera
            # REM_CANCEL con ese número, y «¿el 12 es el de regar?» cancelaba el 12 sin un «sí».
            if self.es_afirmacion() or (not self.es_negacion() and self.ordena_cancelarlo(texto)):
                parms["Reminder"] = self.prev_reminder()
                parms["PendienteCancelar"] = pendiente
                self.set_estado("REM_CANCEL", validado=True)
                self.cancelar_confirmado = True
                return True
            return False
        if prev_estado == "REM_CANCEL" and RE_NINGUNO.match(texto):
            parms["Reminder"] = self.prev_reminder()
            a_medias = self.aviso_recordatorio_a_medias()
            self.set_estado("REM_CAPTURE" if a_medias else "REM_WAITING_REQUEST")
            self.set_message("Vale, no cancelo nada." + a_medias)
            return True
        m = RE_SOLO_NUMERO.match(texto)
        if prev_estado == "REM_CANCEL" and m:
            parms["Reminder"] = self.prev_reminder()
            self.cancelar_id = m.group(1)
            self.set_estado("REM_CANCEL")
            return True
        return False

    def ordena_cancelarlo(self, texto):
        """«Bórralo», «quítalo ya», «cancela el 12» tras «¿Cancelo el #12?». Otro número ya se
        ha descartado antes. «Cancela» o «cancélalo» a secas siguen siendo salir (regla 6)."""
        if self.es_salida() or re.fullmatch(r"cancela\w*", texto):
            return False
        return bool(RE_ORDEN_CANCELAR.match(texto))

    def otro_numero_dicho(self, texto, preguntado):
        """Número de OTRO recordatorio en la respuesta a «¿Cancelo el #12?», o None (F2-03).

        - Con cifras lo lee el código («vale, cancela el 13», «sí, el número 13», «no, la 13»),
          diga lo que diga el LLM.
        - En palabras («vale, cancela el trece») vale el ReminderId del LLM.
        - Sin ningún número dicho, el LLM no cuenta: un «sí» a secas es al que se preguntó.
        """
        dichos = consultas.numeros_dichos(texto)
        otros = [n for n in dichos if n != preguntado]
        if otros:
            return otros[0]
        del_llm = str(int(self.cancelar_id)) if self.cancelar_id else ""
        if not dichos and del_llm and del_llm != preguntado and consultas.dice_numero_en_palabras(texto):
            return del_llm
        return None

    def resolver_franja(self, reminder):
        """Corrige `reminder["Hora"]` según mañana/tarde. Devuelve la hora pendiente
        ('HH:MM' en 12h) si hay que preguntar la franja, o None.

        - El usuario dice «a las N» (N de 1 a 11) sin franja -> se pregunta.
        - Dice la franja («a las 2 de la tarde») -> se aplica aunque el LLM se equivoque.
        - Había una pregunta pendiente y responde «de la tarde» -> se aplica; si el
          mensaje es solo la franja, se mantiene la fecha anterior (el LLM podría
          confundir «de la mañana» con «mañana» = día siguiente).
        - Había pregunta pendiente y dice otra cosa sin hora -> sigue pendiente.
        """
        texto = normalizar_frase(self.userMessageText)
        pendiente = str(self.prev_parms().get("PendienteHora") or "")
        # La hora se busca fuera del texto del aviso («dar de comer a las 2 vacas mañana a las
        # 9» -> la 9). Si fuera no queda ninguna, se mira el mensaje entero: más vale preguntar.
        sin_aviso = self.quitar_aviso(reminder, texto)
        frase_horas = sin_aviso if fechas.hora_dicha(sin_aviso) is not None else texto
        frase_horas = fechas.quitar_cantidades(frase_horas)  # «a las 2 vacas a las 5»: la 5 (F2-13)
        # Con una corrección («a las 2, no, a las 3 de la tarde») vale la hora corregida.
        hora_texto, desde = fechas.hora_que_vale(frase_horas)
        if hora_texto is None and not pendiente and fechas.hora_sin_numero(sin_aviso):
            # F2-13: «a mediodía» / «a medianoche» los pone el código. Con «00:00» del LLM, «a
            # medianoche» de hoy salía «ya ha pasado» (es el final del día: 24:00).
            reminder["Hora"] = fechas.hora_sin_numero(sin_aviso)
            return None
        if hora_texto is None and not pendiente:
            # Respuesta solo con la hora a «¿A qué hora?»: «5» o «cinco» también es ambigua.
            # Antes se aceptaba como 05:00 sin preguntar (auditoría).
            previo = self.prev_reminder()
            if previo["Fecha"] and not previo["Hora"]:
                hora_texto = fechas.hora_suelta(texto)

        if hora_texto is not None:
            # F2-13: los minutos («y cuarto», «menos diez», «:30») los lee el código. Antes
            # venían del LLM: «a las 9 menos cuarto de la noche» salía 21:00 o 20:45 según lo
            # que devolviera. None = detrás hay algo que no entiende: se usan los del LLM.
            minutos = fechas.minutos_de_la_hora(frase_horas, hora_texto, desde)
            total = hora_texto * 60 + minutos if minutos is not None else None
            if not fechas.es_hora_ambigua(hora_texto):
                # «a las 21», «a las 21:30», «a las 0»: en 24 h. La pone el código (antes, la
                # del LLM: con «09:00» para «a las 21» se creaba a las 9).
                if total is not None and total >= 0:
                    reminder["Hora"] = f"{total // 60:02d}:{total % 60:02d}"
                return None
            # Las 12 quedan como base 0:MM y van con mediodía/noche en vez de mañana/tarde.
            if total is not None and total >= 0:
                base = time((total // 60) % 12, total % 60)
            else:
                base = fechas.base_12h(reminder["Hora"], hora_texto)
            franja = fechas.franja_para(base, frase_horas[desde:], estricta=True) or (
                fechas.franja_para(base, frase_horas, estricta=True) if desde else None
            )
            if franja:
                reminder["Hora"] = fechas.aplicar_franja(base, franja)
                return None
            return base.strftime(fechas.FORMATO_HORA)

        if not pendiente or fechas.parse_hora(pendiente) is None:
            return None
        franja = fechas.franja_para(pendiente, texto, estricta=False)
        if not franja:
            return pendiente
        if not self.prev_reminder()["Fecha"] and texto.strip(" .!?¿¡") in ("manana", "para manana"):
            # Falta el día («ayer ya ha pasado, dime otro»): «Mañana» es el día, no «de la
            # mañana». Se sigue preguntando la franja (visto con el LLM real).
            return pendiente
        reminder["Hora"] = fechas.aplicar_franja(pendiente, franja)
        if fechas.es_solo_franja(texto):
            reminder["Fecha"] = self.prev_reminder()["Fecha"]
        return None

    def resolver_dia_sin_mes(self, reminder):
        """«para el 1», «el día 5»: el código pone la próxima vez que llega ese día.

        No se deja al LLM (podría elegir otro mes). Criterio de la organización en
        PedidoPienso: mes actual; si ya ha pasado, la siguiente ocurrencia válida.
        Un número suelto («1») cuenta como día solo si el agente estaba esperando el día.
        El resumen enseña la fecha calculada y el usuario puede corregirla.

        Si ya había una fecha («el 5 de enero» -> «no, el 6»), el día nuevo va en ese
        mismo mes y año (06/01/2027). Solo si ahí no existe o ya ha pasado se usa la
        próxima vez que llega ese día.
        """
        texto = normalizar_frase(self.userMessageText)
        original = fechas.quitar_acentos(self.userMessageText)
        prev = self.prev_parms()
        hoy = self.ahora().date()
        fecha_previa = fechas.parse_fecha(self.prev_reminder()["Fecha"], hoy)
        esperando_dia = fecha_previa is None and bool(
            self.prev_reminder()["Hora"] or prev.get("PendienteHora")
        )
        dia = fechas.dia_sin_mes(texto, original, permitir_numero_suelto=esperando_dia)
        if not dia:
            return
        desde = hoy
        fecha = None
        if fecha_previa:
            fecha = fechas.dia_en_mes(dia, fecha_previa, hoy)
            # Si no cabe en ese mes, la siguiente ocurrencia a partir de ese mes (no antes).
            desde = max(hoy, fecha_previa.replace(day=1))
        fecha = fecha or fechas.proximo_dia(dia, desde)
        if fecha:
            reminder["Fecha"] = fecha

    def corregir_dia_nombrado(self, reminder, texto):
        """F2-13: «hoy», «mañana», «pasado mañana», «el 1 de enero» los calcula el código; «el
        lunes» se comprueba (el LLM no recibe el día de la semana, solo la fecha, y puede
        equivocarse al contar). Antes valía la fecha del LLM: «pasado mañana» con 30-11 se
        guardaba para mañana y «el 1 de enero» con 01-01-2026 decía «ya ha pasado».

        - Si nombra varios días (una corrección), manda el LLM.
        - Respuesta a «¿de la mañana o de la tarde?» («de la mañana»): no es un día.
        - «El lunes» vale si el LLM ya ha puesto un lunes de las dos próximas semanas («el lunes
          que viene» puede ser este o el otro); si no, el próximo lunes (hoy no cuenta).
        - Sin recordatorio en marcha (F2-15) no se toca: es una pregunta fuera de tema.
        """
        if self.prev_parms().get("PendienteHora") and fechas.es_solo_franja(texto):
            return
        # F2-15: sin recordatorio en marcha, un día dicho no pide nada («¿Qué tiempo hará
        # mañana?»). El LLM ya lo deja vacío; poner aquí la fecha hacía preguntar «¿A qué hora?».
        # En marcha = el LLM ha sacado algún dato, o el agente acaba de preguntar algo.
        en_marcha = any(reminder.get(k) for k in ("Fecha", "Hora", "Texto")) or str(
            self.prev_parms().get("Estado") or "") in ("REM_CAPTURE", "REM_CONFIRM")
        if not en_marcha:
            return
        hoy = self.ahora().date()
        dicho = fechas.dia_nombrado(self.quitar_aviso(reminder, texto), hoy)
        if not dicho:
            return
        tipo, valor = dicho
        if tipo == "fecha":
            reminder["Fecha"] = valor
            return
        actual = fechas.parse_fecha(reminder.get("Fecha"), hoy)
        if actual and actual.weekday() == valor and 0 <= (actual - hoy).days <= 13:
            return
        dias = (valor - hoy.weekday()) % 7 or 7
        reminder["Fecha"] = (hoy + timedelta(days=dias)).strftime(fechas.FORMATO_FECHA)

    def descartar_hora_no_dicha(self, reminder, texto):
        """F2-13: «Recuérdame regar mañana», «avísame en un rato»: el usuario no ha dicho la hora
        y el LLM a veces se la inventa (el prompt le dice que no). Si el mensaje no dice nada de
        horas y antes no había ninguna, se borra y se pregunta «¿A qué hora?»."""
        if self.prev_parms().get("PendienteHora") or self.prev_reminder()["Hora"] or not reminder.get("Hora"):
            return
        if not fechas.menciona_hora(texto):
            reminder["Hora"] = ""

    def validateReminder(self, reminder):
        """Valida y normaliza un recordatorio.

        Devuelve {"ok", "mensaje", "instante", "reminder"}:
        - ok: True si fecha y hora son reales y el instante está en el futuro.
        - mensaje: qué falta o qué está mal (para el reloj); "" si ok.
        - instante: datetime del recordatorio si fecha y hora son válidas.
        - reminder: copia normalizada (Fecha DD-MM-YYYY, Hora HH:MM, tono válido).
        """
        normalizado = dict(reminder)
        normalizado["Texto"] = str(reminder.get("Texto") or "").strip()
        normalizado["Tono"] = fechas.normalizar_tono(reminder.get("Tono"))
        ahora = self.ahora()

        fecha_txt = str(reminder.get("Fecha") or "").strip()
        hora_txt = str(reminder.get("Hora") or "").strip()
        fecha = fechas.parse_fecha(fecha_txt, hoy=ahora.date()) if fecha_txt else None
        fin_de_dia = fechas.hora_fin_de_dia(hora_txt)
        if fin_de_dia:
            # «el viernes a las 12 de la noche» = fin del viernes = sábado 00:00.
            hora_txt = fin_de_dia
            if fecha:
                fecha = fecha + timedelta(days=1)
                fecha_txt = fecha.strftime(fechas.FORMATO_FECHA)
        hora = fechas.parse_hora(hora_txt) if hora_txt else None

        errores = []
        if fecha_txt and fecha is None:
            errores.append(f"La fecha {fecha_txt} no existe.")
            normalizado["Fecha"] = ""
        if hora_txt and hora is None:
            errores.append(f"La hora {hora_txt} no es válida.")
            normalizado["Hora"] = ""
        if fecha:
            normalizado["Fecha"] = fecha.strftime(fechas.FORMATO_FECHA)
        if hora:
            normalizado["Hora"] = hora.strftime(fechas.FORMATO_HORA)
            if fin_de_dia and not fecha:
                # Sin día todavía: se guarda «24:MM» para que, cuando diga el día, sea el
                # final de ese día (igual que «el viernes a las 12 de la noche»).
                normalizado["Hora"] = "24" + normalizado["Hora"][2:]

        def resultado(ok, mensaje, instante=None):
            return {"ok": ok, "mensaje": mensaje, "instante": instante, "reminder": normalizado}

        if errores:
            return resultado(False, " ".join(errores) + " Dímela otra vez.")
        if fecha and not hora and fecha < ahora.date():
            # «Recuérdame regar ayer a las 9»: decir ya que el día ha pasado, en vez de
            # preguntar antes si es de la mañana o de la tarde (visto con el LLM real).
            normalizado["Fecha"] = ""
            return resultado(False, f"El {fechas.fecha_legible(fecha)} ya ha pasado. "
                                    "Dime un día y una hora futuros.")
        if not fecha_txt and not hora_txt:
            return resultado(False, "¿Para qué día y a qué hora?")
        if not fecha_txt:
            return resultado(False, "¿Para qué día?")
        if not hora_txt:
            return resultado(False, "¿A qué hora?")

        instante = fechas.combinar(fecha, hora)
        if fechas.hora_inexistente(instante):
            # F2-13: el último domingo de marzo, en España, de las 2:00 se pasa a las 3:00: las
            # 2:30 de ese día no existen en el reloj (SPAIN_TZ). Antes se creaba igual.
            normalizado["Hora"] = ""
            return resultado(False, f"El {fechas.fecha_legible(instante)} las {fechas.hora_legible(instante)} "
                                    "no existen por el cambio de hora. Dime otra hora.")
        if instante <= ahora:
            return resultado(
                False,
                f"El {fechas.fecha_legible(instante)} a las {fechas.hora_legible(instante)} "
                "ya ha pasado. Dime una fecha y hora futuras.",
            )
        return resultado(True, "", instante)

    # ------------------------------------------------------------------
    # Procesado (efectos reales)
    # ------------------------------------------------------------------

    def processResponse(self):
        if getattr(self, "ruido", False):  # ya contestado en validateResponse
            return
        estado = self.chatGPTResponse["ModelParms"]["Estado"]

        if self.mover:
            self.handle_mover()  # funcionalidad 3: buscar, proponer o mover (crear y cancelar)
            return
        if estado in self.EXIT_STATES:
            self.end_conversation()
        elif estado == "REM_CREATE":
            self.handle_create_state()
        elif estado in self.INFO_STATES:
            self.handle_info_state()
        elif estado == "REM_CANCEL":
            self.handle_cancel_state()
        elif estado == "REM_CONFIRM":
            if not self.repetir_tal_cual:
                self.avisar_coincidencias()  # solo lee de Brain: nunca crea nada
            if self.prefijo:
                self.set_message(f"{self.prefijo}\n{self.chatGPTResponse['Message_text']}",
                                 f"{self.prefijo} {self.chatGPTResponse['Message_voice']}")
        # REM_WAITING_REQUEST, REM_CAPTURE, REM_CONFIRM: nunca se crea nada.

    def avisar_coincidencias(self):
        """Mejora: antes de confirmar, avisa si ya hay uno igual ese día o otro a esa hora.

        Solo avisa: el usuario decide con su «sí» como siempre. Si Brain falla al listar,
        se enseña el resumen sin aviso (no se bloquea la creación por no poder comprobarlo).
        """
        reminder = self.chatGPTResponse["ModelParms"]["Reminder"]
        fecha = fechas.parse_fecha(reminder.get("Fecha"))
        hora = fechas.parse_hora(reminder.get("Hora"))
        if not fecha or not hora:
            return
        cuando = fechas.combinar(fecha, hora)
        try:
            pendientes, _ = self.pendientes(limit=50)
        except Exception as error:
            if self.logger:
                self.logger.warning("No se pudo comprobar duplicados: %s", error)
            return
        duplicados, choques = consultas.coincidencias(pendientes, cuando, reminder.get("Texto"))
        hoy = self.ahora().date()
        resumen = self.chatGPTResponse["Message_text"].replace("\n¿Lo creo?", "")
        if duplicados:
            otro = duplicados[0]
            instante_otro = consultas.instante(otro)
            cuando_otro = consultas.cuando_hablado(instante_otro, hoy)
            etiqueta = consultas.etiqueta(otro)
            if not reminder.get("Texto") and instante_otro.replace(second=0) != cuando.replace(second=0):
                # Alarma sin texto y ese día ya hay otra, pero a OTRA hora: se avisa (decisión de
                # Eric) sin llamarla «igual», que no lo es (auditoría). Un «sí» la crea.
                self.set_message(
                    f'Ojo: ya tienes "{etiqueta}" {cuando_otro} (#{otro.get("reminder_id")}), '
                    f"a otra hora.\n{resumen}\n¿La pongo también?",
                    f"Ojo, ya tienes otra alarma {cuando_otro}. ¿La pongo también?",
                )
                return
            self.set_message(
                f'Ojo: ya tienes "{etiqueta}" {cuando_otro} (#{otro.get("reminder_id")}).\n'
                f"{resumen}\n¿Creo otro igual?",
                f"Ojo, ya tienes {etiqueta} {cuando_otro}. ¿Creo otro igual?",
            )
        elif choques:
            otro = choques[0]
            etiqueta = consultas.etiqueta(otro)
            hora_txt = fechas.hora_legible(cuando)
            self.set_message(
                f'A las {hora_txt} ya suena "{etiqueta}" (#{otro.get("reminder_id")}).\n'
                f"{resumen}\n¿Lo pongo igualmente?",
                f"A esa hora ya suena {etiqueta}. ¿Lo pongo igualmente?",
            )

    def handle_create_state(self):
        parms = self.chatGPTResponse["ModelParms"]
        # Se revalida justo antes de crear: puede haber pasado la hora mientras confirmaba.
        resultado = self.validateReminder(parms["Reminder"])
        parms["Reminder"] = resultado["reminder"]
        if parms.get("Validado") != "Si" or not resultado["ok"]:
            self.set_estado("REM_CAPTURE")
            self.set_message(resultado["mensaje"] or "Revisa los datos del recordatorio.",
                             tarjeta=tarjetas.ERROR)
            return

        try:
            creado = self.createReminder(parms["Reminder"], resultado["instante"])
        except Exception as error:  # el helper lanza excepción si Brain falla
            if self.logger:
                self.logger.exception("No se pudo crear el recordatorio: %s", error)
            self.set_estado("REM_CONFIRM", validado=True)
            self.set_message(
                "No he podido crear el recordatorio. ¿Lo intento otra vez?",
                "No he podido crearlo. ¿Lo intento otra vez?",
                tarjetas.ERROR,
            )
            return

        parms["Reminder"]["ReminderId"] = str(creado.get("reminder_id") or "")
        pantalla, voz = self.describir(resultado["instante"], parms["Reminder"])
        self.despues_de_hacer(creado, f"Recordatorio creado.\n{pantalla}", "Recordatorio creado.",
                              ultimo=dict(parms["Reminder"]))

    # Tras crear o mover, la conversación sigue abierta (decisión 2026-11-29-no-cerrar-tras-crear):
    # así lo siguiente va a este agente y no a la charla de Brain.
    SIGUE_TRAS_CREAR = "¿Algo más? Di salir para terminar."

    def despues_de_hacer(self, creado, texto, voz, ultimo=None):
        """Anuncia lo hecho y deja el estado vacío (con UltimoCreado, para avisar si se pide otro
        igual). Con el estado vacío, un «sí» después no crea nada: crear exige que el mensaje
        anterior fuera el resumen (REM_CONFIRM)."""
        if self.should_end_conversation_after_create(creado):
            self.set_message(texto, voz, tarjetas.OK)
            self.end_conversation()
            return
        self.set_message(f"{texto}\n{self.SIGUE_TRAS_CREAR}", f"{voz} ¿Algo más?", tarjetas.OK)
        nuevo = self.build_default_state()
        if ultimo:
            nuevo["ModelParms"]["UltimoCreado"] = ultimo
        nuevo["Message_text"] = self.chatGPTResponse["Message_text"]
        nuevo["Message_voice"] = self.chatGPTResponse["Message_voice"]
        self.chatGPTResponse = nuevo

    def ultimo_creado(self):
        """El último recordatorio creado en esta conversación (como Reminder) o None."""
        for parms in (self.chatGPTResponse.get("ModelParms"), self.prev_parms()):
            ultimo = parms.get("UltimoCreado") if isinstance(parms, dict) else None
            if isinstance(ultimo, dict) and ultimo.get("ReminderId"):
                return ultimo
        return None

    def createReminder(self, reminder, instante=None):
        """Crea el recordatorio en Brain. Devuelve el `reminder` creado o lanza excepción."""
        if instante is None:
            instante = fechas.combinar(
                fechas.parse_fecha(reminder["Fecha"]), fechas.parse_hora(reminder["Hora"])
            )
        respuesta = self.brain_api["create_reminder"](
            text=reminder.get("Texto") or "",
            scheduled_at=fechas.a_scheduled_at(instante),
            tone=fechas.normalizar_tono(reminder.get("Tono")),
        )
        creado = respuesta.get("reminder") if isinstance(respuesta, dict) else None
        if not isinstance(creado, dict) or not creado.get("reminder_id"):
            raise RuntimeError(f"Respuesta inesperada de Brain: {respuesta!r}")
        return creado

    # ------------------------------------------------------------------
    # Opcionales: listar y cancelar
    # ------------------------------------------------------------------

    def pendientes(self, limit):
        """Recordatorios pendientes de Brain, ordenados. Lanza excepción si Brain falla."""
        resultado = self.brain_api["list_reminders"](include_closed=False, limit=limit)
        reminders = resultado.get("reminders") if isinstance(resultado, dict) else None
        if not isinstance(reminders, list):
            raise RuntimeError(f"Respuesta inesperada de Brain: {resultado!r}")
        return consultas.ordenar([r for r in reminders if isinstance(r, dict)]), resultado

    def aviso_recordatorio_a_medias(self):
        reminder = self.chatGPTResponse["ModelParms"]["Reminder"]
        if reminder.get("Fecha") or reminder.get("Hora") or reminder.get("Texto"):
            return "\nTu recordatorio nuevo sigue a medias."
        return ""

    def handle_info_state(self):
        """REM_INFO_LIST: lista los pendientes. No cierra la conversación ni toca el
        recordatorio que se estuviera creando."""
        self.set_estado("REM_INFO_LIST")
        hoy = self.ahora().date()
        # «¿Qué tengo mañana?» / «el viernes» / «el 5 de diciembre»: solo los de ese día.
        frase = normalizar_frase(self.userMessageText)
        # «¿Qué tengo esta semana / el fin de semana / la semana que viene?»: esos días.
        rango = fechas.rango_consultado(frase, hoy)
        dia = None if rango else fechas.dia_consultado(frase, hoy)
        try:
            reminders, resultado = self.pendientes(limit=50 if dia or rango else 5)
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo listar: %s", error)
            self.set_message("No puedo consultar los recordatorios ahora.", tarjeta=tarjetas.ERROR)
            return
        try:
            total = int(resultado.get("count") or 0)
        except (TypeError, ValueError):
            total = 0
        if rango:
            pantalla, voz = consultas.texto_rango(reminders, *rango, hoy)
            if total > len(reminders):
                pantalla += "\n(puede haber más)"
        elif dia:
            pantalla, voz = consultas.texto_dia(reminders, dia, hoy)
            if total > len(reminders):
                pantalla += "\n(puede haber más)"
        else:
            pantalla, voz = consultas.texto_lista(reminders, self.ahora())
            if total > len(reminders):
                pantalla += f"\n(y {total - len(reminders)} más)"
        self.set_message(pantalla + self.aviso_recordatorio_a_medias(), voz, tarjetas.INFO)

    def handle_cancel_state(self):
        """REM_CANCEL: busca el recordatorio, pide confirmación y solo cancela tras un «sí».

        Nunca elige por el usuario: con número se comprueba que existe y está pendiente;
        sin número, solo se propone si un único pendiente encaja con el texto.
        """
        parms = self.chatGPTResponse["ModelParms"]
        if self.cancelar_confirmado:
            self.cancelar_confirmado_ahora(parms)
            return

        parms.pop("PendienteCancelar", None)
        self.set_estado("REM_CANCEL")
        try:
            reminders, _ = self.pendientes(limit=50)
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo listar para cancelar: %s", error)
            self.set_message("No puedo consultar los recordatorios ahora.", tarjeta=tarjetas.ERROR)
            return
        if not reminders:
            self.salir_de_cancelar()
            self.set_message("No tienes recordatorios pendientes." + self.aviso_recordatorio_a_medias(),
                             tarjeta=tarjetas.INFO)
            return

        texto = normalizar_frase(self.userMessageText)
        reminder_id = consultas.id_en_texto(texto) or self.cancelar_id
        if reminder_id and reminder_id == self.id_del_llm and not self.dice_el_numero(texto, reminder_id):
            # F2-13: «cancela el de vacunar» con ReminderId 12 del LLM proponía «¿Cancelo el #12
            # regar?». El número del LLM solo vale si el usuario dice un número.
            reminder_id = ""
        if self.cancelar_excluir:
            # «no, el otro» (F2-13): el que se propuso no es; si solo queda uno, ese.
            reminders = [r for r in reminders if str(r.get("reminder_id")) != self.cancelar_excluir]
            if not reminders:
                self.salir_de_cancelar()
                self.set_message("No tienes otro recordatorio pendiente." + self.aviso_recordatorio_a_medias(),
                                 tarjeta=tarjetas.INFO)
                return
            if len(reminders) == 1:
                self.proponer_cancelar(parms, reminders[0])
                return
            texto = ""  # «no el otro» no sirve para buscar por el texto
        lista = "\n".join(consultas.describir_corto(r) for r in reminders[:5])
        if reminder_id:
            elegido = next((r for r in reminders if str(r.get("reminder_id")) == reminder_id), None)
            if not elegido:
                self.set_message(
                    f"No encuentro el recordatorio {reminder_id}. Pendientes:\n{lista}",
                    f"No encuentro el recordatorio {reminder_id}.",
                    tarjetas.ERROR,
                )
                return
            self.proponer_cancelar(parms, elegido)
            return

        candidatos = consultas.buscar_por_texto(reminders, texto)
        # F2-13: «cancela el de las 9», «borra la alarma de mañana»: también por la hora o el día
        # que tiene (antes solo por el texto, y se enseñaba la lista entera). Mismo criterio
        # que al mover (handle_mover).
        por_hora, sin_hora = consultas.buscar_por_hora(reminders, texto)
        dia = fechas.dia_consultado(texto, self.ahora().date()) if texto else None
        if por_hora is not None or dia:
            claves = consultas.palabras_clave(sin_hora, consultas.VACIAS_MOVER)
            candidatos = (consultas.buscar_por_texto(reminders, sin_hora, consultas.VACIAS_MOVER)
                          if claves else list(reminders))
            if por_hora is not None:
                candidatos = [r for r in candidatos if r in por_hora]
            if dia:
                candidatos = [r for r in candidatos
                              if consultas.instante(r) and consultas.instante(r).date() == dia]
        if len(candidatos) == 1:
            self.proponer_cancelar(parms, candidatos[0])
            return
        opciones = candidatos if candidatos else reminders
        lineas = "\n".join(consultas.describir_corto(r) for r in opciones[:5])
        self.set_message(f"¿Cuál cancelo? Dime el número.\n{lineas}", "¿Cuál cancelo? Dime el número.",
                         tarjetas.ELIGE)

    @staticmethod
    def dice_el_numero(texto, numero):
        """True si el usuario dice el número `numero` (con cifras, fuera de las horas) o algún
        número en palabras («el trece»: ese lo traduce el LLM)."""
        cifras = [str(int(n)) for n in re.findall(r"\d+", fechas.quitar_horas(texto))]
        return str(int(numero)) in cifras or consultas.dice_numero_en_palabras(texto)

    def proponer_cancelar(self, parms, reminder):
        descripcion = consultas.describir_corto(reminder)
        parms["PendienteCancelar"] = {"id": str(reminder.get("reminder_id")), "desc": descripcion}
        cuando = consultas.instante(reminder)
        hablado = consultas.etiqueta(reminder)
        if cuando:
            hablado += " " + consultas.cuando_hablado(cuando, self.ahora().date())
        self.set_message(f"¿Cancelo el {descripcion}?", f"¿Cancelo {hablado}?", tarjetas.CONFIRMA)

    def salir_de_cancelar(self):
        """Tras cancelar (o si no hay nada que cancelar) se vuelve a lo de antes. Si el
        estado se quedaba en REM_CANCEL, un «el 5» posterior (un día) se tomaba como el
        número del recordatorio a cancelar (auditoría)."""
        self.set_estado("REM_CAPTURE" if self.aviso_recordatorio_a_medias() else "REM_WAITING_REQUEST")

    def cancelar_confirmado_ahora(self, parms):
        pendiente = parms.pop("PendienteCancelar", None) or {}
        self.set_estado("REM_CANCEL")
        try:
            resultado = self.brain_api["cancel_reminder"](pendiente["id"])
            ok = isinstance(resultado, dict) and resultado.get("updated") is True
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo cancelar: %s", error)
            ok = False
        if not ok:
            # Se sigue preguntando por el mismo: un «sí» lo vuelve a intentar.
            parms["PendienteCancelar"] = pendiente
            self.set_message("No he podido cancelarlo. ¿Lo intento otra vez?", tarjeta=tarjetas.ERROR)
            return
        self.salir_de_cancelar()
        self.set_message(
            f"Cancelado: {pendiente.get('desc', '#' + str(pendiente['id']))}."
            + self.aviso_recordatorio_a_medias(),
            "Cancelado.",
            tarjetas.OK,
        )

    # ------------------------------------------------------------------
    # Funcionalidad 3: mover (lo que habla con Brain)
    # ------------------------------------------------------------------

    def handle_mover(self):
        parms = self.chatGPTResponse["ModelParms"]
        parms.pop("PendienteMover", None)
        accion = self.mover["accion"]
        if accion == "confirmado":
            self.mover_ahora(parms, self.mover["datos"])
            return
        if accion == "calcular":
            self.proponer_mover(parms, self.mover["datos"], self.mover["texto"])
            return
        # accion == "buscar": cuál es. Nunca se elige por el usuario (como al cancelar).
        try:
            reminders, _ = self.pendientes(limit=100)
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo listar para mover: %s", error)
            self.set_estado("REM_WAITING_REQUEST")
            self.set_message("No puedo consultar los recordatorios ahora.", tarjeta=tarjetas.ERROR)
            return
        if not reminders:
            self.set_estado("REM_WAITING_REQUEST")
            self.set_message("No tienes recordatorios pendientes.", tarjeta=tarjetas.INFO)
            return
        texto, rid = self.mover["texto"], self.mover.get("id")
        cambio = self.mover.get("cambio") or {}
        if rid:
            elegido = next((r for r in reminders if str(r.get("reminder_id")) == str(rid)), None)
            if not elegido:
                self.preguntar_cual_mover(parms, reminders, texto, f"No encuentro el recordatorio {rid}.", cambio)
                return
        else:
            candidatos = consultas.buscar_por_texto(reminders, texto, consultas.VACIAS_MOVER)
            # «Pasa el de las 9 a las 10»: se busca por la hora que tiene ahora, y esa hora
            # se quita de la frase para que el destino sea la otra (las 10).
            por_hora, sin_origen = consultas.buscar_por_hora(reminders, texto)
            if por_hora is not None:
                texto = sin_origen
                candidatos = [r for r in candidatos if r in por_hora] if candidatos else por_hora
            if len(candidatos) != 1:
                inicio = "" if candidatos else "No encuentro ese recordatorio."
                self.preguntar_cual_mover(parms, candidatos or reminders, texto, inicio, cambio)
                return
            elegido = candidatos[0]
        cuando = consultas.instante(elegido)
        datos = {
            "id": str(elegido.get("reminder_id")),
            "texto": str(elegido.get("text") or "").strip(),
            "scheduled_at": cuando.strftime(fechas.FORMATO_BRAIN) if cuando else "",
            "tono": fechas.normalizar_tono(elegido.get("tone")),
        }
        datos.update({"nuevo_" + k: v for k, v in cambio.items()})
        self.proponer_mover(parms, datos, texto)

    def preguntar_cual_mover(self, parms, opciones, texto, inicio="", cambio=None):
        opciones = opciones[:5]
        parms["PendienteMover"] = {"elegir": [str(r.get("reminder_id")) for r in opciones], "frase": texto}
        if cambio:
            parms["PendienteMover"]["cambio"] = dict(cambio)
        self.set_estado("REM_CAPTURE")
        lineas = "\n".join(consultas.describir_corto(r) for r in opciones)
        verbo = "cambio" if cambio else "muevo"
        pregunta = f"{inicio} ¿Cuál {verbo}? Dime el número.".strip()
        self.set_message(f"{pregunta}\n{lineas}", pregunta, tarjetas.ELIGE)

    @staticmethod
    def frase_destino(texto, datos):
        """La frase sin el texto del recordatorio ni su número, para leer solo adónde va
        («pasa el 14 a las 6» no es «el día 14»)."""
        aviso = normalizar_frase(datos.get("texto"))
        if aviso and aviso in texto:
            texto = texto.replace(aviso, " ")
        texto = consultas.RE_ID.sub(" ", texto)
        texto = re.sub(
            r"\b((?:" + _VERBOS_MOVER + r")\s+(?:el|la)\s+)(?:numero\s+|recordatorio\s+)?#?"
            + re.escape(str(datos.get("id") or "")) + r"\b", r"\1", texto)
        return re.sub(r"\s+", " ", texto).strip()

    def destino_mover(self, antes, frase):
        """Nuevo datetime del recordatorio que estaba en `antes`, según la frase, o None.

        - «dentro de una hora» -> desde ahora.
        - «retrasa media hora», «adelanta una hora», «10 minutos más tarde» -> desde `antes`.
        - «a las 10», «al lunes», «a mañana a las 10 y media» -> lo que no se dice se queda
          (el día o la hora de antes). «A las 10» sin mañana/tarde: la más cercana a la hora
          que tenía (la pregunta enseña la hora en 24 h y el usuario confirma).
        """
        relativo = fechas.minutos_relativos(frase)
        if relativo is not None:
            return fechas.sumar_minutos(self.ahora(), relativo)
        minutos = fechas.desplazamiento(frase)
        if minutos is not None:
            return antes + timedelta(minutes=minutos)
        dia = fechas.dia_consultado(re.sub(r"\bal\b", "el", frase), self.ahora().date())
        hora = fechas.hora_con_minutos(frase)
        # «pásalo a mediodía / a medianoche» (F2-13): antes preguntaba «¿A qué día u hora?».
        sin_numero = None if hora else fechas.hora_sin_numero(frase)
        if not dia and not hora and not sin_numero:
            return None
        dia = dia or antes.date()
        if not hora and not sin_numero:
            return datetime.combine(dia, antes.time())
        h, m, pos = hora or (0, 0, 0)
        if sin_numero:
            hhmm = sin_numero
        elif 1 <= h <= 12:
            base = datetime.min.replace(hour=h % 12, minute=m).time()
            franja = fechas.franja_para(base, frase[pos:], estricta=True)
            if not franja:
                return datetime.combine(dia, fechas.hora_mas_cercana(h, m, antes.time()))
            hhmm = fechas.aplicar_franja(base, franja)
        else:
            hhmm = f"{h:02d}:{m:02d}"
        fin_de_dia = fechas.hora_fin_de_dia(hhmm)  # «a las 12 de la noche» = final de ese día
        if fin_de_dia:
            return datetime.combine(dia + timedelta(days=1), fechas.parse_hora(fin_de_dia))
        return datetime.combine(dia, fechas.parse_hora(hhmm))

    def proponer_mover(self, parms, datos, texto):
        """Calcula adónde va y pregunta «¿Muevo "regar" de las 9 a las 10?». No toca Brain."""
        claves = ("id", "texto", "scheduled_at", "tono", "nuevo_texto", "nuevo_tono")
        datos = {k: datos.get(k, "") for k in claves if k in datos or not k.startswith("nuevo_")}
        cambia = bool(datos.get("nuevo_texto") or datos.get("nuevo_tono"))
        parms["PendienteMover"] = dict(datos)
        etiqueta = f'"{datos["texto"]}"' if datos["texto"] else "la alarma"
        try:
            antes = datetime.strptime(datos["scheduled_at"], fechas.FORMATO_BRAIN)
        except ValueError:
            parms.pop("PendienteMover", None)
            self.set_estado("REM_WAITING_REQUEST")
            self.set_message(f"No sé a qué hora está el #{datos['id']}: no lo puedo mover.", tarjeta=tarjetas.ERROR)
            return
        despues = self.destino_mover(antes, self.frase_destino(texto, datos))
        if despues is None and cambia:
            despues = antes  # solo cambia el tono o el texto: misma hora
        self.set_estado("REM_CAPTURE")
        if cambia and despues == antes and antes > self.ahora():
            parms["PendienteMover"].update({
                "Fecha": antes.strftime(fechas.FORMATO_FECHA),
                "Hora": antes.strftime(fechas.FORMATO_HORA),
            })
            self.set_estado("REM_CONFIRM", validado=True)
            pantalla, voz = consultas.describir_cambio(datos, antes)
            self.set_message(pantalla, voz)
            return
        if despues is None:
            self.set_message(f"¿A qué día u hora paso {etiqueta}?", f"¿A qué día u hora lo paso?")
            return
        if despues <= self.ahora():
            self.set_message(
                f"El {fechas.fecha_legible(despues)} a las {fechas.hora_legible(despues)} ya ha "
                "pasado. Dime otra hora.", "Esa hora ya ha pasado. Dime otra.")
            return
        if despues == antes:
            self.set_message(f"{etiqueta} ya está a esa hora. ¿A qué día u hora lo paso?",
                             "Ya está a esa hora. ¿Adónde lo paso?")
            return
        parms["PendienteMover"].update({
            "Fecha": despues.strftime(fechas.FORMATO_FECHA),
            "Hora": despues.strftime(fechas.FORMATO_HORA),
        })
        self.set_estado("REM_CONFIRM", validado=True)  # validado por el código; falta el «sí»
        pantalla, voz = consultas.describir_movimiento(datos["texto"], antes, despues, self.ahora().date())
        self.set_message(pantalla, voz)

    def mover_ahora(self, parms, datos):
        """Tras el «sí»: PRIMERO crea el nuevo y SOLO si sale bien cancela el viejo."""
        self.set_estado("REM_CREATE", validado=True)
        etiqueta = f'"{datos["texto"]}"' if datos.get("texto") else "la alarma"
        antes = datetime.strptime(datos["scheduled_at"], fechas.FORMATO_BRAIN)
        nuevo = datetime.strptime(f'{datos["Fecha"]} {datos["Hora"]}',
                                  f"{fechas.FORMATO_FECHA} {fechas.FORMATO_HORA}")

        def otra_vez(pantalla, voz):
            # El viejo sigue intacto: un «sí» lo vuelve a intentar.
            parms["PendienteMover"] = copy.deepcopy(datos)
            self.set_estado("REM_CONFIRM", validado=True)
            self.set_message(pantalla, voz, tarjetas.ERROR)

        if nuevo <= self.ahora():  # ha pasado la hora mientras confirmaba
            parms["PendienteMover"] = {k: v for k, v in datos.items() if k not in ("Fecha", "Hora")}
            self.set_estado("REM_CAPTURE")
            self.set_message(f"El {fechas.fecha_legible(nuevo)} a las {fechas.hora_legible(nuevo)} "
                             "ya ha pasado. Dime otra hora.", "Esa hora ya ha pasado. Dime otra.")
            return
        # 0. El viejo tiene que seguir pendiente (si ya ha sonado o se ha cancelado, no se mueve).
        try:
            reminders, _ = self.pendientes(limit=100)
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo listar para mover: %s", error)
            otra_vez("No puedo consultar los recordatorios ahora. ¿Lo intento otra vez?",
                     "No puedo consultar ahora. ¿Lo intento otra vez?")
            return
        if not any(str(r.get("reminder_id")) == str(datos["id"]) for r in reminders):
            self.set_estado("REM_WAITING_REQUEST")
            self.set_message(f"El #{datos['id']} ya no está pendiente: no muevo nada.", tarjeta=tarjetas.ERROR)
            return
        # 1. PRIMERO se crea el nuevo. Si falla, no se cancela nada: el viejo sigue tal cual.
        try:
            creado = self.createReminder({"Texto": datos.get("nuevo_texto") or datos["texto"],
                                          "Tono": datos.get("nuevo_tono") or datos["tono"]}, nuevo)
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo crear el nuevo al mover: %s", error)
            otra_vez(f"No he podido moverlo: {etiqueta} sigue el {antes:%d/%m} a las {antes:%H:%M}. "
                     "¿Lo intento otra vez?", "No he podido moverlo. ¿Lo intento otra vez?")
            return
        nuevo_id = str(creado.get("reminder_id"))
        # 2. SOLO si se ha creado el nuevo, se cancela el viejo.
        try:
            resultado = self.brain_api["cancel_reminder"](datos["id"])
            ok = isinstance(resultado, dict) and resultado.get("updated") is True
        except Exception as error:
            if self.logger:
                self.logger.exception("No se pudo cancelar el viejo al mover: %s", error)
            ok = False
        if not ok:
            # No se pierde nada: hay dos. Se avisa para que cancele el viejo (no se reintenta
            # el movimiento entero, que crearía un tercero).
            self.set_estado("REM_WAITING_REQUEST")
            self.set_message(
                f"He creado el nuevo (#{nuevo_id}), pero no he podido cancelar el de antes "
                f"(#{datos['id']}). Dime: cancela el recordatorio {datos['id']}.",
                "He creado el nuevo, pero no he podido cancelar el de antes.", tarjetas.ERROR)
            return
        if datos.get("nuevo_texto"):
            etiqueta = f'"{datos["nuevo_texto"]}"'
        hecho = "Movido" if nuevo != antes else "Cambiado"
        tono = f', {datos["nuevo_tono"]}' if datos.get("nuevo_tono") else ""
        self.despues_de_hacer(
            creado,
            f"{hecho}: {etiqueta}\n{fechas.fecha_legible(nuevo)} a las {fechas.hora_legible(nuevo)}{tono} (#{nuevo_id}).",
            f"{hecho}.")

    def should_end_conversation_after_create(self, created_result):
        # No se cierra (docs/decisiones/2026-11-29-no-cerrar-tras-crear.md): si se cerrara, Brain
        # volvería a elegir agente con la frase siguiente (F2-09).
        return False

    @staticmethod
    def texto_para_reloj(texto):
        """El reloj muestra « » como "?" (watch_ui.cpp, asciiTextForNativeFont)."""
        return (texto or "").replace("«", '"').replace("»", '"')

    @staticmethod
    def tarjeta_de_error(mensaje):
        """Si el mensaje solo pide lo que falta («¿A qué hora?»), burbuja normal. Si explica
        un dato malo («Esa hora ya ha pasado…»), tarjeta [ERROR]."""
        return None if (mensaje or "").strip().startswith("¿") else tarjetas.ERROR

    def set_message(self, text, voice_text=None, tarjeta=None):
        """tarjeta: tarjetas.INFO/ELIGE/CONFIRMA/OK/ERROR o None ([SIGO]). Va solo en `reply`."""
        text = tarjetas.quitar(self.texto_para_reloj(text))
        voice_text = tarjetas.quitar(self.texto_para_reloj(voice_text)) if voice_text else voice_text
        message_text = (text or "").strip() or "Indicame que necesitas."
        message_voice = (voice_text or message_text).strip() or message_text
        self.chatGPTResponse["Message_text"] = message_text
        self.chatGPTResponse["Message_voice"] = message_voice
        self._tarjeta = tarjeta

    def tarjeta_final(self):
        if self._tarjeta:
            return self._tarjeta
        # El resumen y los avisos de «ya tienes otro» esperan un sí: tarjeta de confirmar.
        estado = str((self.chatGPTResponse.get("ModelParms") or {}).get("Estado") or "")
        # Lo demás, [SIGO]: el reloj distingue así lo nuestro de Brain charlando.
        return tarjetas.CONFIRMA if estado == "REM_CONFIRM" else tarjetas.SIGO

    def evitar_bucle(self):
        """F2-13: si el reloj iba a repetir lo mismo que en el mensaje anterior («¿Qué recordatorio
        quieres retrasar?» dos veces, registro de Luca 01:41), se dice qué se espera con un
        ejemplo y «di salir para terminar». Solo cambia el texto; el estado sigue igual. No en
        las consultas (repetir la lista es la respuesta) ni al cerrar."""
        estado = str((self.chatGPTResponse.get("ModelParms") or {}).get("Estado") or "")
        if (self.delete_conversation_requested or getattr(self, "ruido", False)
                or estado in self.INFO_STATES or estado in self.EXIT_STATES):
            return
        nuevo = bucles.orientar(self.chatGPTResponse.get("Message_text"),
                                self.chatGPTResponse.get("Message_voice"),
                                self.texto_anterior, bucles.pista_recordatorios)
        if nuevo:
            self.chatGPTResponse["Message_text"], self.chatGPTResponse["Message_voice"] = nuevo

    def build_result(self):
        self.evitar_bucle()
        # UltimoCreado sigue mientras la conversación siga abierta (el LLM no lo copia).
        parms = self.chatGPTResponse.get("ModelParms")
        ultimo = self.prev_parms().get("UltimoCreado")
        if (isinstance(parms, dict) and isinstance(ultimo, dict) and "UltimoCreado" not in parms
                and not self.delete_conversation_requested):
            parms["UltimoCreado"] = ultimo
        reply = tarjetas.quitar(self.chatGPTResponse.get("Message_text") or "").strip() or "Indicame que necesitas."
        voice_reply = tarjetas.quitar(self.chatGPTResponse.get("Message_voice") or reply).strip() or reply
        result = {
            "reply": tarjetas.poner(reply, self.tarjeta_final()),
            "voice_reply": voice_reply,
            "delete_conversation": self.delete_conversation_requested,
            "agent_state": self.chatGPTResponse,
        }
        historial.registrar(self.AGENT_NAME, self.payload, result,
                            llm=self._llm_original)
        return result
