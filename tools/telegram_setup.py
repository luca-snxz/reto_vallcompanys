"""Configura el historial del reloj en Telegram (una sola vez por PC).

Pasos:
  1. En Telegram, habla con @BotFather, manda /newbot y copia el token que te da.
  2. Abre el chat de tu bot nuevo en el móvil y mándale cualquier mensaje (por ejemplo /start).
  3. Desde la carpeta del repo:
         python tools/telegram_setup.py TU_TOKEN
     Busca tu chat, guarda TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en `.env` (no va a git)
     y manda un mensaje de prueba.
  4. Reinicia `python app.py`. Desde ahí, cada mensaje del reloj llega al chat del bot.

Sin argumentos usa el token que ya haya en `.env` y solo manda el mensaje de prueba.
El token nunca se imprime.
"""

import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PedidoPienso import historial_telegram as ht  # noqa: E402

RUTA_ENV = ht.RAIZ / ".env"


def llamar(token, metodo, **params):
    respuesta = requests.get(ht.API_URL.format(token=token, metodo=metodo), params=params, timeout=10)
    datos = respuesta.json() if respuesta.content else {}
    if not datos.get("ok"):
        raise SystemExit(f"Telegram no acepta el token ({respuesta.status_code}: {datos.get('description', '')}).")
    return datos["result"]


def buscar_chat(token):
    chats = {}
    for update in llamar(token, "getUpdates"):
        mensaje = update.get("message") or update.get("edited_message") or {}
        chat = mensaje.get("chat") or {}
        if chat.get("id") is not None:
            nombre = chat.get("title") or " ".join(
                x for x in (chat.get("first_name"), chat.get("last_name")) if x
            ) or chat.get("username") or "?"
            chats[str(chat["id"])] = nombre
    return chats


def guardar_env(valores):
    lineas = RUTA_ENV.read_text(encoding="utf-8-sig").splitlines() if RUTA_ENV.is_file() else []
    pendientes = dict(valores)
    nuevas = []
    for linea in lineas:
        clave = linea.split("=", 1)[0].strip()
        if clave in pendientes:
            nuevas.append(f"{clave}={pendientes.pop(clave)}")
        else:
            nuevas.append(linea)
    nuevas += [f"{clave}={valor}" for clave, valor in pendientes.items()]
    RUTA_ENV.write_text("\n".join(nuevas) + "\n", encoding="utf-8")


def main():
    token = sys.argv[1].strip() if len(sys.argv) > 1 else ht.config()["TELEGRAM_BOT_TOKEN"]
    if not token:
        raise SystemExit(__doc__)

    bot = llamar(token, "getMe")
    print(f"Bot: @{bot.get('username')}")

    chat_id = ht.config()["TELEGRAM_CHAT_ID"] if len(sys.argv) <= 1 else ""
    if not chat_id:
        chats = buscar_chat(token)
        if not chats:
            raise SystemExit(
                f"No veo ningún mensaje. Abre @{bot.get('username')} en el móvil, mándale /start "
                "y vuelve a ejecutar este script."
            )
        if len(chats) > 1:
            print("Hay varios chats; uso el último. Si no es el bueno, edita TELEGRAM_CHAT_ID en .env:")
            for cid, nombre in chats.items():
                print(f"  {cid}  {nombre}")
        chat_id, nombre = list(chats.items())[-1]
        print(f"Chat: {nombre} ({chat_id})")
        guardar_env({"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": chat_id})
        print(f"Guardado en {RUTA_ENV.name} (no va a git).")

    ht.enviar(
        "<b>Historial del reloj conectado.</b>\nAquí llegará cada conversación del reloj: "
        "lo que dices tú y lo que contesta el asistente.",
        token=token,
        chat_id=chat_id,
    )
    print("Mensaje de prueba enviado. Reinicia python app.py para empezar a copiar el historial.")


if __name__ == "__main__":
    main()
