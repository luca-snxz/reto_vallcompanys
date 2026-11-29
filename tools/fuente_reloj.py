"""Genera las letras del reloj (GFXfont de Arduino GFX) y las mete en watch_ui.cpp.

    python -X utf8 tools/fuente_reloj.py

Letra: Atkinson Hyperlegible Bold (Braille Institute, hecha para gente con poca vista;
licencia SIL OFL, en tools/fuente_reloj/OFL.txt). La guía de la organización deja cambiar
las tipografías en watch_ui.cpp: por eso los datos van dentro de ese archivo, entre las
marcas «FUENTES GENERADAS», y no en un archivo nuevo del firmware.

Cada tamaño lleva ASCII y las letras con tilde del castellano y el catalán en sus códigos
Latin-1 (á = 0xE1...), así que las tildes y la ñ salen dibujadas por la letra y no a mano.
watch_ui.cpp pasa el texto UTF-8 a Latin-1 antes de escribir (uiLatin1Text).

Hace falta Pillow (python -m pip install --user pillow). Solo para generar: el reloj no
lo necesita. Después de generar, compilar con tools/flashear_reloj.py --solo-compilar.
"""

import re
import sys
from pathlib import Path

try:
    from PIL import ImageFont
except ImportError:
    sys.exit("Falta Pillow: python -m pip install --user pillow")

RAIZ = Path(__file__).resolve().parent.parent
TTF = RAIZ / "tools" / "fuente_reloj" / "AtkinsonHyperlegible-Bold.ttf"
DESTINO = RAIZ / "watch_chatbot" / "watch_ui.cpp"
INICIO = "// >>> FUENTES GENERADAS por tools/fuente_reloj.py (no editar a mano)"
FIN = "// <<< FIN DE LAS FUENTES GENERADAS"

ASCII = "".join(chr(c) for c in range(0x20, 0x7F))
LATIN1 = "¡«·»¿ÀÁÇÈÉÍÏÑÒÓÚÜàáçèéíïñòóúü"

# nombre en C, tamaño en px, letras que lleva (el resto del rango 0x20-0xFF va vacío)
TAMANOS = [
    ("uiFontSmall", 22, ASCII + LATIN1),   # "Has dicho", pistas pequeñas, WiFi
    ("uiFontMedium", 28, ASCII + LATIN1),  # barra de abajo, recuadros de qué decir, botones
    ("uiFontBody", 38, ASCII + LATIN1),    # respuestas, títulos, hora de la cabecera
    ("uiFontBig", 72, " %+-./0123456789:gk"),  # cifra grande, hora del recordatorio, volumen
]
PRIMERO, ULTIMO = 0x20, 0xFF


def glifo(fuente, letra):
    """Bits del glifo recortado y sus medidas GFX (ancho, alto, avance, dx, dy)."""
    mascara, (ox, oy) = fuente.getmask2(letra, mode="1", anchor="ls")
    ancho, alto = mascara.size
    puntos = [[mascara.getpixel((x, y)) > 0 for x in range(ancho)] for y in range(alto)]
    filas = [y for y in range(alto) if any(puntos[y])]
    columnas = [x for x in range(ancho) if any(puntos[y][x] for y in range(alto))]
    avance = round(fuente.getlength(letra))
    if not filas:
        return [], 0, 0, avance, 0, 0
    y0, y1, x0, x1 = filas[0], filas[-1], columnas[0], columnas[-1]
    bits = [puntos[y][x] for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    return bits, x1 - x0 + 1, y1 - y0 + 1, avance, ox + x0, oy + y0


def generar(nombre, tamano, letras):
    fuente = ImageFont.truetype(str(TTF), tamano)
    datos, glifos = [], []
    arriba, abajo = 0, 0
    for codigo in range(PRIMERO, ULTIMO + 1):
        letra = chr(codigo)
        if letra not in letras:
            glifos.append((len(datos), 0, 0, 0, 0, 0))
            continue
        bits, ancho, alto, avance, dx, dy = glifo(fuente, letra)
        if alto:
            arriba = max(arriba, -dy)
            abajo = max(abajo, dy + alto)
        glifos.append((len(datos), ancho, alto, avance, dx, dy))
        for i in range(0, len(bits), 8):
            byte = 0
            for j, bit in enumerate(bits[i:i + 8]):
                byte |= (1 if bit else 0) << (7 - j)
            datos.append(byte)
    alto_linea = arriba + abajo + max(4, tamano // 6)

    lineas = [f"// {nombre}: Atkinson Hyperlegible Bold {tamano} px. "
              f"Por encima de la linea base: {arriba} px; por debajo: {abajo} px.",
              f"static const uint8_t {nombre}Bitmaps[] PROGMEM = {{"]
    for i in range(0, len(datos), 24):
        lineas.append("  " + ", ".join(f"0x{b:02X}" for b in datos[i:i + 24]) + ",")
    lineas.append("};")
    lineas.append(f"static const GFXglyph {nombre}Glyphs[] PROGMEM = {{")
    for i in range(0, len(glifos), 4):
        lineas.append("  " + " ".join("{%d, %d, %d, %d, %d, %d}," % g for g in glifos[i:i + 4]))
    lineas.append("};")
    lineas.append(f"const GFXfont {nombre} = {{(uint8_t *){nombre}Bitmaps, (GFXglyph *){nombre}Glyphs, "
                  f"0x{PRIMERO:02X}, 0x{ULTIMO:02X}, {alto_linea}}};")
    return lineas, len(datos)


def main():
    bloque = [INICIO,
              "// Letra: Atkinson Hyperlegible Bold (Braille Institute), licencia SIL OFL 1.1",
              "// (tools/fuente_reloj/OFL.txt). Rango 0x20-0xFF en Latin-1."]
    for nombre, tamano, letras in TAMANOS:
        lineas, total = generar(nombre, tamano, letras)
        bloque += lineas + [""]
        print(f"{nombre}: {tamano} px, {total} bytes")
    bloque[-1] = FIN

    texto = DESTINO.read_text(encoding="utf-8")
    patron = re.compile(re.escape(INICIO) + r".*?" + re.escape(FIN), re.S)
    if not patron.search(texto):
        sys.exit(f"No encuentro las marcas de las fuentes en {DESTINO}.")
    DESTINO.write_text(patron.sub(lambda _: "\n".join(bloque), texto, count=1), encoding="utf-8")
    print(f"Fuentes escritas en {DESTINO}")


if __name__ == "__main__":
    main()
