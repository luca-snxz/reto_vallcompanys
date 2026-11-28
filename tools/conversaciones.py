"""Lee el historial del reloj que guarda `python app.py` (registros/*.jsonl) y lo enseña claro.

Uso (desde la carpeta del repo):
    python tools/conversaciones.py              # las 30 últimas respuestas
    python tools/conversaciones.py -n 100       # las 100 últimas
    python tools/conversaciones.py --dia 2026-11-28
    python tools/conversaciones.py --detalle    # además, qué propuso el LLM y qué cambió el código
    python tools/conversaciones.py --raras      # solo los mensajes donde el código corrigió al LLM

Para cada mensaje enseña la hora, el agente, lo que entendió Brain de la voz, lo que contestamos
y el paso en el que quedó. Marca:
  [NUEVA]   la conversación empieza aquí (Brain eligió agente con esta frase);
  [CIERRA]  aquí se cerró la conversación (el siguiente mensaje vuelve a elegir agente);
  [CÓDIGO]  nuestro código cambió el estado o el mensaje que propuso el LLM;
  [OTRA VERSIÓN] el servidor se reinició con otro código desde el mensaje anterior.

Así se ve dónde se torció algo: si la voz entendió mal (user_text), si el LLM se lió (llm) o si
fue nuestro código (estado_nuevo / reply).
"""

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "registros"

for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8")
    except AttributeError:
        pass


def leer(dia=None, carpeta=CARPETA):
    if dia:
        rutas = [carpeta / f"conversaciones-{dia}.jsonl"]
    else:
        rutas = sorted(carpeta.glob("conversaciones-*.jsonl"))
    entradas = []
    for ruta in rutas:
        if not ruta.is_file():
            continue
        for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
            if not linea.strip():
                continue
            try:
                entradas.append(json.loads(linea))
            except ValueError:
                print(f"(línea {numero} de {ruta.name} no se entiende, la salto)", file=sys.stderr)
    return entradas


def _estado(parms):
    return str((parms or {}).get("Estado") or "") if isinstance(parms, dict) else ""


def _llm_estado(entrada):
    llm = entrada.get("llm")
    if isinstance(llm, dict) and isinstance(llm.get("ModelParms"), dict):
        return _estado(llm["ModelParms"])
    return ""


def _llm_texto(entrada):
    llm = entrada.get("llm")
    return str(llm.get("Message_text") or "").strip() if isinstance(llm, dict) else ""


def codigo_corrigio(entrada):
    """True si nuestro código cambió el estado o el mensaje que propuso el LLM."""
    if not isinstance(entrada.get("llm"), dict):
        return False
    final = _estado(entrada.get("estado_nuevo"))
    texto_final = str(entrada.get("reply") or "")
    return (_llm_estado(entrada) != final) or (_llm_texto(entrada) and _llm_texto(entrada) not in texto_final)


def es_nueva(entrada, anterior):
    if entrada.get("agente_previo") != entrada.get("agente"):
        return True
    return bool(anterior and anterior.get("delete_conversation"))


def formatear(entradas, detalle=False, solo_raras=False):
    lineas = []
    anterior = None
    for entrada in entradas:
        marcas = []
        if es_nueva(entrada, anterior):
            marcas.append("[NUEVA]")
        if anterior and anterior.get("version") != entrada.get("version"):
            marcas.append("[OTRA VERSIÓN]")
        corrigio = codigo_corrigio(entrada)
        if corrigio:
            marcas.append("[CÓDIGO]")
        if entrada.get("delete_conversation"):
            marcas.append("[CIERRA]")
        anterior = entrada
        if solo_raras and not corrigio:
            continue
        hora = str(entrada.get("ts") or "")[11:16]
        cabecera = f"{hora} {entrada.get('agente', '?')}"
        if marcas:
            cabecera += " " + " ".join(marcas)
        lineas.append(cabecera)
        lineas.append(f"   Voz:      {entrada.get('user_text') or '(nada)'}")
        lineas.append(f"   Reloj:    {entrada.get('reply') or '(sin respuesta)'}")
        paso = _estado(entrada.get("estado_nuevo"))
        lineas.append(f"   Paso:     {_estado(entrada.get('estado_previo')) or '(empieza)'} -> {paso or '?'}")
        if detalle:
            lineas.append(f"   LLM:      {_llm_estado(entrada) or '?'} | {_llm_texto(entrada) or '(sin texto)'}")
            llm = entrada.get("llm")
            if isinstance(llm, dict):
                datos = {k: v for k, v in (llm.get("ModelParms") or {}).items() if k not in ("Estado", "Validado")}
                lineas.append(f"   LLM dio:  {json.dumps(datos, ensure_ascii=False)}")
            nuevo = {k: v for k, v in (entrada.get("estado_nuevo") or {}).items() if k not in ("Estado", "Validado")}
            lineas.append(f"   Quedó:    {json.dumps(nuevo, ensure_ascii=False)}")
            lineas.append(f"   Versión:  {entrada.get('version') or '?'}")
        lineas.append("")
    return "\n".join(lineas)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-n", type=int, default=30, help="cuántos mensajes (los últimos)")
    parser.add_argument("--dia", help="AAAA-MM-DD (por defecto, todos los días)")
    parser.add_argument("--detalle", action="store_true", help="propuesta del LLM y estado final")
    parser.add_argument("--raras", action="store_true", help="solo donde el código corrigió al LLM")
    args = parser.parse_args(argv)

    entradas = leer(args.dia)
    if not entradas:
        print(f"No hay historial en {CARPETA}. Se guarda solo con `python app.py` en marcha.")
        return 0
    if args.n > 0:
        entradas = entradas[-args.n:]
    print(formatear(entradas, detalle=args.detalle, solo_raras=args.raras))
    return 0


if __name__ == "__main__":
    sys.exit(main())
