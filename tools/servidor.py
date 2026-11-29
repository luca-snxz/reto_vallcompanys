"""Arranca el servidor del reloj en este PC: ngrok + config.py + app.py, comprobando cada paso.

    python -X utf8 tools/servidor.py                 # pregunta si el PC anterior ya paró
    python -X utf8 tools/servidor.py --si            # sin preguntar (ya lo has comprobado)
    python -X utf8 tools/servidor.py --comprobar     # solo revisa el PC, no arranca nada

Solo un PC a la vez tiene el reloj (Brain manda los mensajes a la última URL registrada):
antes de arrancar aquí, el PC anterior para su `python app.py` y su ngrok. Lo que hace:

1. Revisa Python (3.11 o más), Flask y requests, que `config.DEVICE_ID` sea «ratonN», que el
   puerto `config.LOCAL_PORT` esté libre y que ngrok exista y tenga token.
2. Arranca `ngrok http <puerto>` (el `ngrok.exe` del repo en Windows, o el del PATH) y lee la
   URL pública. Si ya hay un ngrok abierto hacia ese puerto, usa el suyo.
3. Escribe la URL en `config.py` (solo `PUBLIC_ENDPOINT_URL`, terminada en /agent: lo único,
   con DEVICE_ID, que deja tocar la organización) y marca el archivo con
   `git update-index --skip-worktree` para que la URL no se suba nunca.
4. Arranca `python app.py` (sin tocarlo: se registra solo en Brain) y comprueba desde fuera
   que la URL pública llega a /agent.
Ctrl+C para los dos.

El token de ngrok no pasa por aquí: o está ya guardado (`ngrok config add-authtoken TU_TOKEN`,
una vez por PC) o en la variable NGROK_AUTHTOKEN.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config.py"
API_NGROK = "http://127.0.0.1:{puerto}/api/tunnels"
PUERTOS_API_NGROK = range(4040, 4046)  # 4040 y, si está ocupado, los siguientes
PLANTILLA_URL = "<<URL PUBLICA GENERADA POR NGROK>>/agent"


# --------------------------------------------------------------------------- piezas sin red

def url_agent(publica):
    """https://xxx.ngrok-free.dev -> https://xxx.ngrok-free.dev/agent (sin barras dobles)."""
    publica = publica.strip().rstrip("/")
    return publica if publica.endswith("/agent") else publica + "/agent"


def poner_url(texto, url):
    """config.py con PUBLIC_ENDPOINT_URL = url. Solo cambia esa línea; si no la encuentra, error."""
    patron = re.compile(r'^(PUBLIC_ENDPOINT_URL\s*=\s*)(["\']).*?\2[ \t]*$', re.MULTILINE)
    nuevo, n = patron.subn(lambda m: f'{m.group(1)}"{url}"', texto)
    if n != 1:
        raise ValueError("No encuentro una sola línea PUBLIC_ENDPOINT_URL = \"...\" en config.py.")
    return nuevo


def url_de_tuneles(datos, puerto_local):
    """La URL https de la API de ngrok (/api/tunnels) que apunta a nuestro puerto, o None."""
    for tunel in (datos or {}).get("tunnels", []):
        destino = str(tunel.get("config", {}).get("addr", ""))
        publica = str(tunel.get("public_url", ""))
        if publica.startswith("https://") and re.search(rf"(:|^){puerto_local}$", destino):
            return publica
    return None


def url_de_log(linea):
    """En el log de ngrok (logfmt) la línea del túnel lleva url=https://..."""
    m = re.search(r"\burl=(https://\S+)", linea)
    return m.group(1) if m else None


def problemas_python(version=sys.version_info):
    if version < (3, 11):
        return [f"Python {version[0]}.{version[1]}: hace falta 3.11 o más (la guía pide 3.11 o 3.12)."]
    return []


# --------------------------------------------------------------------------- comprobaciones

def buscar_ngrok():
    propio = RAIZ / ("ngrok.exe" if os.name == "nt" else "ngrok")
    if propio.exists():
        return str(propio)
    return shutil.which("ngrok")


def puerto_libre(puerto):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", puerto)) != 0


def ngrok_tiene_token(ngrok):
    if os.environ.get("NGROK_AUTHTOKEN"):
        return True
    salida = subprocess.run([ngrok, "config", "check"], capture_output=True, text=True)
    if salida.returncode != 0:
        return False
    # «Valid configuration file at <ruta>»: miramos que en esa ruta haya un authtoken.
    m = re.search(r"at (.+?)\s*$", salida.stdout.strip())
    if not m:
        return True
    try:
        return "authtoken" in Path(m.group(1)).read_text(encoding="utf-8")
    except OSError:
        return True


def comprobar(config):
    """Lista de problemas que impiden arrancar (vacía si todo bien)."""
    problemas = problemas_python()
    for modulo in ("flask", "requests"):
        try:
            __import__(modulo)
        except ImportError:
            problemas.append(f"Falta {modulo}: python -m pip install -r requirements.txt")
    if not re.fullmatch(r"raton\d+", str(config.DEVICE_ID)):
        problemas.append(f"config.DEVICE_ID es {config.DEVICE_ID!r}: tiene que ser «ratonN» (el nuestro, raton8).")
    if not puerto_libre(config.LOCAL_PORT):
        problemas.append(f"El puerto {config.LOCAL_PORT} está ocupado: ¿ya hay un app.py abierto? "
                         "Ciérralo, o cambia LOCAL_PORT en config.py.")
    ngrok = buscar_ngrok()
    if not ngrok:
        problemas.append("No encuentro ngrok (ni ngrok.exe en el repo ni en el PATH).")
    elif not ngrok_tiene_token(ngrok):
        problemas.append("ngrok no tiene token en este PC: .\\ngrok.exe config add-authtoken TU_TOKEN "
                         "(una vez; el token, de dashboard.ngrok.com).")
    return problemas


