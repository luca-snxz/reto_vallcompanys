"""Banco de pruebas sin reloj: habla con un agente desde la terminal.

Uso (desde la carpeta del repo):
    python tools/chat.py PedidoPienso
    python tools/chat.py Recordatorios --estado     # muestra ModelParms tras cada mensaje
    python tools/chat.py PedidoPienso --log         # muestra también el log de app.py

Usa el mismo código que app.py (mismo /agent, mismo LLM de Brain), pero NO arranca el
servidor ni registra ninguna URL en Brain, así que no le quita el reloj a quien lo tenga.
Guarda el agent_state entre mensajes igual que hace Brain.

Comandos: 'reset' empieza una conversación nueva, 'q' sale.
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import app  # noqa: E402  (importar app no registra nada; solo lo hace "python app.py")
from config import DEVICE_ID  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    agente = args[0] if args else "PedidoPienso"
    ver_estado = "--estado" in sys.argv
    if "--log" not in sys.argv:
        logging.getLogger("participant_agent").setLevel(logging.WARNING)

    cliente = app.test_client()
    estado = {}
    print(f"Agente {agente} | device_id={DEVICE_ID} | 'reset' = nueva conversación, 'q' = salir")

    while True:
        try:
            texto = input("\ntú> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not texto:
            continue
        if texto.lower() == "q":
            break
        if texto.lower() == "reset":
            estado = {}
            print("(conversación nueva)")
            continue

        payload = {
            "device_id": DEVICE_ID,
            "agent": agente,
            "selected_agent": agente,
            "user_text": texto,
            "previous_state": estado,
        }
        respuesta = cliente.post("/agent", json=payload)
        datos = respuesta.get_json(silent=True) or {}

        print(f"reloj> {datos.get('reply', '(sin respuesta)')}")
        voz = datos.get("voice_reply")
        if voz and voz != datos.get("reply"):
            print(f"  voz> {voz}")
        if respuesta.status_code != 200:
            print(f"  (HTTP {respuesta.status_code}: el traceback está arriba; el estado no cambia)")
            continue

        if datos.get("delete_conversation"):
            print("  (el agente ha cerrado la conversación; la siguiente empieza de cero)")
            estado = {}
        else:
            estado = datos.get("agent_state") or estado

        if ver_estado:
            print(json.dumps(estado.get("ModelParms", {}), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
