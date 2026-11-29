"""Túnel pinggy hacia app.py que se renueva y se registra en Brain solo.

Por qué existe (29/11/2026): el Brain nuevo de la organización sale a internet por un proxy
(Zscaler) que contesta 403 a las URL *.ngrok-free.dev, así que Brain no llegaba a nuestro
app.py por ngrok. pinggy (un túnel por SSH, sin instalar nada) sí pasa. El túnel gratis dura
60 minutos y cambia de URL: cada 55 minutos se abre otro y se registra la URL nueva en Brain.

Uso (en el PC principal, con tools/servidor.py ya en marcha en otra pestaña):

    python -X utf8 tools/tunel_pinggy.py

Ctrl+C para parar. Ojo: si se reinicia servidor.py, registra otra vez la URL de ngrok;
entonces hay que reiniciar también este script. La red del PC tiene que llegar a Brain
(eduroam bloquea *.ngrok-free.app: usar los datos del móvil).

No toca app.py: reutiliza su brain_post (las mismas cabeceras y token) para llamar a
/register_endpoint, igual que hace app.py al arrancar.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import app  # noqa: E402  (solo brain_post y config; no arranca Flask)

DURACION = 55 * 60
# Clave desechable solo para pinggy: sin clave, ssh pide una contraseña (vacía) y la
# renovación se queda parada. Va a %TEMP%, nunca al repo.
CLAVE = Path(tempfile.gettempdir()) / "pinggy_key"
# El ssh de Git: el de Windows (System32\OpenSSH) no deja leer las URL que imprime pinggy.
SSH = shutil.which("ssh", path=r"C:\Program Files\Git\usr\bin") or "ssh"


def preparar_clave():
    if not CLAVE.exists():
        keygen = str(Path(SSH).with_name("ssh-keygen.exe")) if SSH != "ssh" else "ssh-keygen"
        subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-f", str(CLAVE)], check=True)


def registrar(url):
    for intento in range(1, 21):
        try:
            r = app.brain_post("/register_endpoint", {
                "device_id": app.DEVICE_ID, "endpoint_url": url,
                "metadata": {"local_port": app.LOCAL_PORT}})
            print(time.strftime("%H:%M:%S"), "Registrado en Brain:", r.get("endpoint_url"), flush=True)
            return True
        except requests.exceptions.RequestException as e:
            print(f"  Brain no contesta (intento {intento}): {type(e).__name__}", flush=True)
            time.sleep(5)
    return False


def abrir_tunel():
    p = subprocess.Popen(
        [SSH, "-i", str(CLAVE), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
         "-o", "ServerAliveInterval=30", "-p", "443", f"-R0:127.0.0.1:{app.LOCAL_PORT}", "a.pinggy.io"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace")
    encontrada = {}
    lista = threading.Event()

    def leer():
        for linea in p.stdout:
            limpia = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", linea)
            m = re.search(r"https://[a-z0-9-]+\.free\.pinggy\.net", limpia)
            if m and not lista.is_set():
                encontrada["url"] = m.group(0)
                lista.set()

    threading.Thread(target=leer, daemon=True).start()
    lista.wait(40)
    return p, encontrada.get("url")


def main():
    preparar_clave()
    while True:
        p, url = abrir_tunel()
        if not url:
            print("pinggy no ha dado URL; reintento en 10 s", flush=True)
            p.kill()
            time.sleep(10)
            continue
        print(time.strftime("%H:%M:%S"), "Túnel:", url, flush=True)
        registrar(url + "/agent")
        inicio = time.time()
        while p.poll() is None and time.time() - inicio < DURACION:
            time.sleep(5)
        print(time.strftime("%H:%M:%S"), "Renuevo el túnel", flush=True)
        p.kill()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Parado.")
