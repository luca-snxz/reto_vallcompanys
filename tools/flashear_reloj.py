"""Compila y carga en el reloj el firmware de watch_chatbot/ (mejora opcional de interfaz).

    python -X utf8 tools/flashear_reloj.py                 # compila y carga (puerto COM5)
    python -X utf8 tools/flashear_reloj.py --solo-compilar
    python -X utf8 tools/flashear_reloj.py --puerto COM7

Qué hace, en este orden:
1. Copia watch_chatbot/ a la carpeta temporal del sistema (reloj-ratonN, fuera del repo, que
   NO se toca). build/ se conserva entre cargas para no recompilar el núcleo del ESP32.
2. En la copia sustituye la X por el número de config.DEVICE_ID (raton8 -> 8) en DEVICE_ID,
   DEFAULT_WIFI_SSID y DEFAULT_WIFI_PASS. Es lo único que permite cambiar la organización en
   esas tres variables (watch_chatbot/GUIA_PERSONALIZACION_RELOJ.md); el resto va tal cual.
3. Compila con arduino-cli (placa ESP32-S3, huge_app, PSRAM OPI) y, si no es --solo-compilar,
   lo carga por USB.
4. Apunta en registros/reloj-firmware.txt (fuera de git) qué versión lleva el reloj.

Hace falta el Arduino IDE 2 instalado (trae arduino-cli) con «esp32 by Espressif Systems»,
ArduinoJson y Arduino GFX Library. Solo hay un reloj: avisa en la mesa antes de cargar.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import config  # noqa: E402
from PedidoPienso import historial  # noqa: E402  (versión del código: rama@commit)

FQBN = "esp32:esp32:esp32s3:PartitionScheme=huge_app,PSRAM=opi"
CLI_IDE = Path(os.environ.get("LOCALAPPDATA", "")) / (
    "Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe")
CONFIG_IDE = Path.home() / ".arduinoIDE" / "arduino-cli.yaml"

# Las tres variables y su valor de plantilla. Solo se cambia la X.
PLANTILLA = {
    "DEVICE_ID": "ratonX",
    "DEFAULT_WIFI_SSID": "HackEPSX",
    "DEFAULT_WIFI_PASS": "reto.vallcompanysX",
}


def numero_reloj():
    m = re.fullmatch(r"raton(\d+)", str(config.DEVICE_ID))
    if not m:
        sys.exit(f"config.DEVICE_ID tiene que ser «ratonN» y es {config.DEVICE_ID!r}.")
    return m.group(1)


def preparar_copia(destino, numero):
    """Copia el sketch y pone el número del reloj en las tres variables."""
    sketch = destino / "watch_chatbot"  # la carpeta se tiene que llamar como el .ino
    shutil.copytree(RAIZ / "watch_chatbot", sketch, ignore=shutil.ignore_patterns("*.md"))
    app = sketch / "watch_app.cpp"
    texto = app.read_text(encoding="utf-8")
    for variable, valor in PLANTILLA.items():
        patron = re.compile(r'(\b' + variable + r'\s*=\s*")' + re.escape(valor) + r'(")')
        texto, n = patron.subn(r"\g<1>" + valor[:-1] + numero + r"\g<2>", texto)
        if n != 1:
            sys.exit(f"No encuentro {variable} = \"{valor}\" una sola vez en watch_app.cpp: "
                     "¿alguien lo ha cambiado en el repo? Tiene que quedarse con la X.")
    app.write_text(texto, encoding="utf-8")
    return sketch


def buscar_cli():
    for candidato in (os.environ.get("ARDUINO_CLI"), shutil.which("arduino-cli"), str(CLI_IDE)):
        if candidato and Path(candidato).exists():
            return candidato
    sys.exit("No encuentro arduino-cli. Instala Arduino IDE 2 o pon su ruta en ARDUINO_CLI.")


def ejecutar(cli, *args):
    orden = [cli, *args]
    if CONFIG_IDE.exists():
        orden[1:1] = ["--config-file", str(CONFIG_IDE)]
    print("»", " ".join(orden[1:]), flush=True)
    return subprocess.run(orden).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--puerto", default="COM5", help="puerto USB del reloj (por defecto COM5)")
    parser.add_argument("--solo-compilar", action="store_true", help="compila sin cargar")
    args = parser.parse_args(argv)

    numero = numero_reloj()
    cli = buscar_cli()
    version = historial.version_codigo()
    # Carpeta de trabajo fija fuera del repo: la copia del sketch se rehace cada vez, pero
    # build/ se conserva y el núcleo del ESP32 no se vuelve a compilar (de >10 min a ~1).
    trabajo = Path(tempfile.gettempdir()) / f"reloj-raton{numero}"
    trabajo.mkdir(exist_ok=True)
    shutil.rmtree(trabajo / "watch_chatbot", ignore_errors=True)
    sketch = preparar_copia(trabajo, numero)
    build = trabajo / "build"
    print(f"Firmware {version} para raton{numero} (copia temporal: {sketch})", flush=True)
    if ejecutar(cli, "compile", "-b", FQBN, "--build-path", str(build), str(sketch)) != 0:
        sys.exit("No compila: el reloj no se ha tocado.")
    if args.solo_compilar:
        print("Compila bien (no se ha cargado nada).")
        return 0
    if ejecutar(cli, "upload", "-p", args.puerto, "-b", FQBN, "--input-dir", str(build), str(sketch)) != 0:
        sys.exit("No se ha podido cargar. ¿Está el reloj conectado en " + args.puerto + "?")
    carpeta = RAIZ / "registros"
    carpeta.mkdir(exist_ok=True)
    with open(carpeta / "reloj-firmware.txt", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M} raton{numero} {version}\n")
    print(f"Cargado en el reloj: {version}. Apuntado en registros/reloj-firmware.txt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
