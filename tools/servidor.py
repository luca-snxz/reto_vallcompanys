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
5. Si Brain no contesta (o el registro de app.py al arrancar falló), reintenta el registro con
   la ruta /register de app.py cada 30 s **hasta el primer éxito**, no para siempre: un PC viejo
   que alguien se olvidó abierto le quitaría el reloj al nuevo.
Ctrl+C para los dos.

El token de ngrok no pasa por aquí: o está ya guardado (`ngrok config add-authtoken TU_TOKEN`,
una vez por PC) o en la variable NGROK_AUTHTOKEN. El dominio fijo de ngrok (opcional, gratis en
dashboard.ngrok.com → Domains) va en NGROK_DOMAIN, en el `.env` de la raíz o como variable de
entorno: así la URL no cambia y no cae en redes que bloquean *.ngrok-free.app.
Cómo mover el servidor de un PC a otro: docs/SERVIDOR.md.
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
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config.py"
API_NGROK = "http://127.0.0.1:{puerto}/api/tunnels"
PUERTOS_API_NGROK = range(4040, 4046)  # 4040 y, si está ocupado, los siguientes
PLANTILLA_URL = "<<URL PUBLICA GENERADA POR NGROK>>/agent"
ESPERA_REGISTRO = 30  # segundos entre intentos de registro mientras Brain no contesta
# Página de bloqueo de algunas redes (la de la HackEPS cortaba *.ngrok-free.app el 29/11).
MARCAS_CORTAFUEGOS = ("Application Control Violation", "Web Page Blocked", "Access Denied")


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


def leer_env(ruta=None):
    """Un `.env` sencillo (CLAVE=valor por línea), como el de Telegram. {} si no hay."""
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


def dominio_ngrok(entorno=None, env=None):
    """El dominio fijo de ngrok (NGROK_DOMAIN: variable de entorno o `.env`), sin https:// ni /.
    Cadena vacía si no hay: entonces ngrok da una URL al azar en cada arranque."""
    entorno = os.environ if entorno is None else entorno
    env = leer_env() if env is None else env
    valor = (entorno.get("NGROK_DOMAIN") or env.get("NGROK_DOMAIN") or "").strip()
    valor = re.sub(r"^https?://", "", valor).strip().rstrip("/")
    return valor[: -len("/agent")] if valor.endswith("/agent") else valor


def orden_ngrok(ngrok, puerto_local, dominio=""):
    orden = [ngrok, "http", str(puerto_local)]
    if dominio:
        orden.append(f"--url=https://{dominio}")
    return orden + ["--log=stdout", "--log-format=logfmt"]


def parece_cortafuegos(texto):
    """True si la respuesta es la página de bloqueo de la red, no la de ngrok ni la nuestra."""
    texto = (texto or "").lower()
    return any(marca.lower() in texto for marca in MARCAS_CORTAFUEGOS)


def brain_contesta(codigo):
    """Brain está vivo si contesta algo que no sea un 5xx (su pasarela da 502 cuando cae)."""
    return codigo is not None and codigo < 500


def registrar_hasta_conseguirlo(registrar, avisar=print, dormir=time.sleep, espera=ESPERA_REGISTRO,
                                parar=lambda: False):
    """Llama a registrar() -> (ok, detalle) hasta el primer éxito y para. True si se registró."""
    intento = 0
    while not parar():
        intento += 1
        ok, detalle = registrar()
        if ok:
            avisar(f"Registrado en Brain como servidor del reloj (intento {intento}).")
            return True
        if intento == 1:
            avisar("Brain no acepta el registro ahora (el servidor de la organización no contesta: no "
                   f"es nuestro). Lo reintento cada {espera} s hasta que vuelva. Detalle: {detalle[:150]}")
        dormir(espera)
    return False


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


def arrancar_ngrok(ngrok, puerto_local, espera=20, dominio=""):
    """(proceso o None si ya había uno, url pública)."""
    ya = leer_api_ngrok(puerto_local)
    if ya:
        print(f"ngrok ya estaba abierto hacia el puerto {puerto_local}: uso {ya}")
        if dominio and dominio not in ya:
            print(f"Ojo: ese ngrok no usa tu dominio fijo ({dominio}). Ciérralo y vuelve a ejecutarme.")
        return None, ya
    proceso = subprocess.Popen(orden_ngrok(ngrok, puerto_local, dominio),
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
                 "cuenta? La cuenta gratis solo deja un túnel a la vez. Si pusiste NGROK_DOMAIN, "
                 "¿es el dominio de tu cuenta (dashboard.ngrok.com → Domains)?")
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


def _leer(respuesta):
    return respuesta.read(20000).decode("utf-8", "replace")


def codigo_brain(base_url, espera=15):
    """Código HTTP de la raíz de Brain, o None si no hay respuesta. Solo lee."""
    peticion = urllib.request.Request(base_url.rstrip("/") + "/", headers={"User-Agent": "tools/servidor.py"})
    try:
        with urllib.request.urlopen(peticion, timeout=espera) as r:
            return r.status
    except urllib.error.HTTPError as error:
        return error.code
    except (OSError, ValueError):
        return None


