"""Copia el historial del reloj en un chat de Telegram.

Cada vez que un agente responde al reloj, `registrar()` manda a Telegram lo que dijo el
granjero y lo que le contestamos. Así el historial queda en el móvil aunque se borre la
pantalla del reloj.

Reglas para que nunca moleste al agente:
- Solo se activa con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` (variables de entorno o el
  archivo `.env` de la raíz, que no va a git). Sin ellos no hace nada.
- Solo envía desde el servidor del reloj (`python app.py`). `tools/chat.py`, los
  escenarios y los tests no envían nada, salvo con `TELEGRAM_HISTORIAL=1`.
  `TELEGRAM_HISTORIAL=0` lo apaga siempre.
- Envía en un hilo aparte, en orden, con timeout corto: el reloj no espera a Telegram.
- Cualquier fallo de Telegram se escribe en el log y se ignora.
"""

import logging
import os
import queue
import sys
import threading
from datetime import datetime
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
API_URL = "https://api.telegram.org/bot{token}/{metodo}"
TIMEOUT_SEGUNDOS = 5
MAX_CARACTERES = 4000  # Telegram corta en 4096

ICONOS_AGENTE = {"PedidoPienso": "🌾", "Recordatorios": "⏰"}

logger = logging.getLogger("historial_telegram")

_config = None
_cola = None
_hilo = None
_lock = threading.Lock()


def leer_env(ruta=None):
    """Lee un `.env` sencillo (CLAVE=valor por línea). No pisa variables ya definidas."""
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


def formatear(agente, texto_usuario, resultado, ahora=None):
    """Texto del mensaje de Telegram para un turno de conversación."""
    ahora = ahora or datetime.now()
    resultado = resultado or {}
    model_parms = (resultado.get("agent_state") or {}).get("ModelParms") or {}
    estado = str(model_parms.get("Estado") or "").strip() if isinstance(model_parms, dict) else ""
    respuesta = (resultado.get("reply") or "").strip() or "(sin respuesta)"

    cabecera = f"{ICONOS_AGENTE.get(agente, '🤖')} {agente} · {ahora:%d/%m %H:%M:%S}"
    if estado:
        cabecera += f" · {estado}"
    lineas = [
        cabecera,
        f"🧑‍🌾 {(texto_usuario or '').strip() or '(vacío)'}",
        f"⌚ {respuesta}",
    ]
    if resultado.get("delete_conversation"):
        lineas.append("— conversación cerrada —")

    mensaje = "\n".join(lineas)
    if len(mensaje) > MAX_CARACTERES:
        mensaje = mensaje[: MAX_CARACTERES - 1] + "…"
    return mensaje


def enviar(texto, token=None, chat_id=None):
    """Envía un mensaje ya formateado. Lanza excepción si Telegram no lo acepta."""
    cfg = config()
    token = token or cfg["TELEGRAM_BOT_TOKEN"]
    chat_id = chat_id or cfg["TELEGRAM_CHAT_ID"]
    respuesta = requests.post(
        API_URL.format(token=token, metodo="sendMessage"),
        json={"chat_id": chat_id, "text": texto, "disable_web_page_preview": True},
        timeout=TIMEOUT_SEGUNDOS,
    )
    datos = respuesta.json() if respuesta.content else {}
    if not respuesta.ok or not datos.get("ok"):
        # Nunca escribimos la URL: lleva el token dentro.
        raise RuntimeError(f"Telegram respondió {respuesta.status_code}: {datos.get('description', '')}")
    return datos


def _trabajador():
    while True:
        texto = _cola.get()
        try:
            enviar(texto)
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


def registrar(agente, texto_usuario, resultado):
    """Pone en cola la copia de un turno. Nunca lanza excepciones ni bloquea."""
    try:
        if not activo():
            return False
        _asegurar_hilo()
        _cola.put_nowait(formatear(agente, texto_usuario, resultado))
        return True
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
