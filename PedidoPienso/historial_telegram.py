"""Copia el historial del reloj en un chat de Telegram.

Cada vez que un agente responde al reloj, `registrar()` manda a Telegram:
- al empezar una conversación, un aviso con el agente y la fecha;
- lo que dijo el granjero, marcado como «Tú»;
- la respuesta del asistente, como respuesta a ese mensaje (se ve enlazada a él), con el
  paso de la conversación en palabras normales y, si cambian, los datos del pedido o del
  recordatorio en una ficha. Al cerrar la conversación lo dice.

Telegram no deja que un bot escriba en nombre de la persona: los dos mensajes salen del
bot, pero cada uno lleva quién habla y la respuesta va enlazada a la pregunta.

Solo suena el móvil cuando se crea un pedido o un recordatorio; lo demás llega en silencio.

Reglas para que nunca moleste al agente:
- Solo se activa con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` (variables de entorno o el
  archivo `.env` de la raíz, que no va a git). Sin ellos no hace nada.
- Solo envía desde el servidor del reloj (`python app.py`). `tools/chat.py`, los
  escenarios y los tests no envían nada, salvo con `TELEGRAM_HISTORIAL=1`.
  `TELEGRAM_HISTORIAL=0` lo apaga siempre.
- Envía en un hilo aparte, en orden, con timeout corto: el reloj no espera a Telegram.
- Cualquier fallo de Telegram se escribe en el log y se ignora.
"""

import html
import logging
import os
import queue
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

from PedidoPienso import tarjetas

RAIZ = Path(__file__).resolve().parent.parent  # raíz del repo (.env)
API_URL = "https://api.telegram.org/bot{token}/{metodo}"
TIMEOUT_SEGUNDOS = 5
MAX_CARACTERES = 4000  # Telegram corta en 4096
MAX_ESPERA_LIMITE = 10  # segundos que esperamos como mucho si Telegram pide frenar

NOMBRES_AGENTE = {"PedidoPienso": "Pedido de pienso", "Recordatorios": "Recordatorios"}

# Paso de la conversación, dicho como lo entendería el granjero.
PASOS = {
    "PP_WAITING_REQUEST": "Esperando qué quieres hacer",
    "PP_CAPTURE": "Recogiendo los datos del pedido",
    "PP_CONFIRM": "Esperando que confirmes el pedido",
    "PP_CREATE": "Creando el pedido",
    "PP_INFO_FARMS": "Consulta de granjas",
    "PP_INFO_SILOS": "Consulta de silos",
    "PP_INFO_PROGRAM": "Consulta del programa de alimentación",
    "PP_INFO_PEDIDO": "Consulta del pedido",
    "PP_INFO_PIENSOS": "Consulta de piensos",
    "PP_EXIT": "Pedido cancelado",
    "REM_WAITING_REQUEST": "Esperando qué quieres hacer",
    "REM_CAPTURE": "Recogiendo los datos del recordatorio",
    "REM_CONFIRM": "Esperando que confirmes el recordatorio",
    "REM_CREATE": "Creando el recordatorio",
    "REM_INFO_LIST": "Consulta de recordatorios pendientes",
    "REM_CANCEL": "Cancelar un recordatorio",
    "REM_EXIT": "Saliste de recordatorios",
}
CREADO = {"PP_CREATE": "Pedido creado", "REM_CREATE": "Recordatorio creado"}

# La tarjeta con la que el reloj pinta la respuesta ([CONFIRMA]…), dicha en palabras.
TARJETAS = {
    tarjetas.INFO: "información",
    tarjetas.ELIGE: "elige una opción",
    tarjetas.CONFIRMA: "para confirmar",
    tarjetas.OK: "hecho",
    tarjetas.ERROR: "revisa",
}

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

logger = logging.getLogger("historial_telegram")

_config = None
_cola = None
_hilo = None
_lock = threading.Lock()


# ----------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------

def leer_env(ruta=None):
    """Lee un `.env` sencillo (CLAVE=valor por línea)."""
    ruta = Path(ruta) if ruta else RAIZ / ".env"
    valores = {}
    if not ruta.is_file():
        return valores
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def config():
    """Token y chat_id: primero variables de entorno, luego el `.env`."""
    global _config
    if _config is None:
        env = leer_env()
        _config = {
            clave: (os.environ.get(clave) or env.get(clave) or "").strip()
            for clave in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_HISTORIAL")
        }
    return _config


