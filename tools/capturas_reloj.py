"""Capturas de la pantalla del reloj sin el reloj: compila watch_ui.cpp en el PC.

    python -X utf8 tools/capturas_reloj.py                      # firmware de la carpeta
    python -X utf8 tools/capturas_reloj.py --ref origin/main    # el de otra rama o commit
    python -X utf8 tools/capturas_reloj.py --salida otra/carpeta

Sirve para ver un cambio de pantalla antes de cargarlo (solo hay un reloj) y para
las capturas de las PR. Qué hace:
1. Copia a una carpeta temporal (fuera del repo) watch_ui.cpp, watch_app.h,
   watch_app.cpp y pin_config.h, de la carpeta o de --ref. No toca watch_chatbot/.
2. Cambia los #include del ESP32 de watch_app.h por tools/simulador_reloj/sim_base.h
   y quita de watch_app.cpp la creación de la pantalla de verdad. Las constantes
   (CHAT_*, WIFI_*...) y watch_ui.cpp entero van tal cual.
3. Compila con zig (c++) junto con Arduino GFX de verdad (la de arduino-cli), que
   dibuja en memoria (Arduino_Canvas), y las escenas de tools/simulador_reloj/escenas.cpp.
4. Guarda un PNG de 410 x 502 por escena (por defecto en docs/diseno/capturas/).

Hace falta zig (winget install zig.zig) y la biblioteca «GFX Library for Arduino».
No dibuja lo que hace el chip de la pantalla (brillo, rayas): para eso, el reloj.
"""

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SIM = RAIZ / "tools" / "simulador_reloj"
FIRMWARE = ["watch_ui.cpp", "watch_app.h", "watch_app.cpp", "pin_config.h"]
GFX_FUENTES = ["Arduino_GFX.cpp", "Arduino_G.cpp", "Arduino_DataBus.cpp", "canvas/Arduino_Canvas.cpp"]


def buscar_zig():
    candidatos = [os.environ.get("ZIG"), shutil.which("zig")]
    paquetes = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    if paquetes.exists():
        candidatos += [str(p) for p in paquetes.glob("zig.zig_*/*/zig.exe")]
    for c in candidatos:
        if c and Path(c).exists():
            return c
    sys.exit("No encuentro zig. Instálalo con «winget install zig.zig» o pon su ruta en ZIG.")


def buscar_gfx():
    if os.environ.get("ARDUINO_GFX_SRC"):
        return Path(os.environ["ARDUINO_GFX_SRC"])
    cli = os.environ.get("ARDUINO_CLI") or shutil.which("arduino-cli") or r"C:\Program Files\Arduino CLI\arduino-cli.exe"
    carpetas = []
    if cli and Path(cli).exists():
        salida = subprocess.run([cli, "config", "get", "directories.user"], capture_output=True, text=True)
        if salida.returncode == 0 and salida.stdout.strip():
            carpetas.append(Path(salida.stdout.strip()))
    carpetas.append(Path.home() / "Documents" / "Arduino")
    for carpeta in carpetas:
        src = carpeta / "libraries" / "GFX_Library_for_Arduino" / "src"
        if (src / "Arduino_GFX.cpp").exists():
            return src
    sys.exit("No encuentro «GFX Library for Arduino». Instálala con arduino-cli o pon la ruta "
             "de su carpeta src en ARDUINO_GFX_SRC.")


def leer_firmware(nombre, ref):
    if ref is None:
        return (RAIZ / "watch_chatbot" / nombre).read_text(encoding="utf-8")
    salida = subprocess.run(["git", "show", f"{ref}:watch_chatbot/{nombre}"], cwd=RAIZ,
                            capture_output=True, text=True, encoding="utf-8")
    if salida.returncode != 0:
        sys.exit(f"git show {ref}:watch_chatbot/{nombre} ha fallado:\n{salida.stderr}")
    return salida.stdout