def red_bloquea(url, espera=10):
    """¿La red de este PC corta la URL pública? Se mira la versión http (sin cifrar), donde el
    cortafuegos enseña su página de bloqueo. A Brain, que llama desde fuera, no le afecta."""
    plana = re.sub(r"^https://", "http://", url)
    peticion = urllib.request.Request(plana, headers={"User-Agent": "tools/servidor.py"})
    try:
        with urllib.request.urlopen(peticion, timeout=espera) as r:
            return parece_cortafuegos(_leer(r))
    except urllib.error.HTTPError as error:
        return parece_cortafuegos(_leer(error))
    except (OSError, ValueError):
        return False


def esperar_local(puerto_local, espera=30, parar=lambda: False):
    """Espera a que app.py conteste en /health. False si no arranca."""
    fin = time.time() + espera
    while time.time() < fin and not parar():
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{puerto_local}/health", timeout=3) as r:
                return r.status == 200
        except (OSError, ValueError):
            time.sleep(0.5)
    return False


def registrar_local(puerto_local, espera=40):
    """POST a la ruta /register de app.py (la de la plantilla, sin tocarla). (ok, detalle)."""
    peticion = urllib.request.Request(f"http://127.0.0.1:{puerto_local}/register", data=b"{}",
                                      method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=espera) as r:
            return True, _leer(r)
    except urllib.error.HTTPError as error:
        return False, _leer(error)
    except (OSError, ValueError) as error:
        return False, str(error)


def registrar_si_brain_contesta(base_url, puerto_local, codigo=codigo_brain, registrar=registrar_local):
    """Solo pide el registro a app.py si Brain contesta: si no, app.py escribe un traceback
    entero en cada intento y no deja ver nada más."""
    estado = codigo(base_url)
    if not brain_contesta(estado):
        return False, f"Brain da {estado or 'sin respuesta'}"
    return registrar(puerto_local)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--si", action="store_true", help="no preguntar si el PC anterior ya paró")
    parser.add_argument("--comprobar", action="store_true", help="solo revisar este PC")
    args = parser.parse_args(argv)

    sys.stdout.reconfigure(line_buffering=True)  # los mensajes, en orden con los de app.py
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
    dominio = dominio_ngrok()
    print(f"Dominio de ngrok: {dominio}" if dominio else
          "Dominio de ngrok: al azar (no hay NGROK_DOMAIN en .env; ver docs/SERVIDOR.md).")
    codigo = codigo_brain(config.BRAIN_BASE_URL)
    if brain_contesta(codigo):
        print(f"Brain contesta ({codigo}).")
    else:
        print(f"Ojo: Brain no contesta ({codigo or 'sin respuesta'}). Es el servidor de la organización, "
              "no el nuestro: arranco igual y reintento el registro hasta que vuelva.")
    if args.comprobar:
        return 0

    if not args.si:
        respuesta = input("Solo un PC a la vez. ¿El PC anterior ya ha parado app.py y ngrok? (s/n) ")
        if respuesta.strip().lower() not in ("s", "si", "sí", "y", "yes"):
            print("Pues no arranco: pídele que lo pare y vuelve a ejecutarme.")
            return 1

    ngrok_proc, publica = arrancar_ngrok(buscar_ngrok(), config.LOCAL_PORT, dominio=dominio)
    url = url_agent(publica)
    escribir_config(url)

    entorno = dict(os.environ, PYTHONUTF8="1")
    app = subprocess.Popen([sys.executable, "-X", "utf8", "app.py"], cwd=RAIZ, env=entorno)
    try:
        if not esperar_local(config.LOCAL_PORT, parar=lambda: app.poll() is not None):
            print("\napp.py no ha arrancado: mira el error de arriba.")
            return app.wait()
        if probar_url(url):
            print(f"\nLa URL pública llega a app.py: {url}")
        elif red_bloquea(url):
            print(f"\nOjo: la red de este PC bloquea {url.split('/')[2]} (sale la página del "
                  "cortafuegos). Solo afecta a lo que sale de aquí: Brain llama desde fuera y sí llega. "
                  "Para poder comprobarlo desde aquí, usa un dominio fijo .ngrok-free.dev "
                  "(docs/SERVIDOR.md).")
        else:
            print(f"\nOjo: app.py está arrancado pero {url} no contesta desde fuera. "
                  "Mira la ventana de ngrok o reinicia.")
        # app.py se registra al arrancar, una sola vez: si Brain estaba caído, ese intento falló.
        # Registrar otra vez es inofensivo (Brain guarda la última URL de raton8).
        if registrar_hasta_conseguirlo(lambda: registrar_si_brain_contesta(config.BRAIN_BASE_URL,
                                                                           config.LOCAL_PORT),
                                       parar=lambda: app.poll() is not None):
            print("Listo. Prueba en el reloj «Dime las granjas para pedir pienso» y mira registros/ "
                  "(python -X utf8 tools/conversaciones.py).\nCtrl+C para parar app.py y ngrok.\n")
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