def es_servidor_reloj():
    principal = getattr(sys.modules.get("__main__"), "__file__", "") or ""
    return Path(principal).name == "app.py"


def activo():
    cfg = config()
    if not (cfg["TELEGRAM_BOT_TOKEN"] and cfg["TELEGRAM_CHAT_ID"]):
        return False
    interruptor = cfg["TELEGRAM_HISTORIAL"].lower()
    if interruptor in ("0", "no", "false", "off"):
        return False
    if interruptor in ("1", "si", "sí", "true", "on"):
        return True
    return es_servidor_reloj()


# ----------------------------------------------------------------------
# Textos legibles
# ----------------------------------------------------------------------

def _e(texto):
    return html.escape(str(texto or "").strip(), quote=False)


def _parms(estado_agente):
    parms = (estado_agente or {}).get("ModelParms") if isinstance(estado_agente, dict) else None
    return parms if isinstance(parms, dict) else {}


def _codigo_estado(estado_agente):
    return str(_parms(estado_agente).get("Estado") or "").strip().upper()


def paso_legible(codigo, cerrada=False):
    if codigo in CREADO and cerrada:
        return CREADO[codigo]
    if codigo in PASOS:
        return PASOS[codigo]
    if not codigo:
        return ""
    # Estado desconocido: «PP_ALGO_NUEVO» -> «Algo nuevo»
    return re.sub(r"^(PP|REM)_", "", codigo).replace("_", " ").capitalize()


def fecha_legible(valor):
    """«2026-11-30» o «20261130» -> «lunes 30/11/2026». Si no se entiende, tal cual."""
    texto = str(valor or "").strip()
    for formato in ("%Y-%m-%d", "%Y%m%d", "%d/%m/%Y"):
        try:
            dia = datetime.strptime(texto, formato).date()
        except ValueError:
            continue
        return f"{DIAS[dia.weekday()]} {dia:%d/%m/%Y}"
    return texto


def kilos_legibles(valor):
    texto = str(valor or "").strip()
    limpio = texto.lower().replace("kg", "").replace("kilos", "").strip()
    if re.fullmatch(r"\d+(\.0+)?", limpio):
        return f"{int(float(limpio)):,} kg".replace(",", ".")
    return texto or "sin kilos"


def _numero(valor):
    limpio = str(valor or "").lower().replace("kg", "").strip()
    try:
        return float(limpio)
    except ValueError:
        return None


def ficha_pedido(parms, nombres=None):
    nombres = nombres or {}
    granjas = nombres.get("granjas") or {}
    piensos = nombres.get("piensos") or {}
    pedidos = parms.get("Pedido")
    if isinstance(pedidos, dict):
        pedidos = [pedidos]
    pedidos = [p for p in pedidos if isinstance(p, dict)] if isinstance(pedidos, list) else []
    pedidos = [p for p in pedidos if p.get("Granja") or p.get("Lineas")]
    bloques = []
    for i, pedido in enumerate(pedidos, 1):
        titulo = "Pedido" if len(pedidos) == 1 else f"Pedido {i} de {len(pedidos)}"
        lineas = [f"<b>{titulo}</b>"]
        codigo = str(pedido.get("Granja") or "").strip()
        if codigo:
            nombre = granjas.get(codigo)
            lineas.append(f"Granja: {_e(nombre)} ({_e(codigo)})" if nombre else f"Granja: {_e(codigo)}")
        else:
            lineas.append("Granja: falta")
        if pedido.get("LoteGranja"):
            lineas.append(f"Lote: {_e(pedido['LoteGranja'])}")
        if pedido.get("FechaPedido"):
            lineas.append(f"Entrega: {_e(fecha_legible(pedido['FechaPedido']))}")
        total = 0.0
        for linea in pedido.get("Lineas") or []:
            if not isinstance(linea, dict):
                continue
            pienso = str(linea.get("Pienso") or "").strip()
            nombre_pienso = pienso or "pienso sin decir"
            if pienso and piensos.get(pienso):
                nombre_pienso = f"{pienso} ({piensos[pienso]})"
            partes = linea.get("LineasPienso") or []
            if not partes:
                lineas.append(f"- {_e(nombre_pienso)}: faltan kilos y silo")
            for parte in partes:
                if not isinstance(parte, dict):
                    continue
                kilos = _numero(parte.get("Kilos"))
                total += kilos or 0
                silo = str(parte.get("Silo") or "").strip()
                donde = f"silo {_e(silo)}" if silo else "silo sin decir"
                lineas.append(
                    f"- {_e(nombre_pienso)}: {_e(kilos_legibles(parte.get('Kilos')))} en el {donde}"
                )
        if total:
            lineas.append(f"Total: {kilos_legibles(int(total))}")
        bloques.append("\n".join(lineas))
    return "\n\n".join(bloques)