# --------------------------------------------------------------------------- arranque

def leer_api_ngrok(puerto_local):
    for puerto in PUERTOS_API_NGROK:
        try:
            with urllib.request.urlopen(API_NGROK.format(puerto=puerto), timeout=2) as r:
                url = url_de_tuneles(json.load(r), puerto_local)
                if url:
                    return url
        except (OSError, ValueError):
            continue
    return None


def arrancar_ngrok(ngrok, puerto_local, espera=20):
    """(proceso o None si ya había uno, url pública)."""
    ya = leer_api_ngrok(puerto_local)
    if ya:
        print(f"ngrok ya estaba abierto hacia el puerto {puerto_local}: uso {ya}")
        return None, ya
    proceso = subprocess.Popen([ngrok, "http", str(puerto_local), "--log=stdout", "--log-format=logfmt"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace")
    encontrada, errores = [], []

    def leer():
        for linea in proceso.stdout:
            if "lvl=eror" in linea or "lvl=crit" in linea or "ERR_NGROK" in linea:
                errores.append(linea.strip())
            url = url_de_log(linea)
            if url and not encontrada:
                encontrada.append(url)

    threading.Thread(target=leer, daemon=True).start()
    fin = time.time() + espera
    while time.time() < fin and not encontrada and proceso.poll() is None:
        time.sleep(0.3)
    url = encontrada[0] if encontrada else leer_api_ngrok(puerto_local)
    if not url:
        proceso.terminate()
        detalle = errores[-1] if errores else "sin URL en el log"
        sys.exit(f"ngrok no ha dado URL ({detalle}). ¿Otro PC tiene abierto ngrok con la misma "
                 "cuenta? La cuenta gratis solo deja un túnel a la vez.")
    return proceso, url


def escribir_config(url):
    texto = CONFIG.read_text(encoding="utf-8")
    nuevo = poner_url(texto, url)
    if nuevo != texto:
        CONFIG.write_text(nuevo, encoding="utf-8")
    if shutil.which("git"):
        subprocess.run(["git", "update-index", "--skip-worktree", "config.py"], cwd=RAIZ,
                       capture_output=True)
    print(f"config.py: PUBLIC_ENDPOINT_URL = {url} (git no lo verá: skip-worktree)")


def probar_url(url, espera=20):
    """POST vacío a la URL pública: app.py contesta «No he recibido texto…» si llega."""
    peticion = urllib.request.Request(url, data=b"{}", method="POST",
                                      headers={"Content-Type": "application/json",
                                               "User-Agent": "tools/servidor.py"})
    fin = time.time() + espera
    while time.time() < fin:
        try:
            with urllib.request.urlopen(peticion, timeout=10) as r:
                return "reply" in json.load(r)
        except (OSError, ValueError):
            time.sleep(1)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--si", action="store_true", help="no preguntar si el PC anterior ya paró")
    parser.add_argument("--comprobar", action="store_true", help="solo revisar este PC")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(RAIZ))
    import config  # noqa: E402  (después de fijar la ruta)

    problemas = comprobar(config)
    if problemas:
        print("Antes de arrancar hay que arreglar:")
        for p in problemas:
            print(" -", p)
        return 1
    print(f"Este PC está listo: Python {sys.version.split()[0]}, {config.DEVICE_ID}, "
          f"puerto {config.LOCAL_PORT}, ngrok en {buscar_ngrok()}.")
    if args.comprobar:
        return 0

    if not args.si:
        respuesta = input("Solo un PC a la vez. ¿El PC anterior ya ha parado app.py y ngrok? (s/n) ")
        if respuesta.strip().lower() not in ("s", "si", "sí", "y", "yes"):
            print("Pues no arranco: pídele que lo pare y vuelve a ejecutarme.")
            return 1

    ngrok_proc, publica = arrancar_ngrok(buscar_ngrok(), config.LOCAL_PORT)
    url = url_agent(publica)
    escribir_config(url)

    entorno = dict(os.environ, PYTHONUTF8="1")
    app = subprocess.Popen([sys.executable, "-X", "utf8", "app.py"], cwd=RAIZ, env=entorno)
    try:
        if probar_url(url):
            print(f"\nListo: Brain ya puede llamar a {url}. Prueba en el reloj «Dime las granjas para "
                  "pedir pienso» y mira registros/ (python -X utf8 tools/conversaciones.py).\n"
                  "Ctrl+C para parar app.py y ngrok.\n", flush=True)
        else:
            print(f"\nOjo: app.py está arrancado pero {url} no contesta desde fuera. "
                  "Mira la ventana de ngrok o reinicia.\n", flush=True)
        return app.wait()
    except KeyboardInterrupt:
        print("\nParando app.py y ngrok…")
        return 0
    finally:
        for proceso in (app, ngrok_proc):
            if proceso and proceso.poll() is None:
                proceso.terminate()
                try:
                    proceso.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proceso.kill()


if __name__ == "__main__":
    sys.exit(main())