def preparar(trabajo, ref):
    textos = {nombre: leer_firmware(nombre, ref) for nombre in FIRMWARE}

    # watch_app.h: los #include del ESP32 (hasta pin_config.h) se cambian por sim_base.h.
    cabecera = textos["watch_app.h"]
    cabecera, n = re.subn(r'#include <Arduino\.h>.*?#include "pin_config\.h"\n',
                          '#include "sim_base.h"\n', cabecera, count=1, flags=re.S)
    if n != 1:
        sys.exit("watch_app.h ha cambiado: no encuentro los #include que hay que sustituir.")
    textos["watch_app.h"] = cabecera

    # watch_app.cpp: fuera la creación de la pantalla y el bus; el resto (constantes y
    # variables) tal cual.
    app = textos["watch_app.cpp"]
    corte = app.find("Arduino_CO5300 *amoled")
    if corte < 0:
        sys.exit("watch_app.cpp ha cambiado: no encuentro «Arduino_CO5300 *amoled».")
    resto = app[app.index("\n", corte) + 1:]
    textos["watch_app.cpp"] = (
        '#include "watch_app.h"\n\n'
        "HWCDC USBSerial;\nI2SClass i2s;\nPreferences preferences;\n"
        "Arduino_DataBus *displayBus = nullptr;\nArduino_GFX *gfx = nullptr;\n"
        "Arduino_CO5300 *amoled = nullptr;\n" + resto
    )

    for nombre, texto in textos.items():
        (trabajo / nombre).write_text(texto, encoding="utf-8")
    shutil.copy(SIM / "sim_base.h", trabajo / "sim_base.h")
    shutil.copy(SIM / "escenas.cpp", trabajo / "escenas.cpp")


def compilar(zig, gfx_src, trabajo):
    exe = trabajo / "simulador.exe"
    orden = [
        zig, "c++", "-std=gnu++17", "-O1", "-w",
        "-I", str(trabajo), "-I", str(SIM / "stub"), "-I", str(gfx_src),
        str(trabajo / "watch_ui.cpp"), str(trabajo / "watch_app.cpp"), str(trabajo / "escenas.cpp"),
        *[str(gfx_src / f) for f in GFX_FUENTES],
        "-o", str(exe),
    ]
    if subprocess.run(orden).returncode != 0:
        sys.exit("No compila el simulador (el firmware de verdad no se ha tocado).")
    return exe


def ppm_a_png(ppm, png):
    datos = ppm.read_bytes()
    cabecera = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", datos)
    ancho, alto = int(cabecera.group(1)), int(cabecera.group(2))
    pixeles = datos[cabecera.end():]
    filas = b"".join(b"\x00" + pixeles[y * ancho * 3:(y + 1) * ancho * 3] for y in range(alto))

    def bloque(tipo, contenido):
        return (struct.pack(">I", len(contenido)) + tipo + contenido
                + struct.pack(">I", zlib.crc32(tipo + contenido) & 0xFFFFFFFF))

    png.write_bytes(b"\x89PNG\r\n\x1a\n"
                    + bloque(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
                    + bloque(b"IDAT", zlib.compress(filas, 9))
                    + bloque(b"IEND", b""))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ref", help="rama o commit de git (por defecto, la carpeta watch_chatbot/)")
    parser.add_argument("--salida", default=str(RAIZ / "docs" / "diseno" / "capturas"),
                        help="carpeta de los PNG (por defecto docs/diseno/capturas)")
    args = parser.parse_args(argv)

    zig = buscar_zig()
    gfx_src = buscar_gfx()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="reloj-simulador-") as tmp:
        trabajo = Path(tmp)
        preparar(trabajo, args.ref)
        exe = compilar(zig, gfx_src, trabajo)
        imagenes = trabajo / "imagenes"
        imagenes.mkdir()
        if subprocess.run([str(exe), str(imagenes)]).returncode != 0:
            sys.exit("El simulador ha fallado.")
        for ppm in sorted(imagenes.glob("*.ppm")):
            ppm_a_png(ppm, salida / (ppm.stem + ".png"))
    print(f"Capturas en {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