def ficha_recordatorio(parms):
    reminder = parms.get("Reminder")
    if not isinstance(reminder, dict):
        return ""
    if not any(reminder.get(c) for c in ("Fecha", "Hora", "Texto")):
        return ""
    lineas = ["<b>Recordatorio</b>"]
    lineas.append(f"Día: {_e(fecha_legible(reminder.get('Fecha')))}" if reminder.get("Fecha") else "Día: falta")
    lineas.append(f"Hora: {_e(reminder.get('Hora'))}" if reminder.get("Hora") else "Hora: falta")
    lineas.append(f"Texto: {_e(reminder.get('Texto'))}" if reminder.get("Texto") else "Texto: sin texto (solo alarma)")
    tono = str(reminder.get("Tono") or "tono1").strip().lower()
    lineas.append("Sonido: " + (f"tono {tono[-1]}" if re.fullmatch(r"tono[123]", tono) else _e(tono)))
    if reminder.get("ReminderId"):
        lineas.append(f"Número: {_e(reminder['ReminderId'])}")
    return "\n".join(lineas)


def ficha(agente, estado_agente, nombres=None):
    codigo = _codigo_estado(estado_agente)
    if codigo.endswith(("_WAITING_REQUEST", "_EXIT")) or "_INFO_" in codigo:
        return ""
    parms = _parms(estado_agente)
    if agente == "PedidoPienso":
        return ficha_pedido(parms, nombres)
    if agente == "Recordatorios":
        return ficha_recordatorio(parms)
    return ""


def es_nueva_conversacion(agente, estado_previo):
    return not isinstance(estado_previo, dict) or str(estado_previo.get("ModelName") or "").strip() != agente


def construir_envios(agente, texto_usuario, resultado, estado_previo=None, nombres=None, ahora=None):
    """Lista de mensajes de Telegram para un turno: [(texto_html, opciones), ...].

    opciones: `responde_al_anterior` (enlazar al mensaje anterior) y `avisar` (que suene).
    """
    ahora = ahora or datetime.now()
    resultado = resultado or {}
    estado_agente = resultado.get("agent_state") or {}
    cerrada = bool(resultado.get("delete_conversation"))
    codigo = _codigo_estado(estado_agente)
    nombre_agente = NOMBRES_AGENTE.get(agente, agente)
    envios = []

    if es_nueva_conversacion(agente, estado_previo):
        envios.append((
            f"<b>Nueva conversación: {_e(nombre_agente)}</b>\n"
            f"{DIAS[ahora.weekday()].capitalize()} {ahora:%d/%m/%Y}, {ahora:%H:%M}",
            {},
        ))

    dicho = (texto_usuario or "").strip() or "(no se entendió nada)"
    envios.append((f"<b>Tú</b>, {ahora:%H:%M}\n{_e(dicho)}", {}))

    respuesta = (resultado.get("reply") or "").strip()
    tarjeta = tarjetas.de_texto(respuesta)
    respuesta = tarjetas.quitar(respuesta).strip() or "(el reloj no recibió respuesta)"
    cabecera = "<b>Asistente</b>" + (f" ({TARJETAS[tarjeta]})" if tarjeta in TARJETAS else "")
    partes = [f"{cabecera}\n{_e(respuesta)}"]

    datos = ficha(agente, estado_agente, nombres)
    datos_antes = "" if es_nueva_conversacion(agente, estado_previo) else ficha(agente, estado_previo, nombres)
    if datos and datos != datos_antes:
        partes.append(datos)

    paso = paso_legible(codigo, cerrada)
    if cerrada:
        partes.append(f"<i>{_e(paso)}. Conversación terminada.</i>" if paso and codigo in CREADO
                      else "<i>Conversación terminada.</i>")
    elif paso:
        partes.append(f"<i>Ahora: {_e(paso)}.</i>")

    envios.append(("\n\n".join(partes), {"responde_al_anterior": True, "avisar": cerrada and codigo in CREADO}))
    return [(_recortar(texto), opciones) for texto, opciones in envios]


def _recortar(texto):
    if len(texto) <= MAX_CARACTERES:
        return texto
    # Cortar puede dejar una etiqueta HTML abierta: se manda en texto plano.
    return _sin_html(texto)[: MAX_CARACTERES - 1] + "…"


