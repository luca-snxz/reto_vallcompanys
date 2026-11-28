"""Descarga los datos reales de Brain a docs/datos/ (solo lecturas GET).

Uso (desde la carpeta del repo):
    python tools/datos.py

Importar `app` no registra nada en Brain (solo lo hace `python app.py`), así que es seguro.
Genera: granjas.json, piensos.json y, por cada granja, granjas/<codigo>.json con
lotes, silos y programa. Además escribe resumen.json con la clasificación de casos.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import get_farm_lots, get_farm_program, get_farm_silos, get_farms, get_piensos  # noqa: E402

DESTINO = Path(__file__).resolve().parent.parent / "docs" / "datos"


def guardar(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def intentar(funcion, *args):
    try:
        return funcion(*args)
    except Exception as exc:  # una granja rota no debe tirar toda la descarga
        return {"_error": f"{type(exc).__name__}: {exc}"}


def main():
    farms_resp = get_farms(False)
    guardar(DESTINO / "granjas.json", farms_resp)
    guardar(DESTINO / "piensos.json", get_piensos())

    farms = farms_resp.get("farms", [])
    print(f"{len(farms)} granjas")
    for farm in farms:
        codigo = str(farm["Granja"])
        detalle = {
            "farm": farm,
            "lotes": intentar(get_farm_lots, codigo),
            "silos": intentar(get_farm_silos, codigo),
            "programa": intentar(get_farm_program, codigo),
        }
        guardar(DESTINO / "granjas" / f"{codigo}.json", detalle)
        print(f"  {codigo} ok")
    print(f"Guardado en {DESTINO}")


if __name__ == "__main__":
    main()
