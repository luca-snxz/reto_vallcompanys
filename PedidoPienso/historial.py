"""Historial de todo lo que pasa con el reloj: un archivo local y, si está configurado, Telegram.

Los dos agentes llaman a `registrar()` desde `build_result()`, que es por donde pasa siempre la
respuesta. Por cada mensaje del reloj se guarda una línea en
`registros/conversaciones-AAAA-MM-DD.jsonl` con:

- qué entendió Brain de la voz (`user_text`) y a qué agente lo mandó;
- el estado que traía la conversación (`estado_previo`);
- lo que propuso el LLM (`llm`), ANTES de que nuestro código lo corrija;
- lo que contestamos de verdad (`reply`, `voice_reply`, `delete_conversation`) y el estado nuevo;
- la versión del código que estaba corriendo (rama y commit).

Sirve para responder a «el reloj me ha dicho una cosa rara»: con `python tools/conversaciones.py`
se ve la conversación entera y en qué paso se torció (la voz, el LLM o nuestro código).

Reglas para que nunca moleste al agente:
- Solo guarda desde el servidor del reloj (`python app.py`). `tools/chat.py`, los escenarios y
  los tests no escriben nada, salvo con `REGISTRO_LOCAL=1`. `REGISTRO_LOCAL=0` lo apaga.
- `registros/` no va a git (`.gitignore`): puede llevar datos de las pruebas.
- Cualquier fallo al escribir se apunta en el log y se ignora.
"""

import copy
import json
import logging
import os
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from PedidoPienso import historial_telegram

RAIZ = Path(__file__).resolve().parent.parent  # raíz del repo
CARPETA = RAIZ / "registros"

logger = logging.getLogger("historial")

_lock = threading.Lock()
_version = None


def version_codigo():
    """Rama y commit del código que está corriendo («luca@1a2b3c4», «+cambios» si hay sin commit)."""
    global _version
    if _version is None:
        try:
            def git(*args):
                return subprocess.run(
                    ["git", *args], cwd=RAIZ, capture_output=True, text=True, timeout=5,
                ).stdout.strip()
            rama = git("rev-parse", "--abbrev-ref", "HEAD") or "?"
            commit = git("rev-parse", "--short", "HEAD") or "?"
            sucio = git("status", "--porcelain", "--untracked-files=no")
            _version = f"{rama}@{commit}" + ("+cambios" if sucio else "")
        except Exception:  # noqa: BLE001 - sin git no pasa nada
            _version = "?"
    return _version


def activo():
    interruptor = os.environ.get("REGISTRO_LOCAL", "").strip().lower()
    if interruptor in ("0", "no", "false", "off"):
        return False
    if interruptor in ("1", "si", "sí", "true", "on"):
        return True
    return historial_telegram.es_servidor_reloj()


def _parms(estado):
    if isinstance(estado, dict) and isinstance(estado.get("ModelParms"), dict):
        return estado["ModelParms"]
    return {}


def construir_entrada(agente, payload, resultado, llm=None, ahora=None):
    """La línea del archivo para un mensaje (dict listo para json.dumps)."""
    payload = payload or {}
    resultado = resultado or {}
    previo = payload.get("previous_state")
    return {
        "ts": (ahora or datetime.now()).isoformat(timespec="seconds"),
        "version": version_codigo(),
        "agente": agente,
        "user_text": payload.get("user_text") or "",
        "brain": {k: v for k, v in payload.items() if k not in ("previous_state", "user_text")},
        "agente_previo": (previo or {}).get("ModelName") if isinstance(previo, dict) else None,
        "estado_previo": copy.deepcopy(_parms(previo)),
        "llm": copy.deepcopy(llm) if isinstance(llm, dict) else llm,
        "reply": resultado.get("reply") or "",
        "voice_reply": resultado.get("voice_reply") or "",
        "delete_conversation": bool(resultado.get("delete_conversation")),
        "estado_nuevo": copy.deepcopy(_parms(resultado.get("agent_state"))),
    }


def guardar(entrada, carpeta=None):
    carpeta = Path(carpeta) if carpeta else CARPETA
    carpeta.mkdir(parents=True, exist_ok=True)
    dia = str(entrada.get("ts") or "")[:10] or datetime.now().strftime("%Y-%m-%d")
    ruta = carpeta / f"conversaciones-{dia}.jsonl"
    linea = json.dumps(entrada, ensure_ascii=False, default=str)
    with _lock:
        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(linea + "\n")
    return ruta


def registrar(agente, payload, resultado, llm=None, nombres=None):
    """Guarda el mensaje en el archivo local y lo copia en Telegram. Nunca lanza excepciones.

    `payload`: lo que mandó Brain (user_text, previous_state…). `llm`: el JSON que propuso el
    LLM antes de corregirlo. `nombres`: nombres de granjas y piensos para la ficha de Telegram.
    """
    payload = payload or {}
    if activo():
        try:
            guardar(construir_entrada(agente, payload, resultado, llm))
        except Exception as error:  # noqa: BLE001 - el historial nunca tumba al agente
            logger.warning("No se pudo guardar el historial local: %s", error)
    historial_telegram.registrar(
        agente, payload.get("user_text") or "", resultado,
        estado_previo=payload.get("previous_state"), nombres=nombres,
    )