def _sin_html(texto):
    return html.unescape(re.sub(r"</?(b|i)>", "", texto))


# ----------------------------------------------------------------------
# Envío
# ----------------------------------------------------------------------

def _post(token, metodo, datos):
    respuesta = requests.post(API_URL.format(token=token, metodo=metodo), json=datos, timeout=TIMEOUT_SEGUNDOS)
    try:
        cuerpo = respuesta.json()
    except ValueError:
        cuerpo = {}
    return respuesta, cuerpo


def enviar(texto, token=None, chat_id=None, responder_a=None, avisar=True, html_activo=True):
    """Envía un mensaje. Devuelve su message_id. Lanza excepción si Telegram no lo acepta."""
    cfg = config()
    token = token or cfg["TELEGRAM_BOT_TOKEN"]
    chat_id = chat_id or cfg["TELEGRAM_CHAT_ID"]
    datos = {
        "chat_id": chat_id,
        "text": texto if html_activo else _sin_html(texto),
        "disable_web_page_preview": True,
        "disable_notification": not avisar,
    }
    if html_activo:
        datos["parse_mode"] = "HTML"
    if responder_a:
        datos["reply_parameters"] = {"message_id": responder_a, "allow_sending_without_reply": True}

    for intento in range(3):
        try:
            respuesta, cuerpo = _post(token, "sendMessage", datos)
        except requests.RequestException as error:
            if intento == 2:
                raise RuntimeError(f"sin conexión con Telegram ({type(error).__name__})") from None
            time.sleep(1 + intento)
            continue
        if cuerpo.get("ok"):
            return (cuerpo.get("result") or {}).get("message_id")
        descripcion = cuerpo.get("description", "")
        if respuesta.status_code == 429 and intento < 2:
            espera = (cuerpo.get("parameters") or {}).get("retry_after", 1)
            time.sleep(min(float(espera), MAX_ESPERA_LIMITE))
            continue
        if respuesta.status_code == 400 and html_activo and "parse" in descripcion.lower():
            # HTML que Telegram no entiende: mejor llegar sin negritas que no llegar.
            return enviar(texto, token, chat_id, responder_a, avisar, html_activo=False)
        # Nunca escribimos la URL: lleva el token dentro.
        raise RuntimeError(f"Telegram respondió {respuesta.status_code}: {descripcion}")
    raise RuntimeError("Telegram sigue pidiendo esperar")


def _trabajador():
    while True:
        envios = _cola.get()
        anterior = None
        try:
            for texto, opciones in envios:
                responder_a = anterior if opciones.get("responde_al_anterior") else None
                anterior = enviar(texto, responder_a=responder_a, avisar=opciones.get("avisar", False))
        except Exception as error:  # noqa: BLE001 - Telegram nunca debe tumbar al agente
            logger.warning("No se pudo copiar el mensaje en Telegram: %s", error)
        finally:
            _cola.task_done()


def _asegurar_hilo():
    global _cola, _hilo
    with _lock:
        if _hilo is None or not _hilo.is_alive():
            _cola = queue.Queue(maxsize=200)
            _hilo = threading.Thread(target=_trabajador, name="historial-telegram", daemon=True)
            _hilo.start()


def registrar(agente, texto_usuario, resultado, estado_previo=None, nombres=None):
    """Pone en cola la copia de un turno. Nunca lanza excepciones ni bloquea.

    `estado_previo`: el `previous_state` que mandó Brain (para saber si la conversación es
    nueva y si los datos han cambiado). `nombres`: {"granjas": {código: nombre},
    "piensos": {código: descripción}} si el agente ya los tiene, para que la ficha se lea mejor.
    """
    try:
        if not activo():
            return False
        envios = construir_envios(agente, texto_usuario, resultado, estado_previo, nombres)
        _asegurar_hilo()
        _cola.put_nowait(envios)
        return True
    except queue.Full:
        logger.warning("Cola de Telegram llena: se pierde la copia de este mensaje")
        return False
    except Exception as error:  # noqa: BLE001
        logger.warning("Historial de Telegram desactivado en este mensaje: %s", error)
        return False


def esperar(timeout=10):
    """Espera a que salga la cola (para scripts y pruebas)."""
    if _cola is None:
        return
    fin = threading.Event()
    threading.Thread(target=lambda: (_cola.join(), fin.set()), daemon=True).start()
    fin.wait(timeout)
