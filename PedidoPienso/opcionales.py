"""Opcionales de PedidoPienso (P6): funciones puras, sin llamar a Brain.

- fecha_entrega / ajustar_fecha / fecha_desde_dia : opcional 6 (fecha de entrega, corte 13:00).
- dividir_pedido                                  : opcional 2 (pedidos > 27000 kg).
- info_granja / mensaje_granja                    : opcional 5 (etapa actual, pienso principal, pendiente).
- validar_secundario                              : opcional 4 (piensos secundarios por etapa).
- listar_*                                        : opcionales 1 y 3 (consultas y mensajes cortos de reloj).

El agente les pasa los datos ya descargados de Brain. Los pedidos usan la estructura de
GUIA_PEDIDO_PIENSO.md (Lineas -> LineasPienso -> Kilos/Silo).
"""

import copy
import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HORA_CORTE = 13
KILOS_MIN = 5000
KILOS_MAX = 27000


# --------------------------------------------------------------------------- fecha de entrega

def ahora_espana():
    """Hora de España. En Windows sin el paquete `tzdata` no hay zonas horarias: se usa la hora
    local del ordenador (estamos en España), sin añadir dependencias."""
    try:
        return datetime.now(ZoneInfo("Europe/Madrid"))
    except ZoneInfoNotFoundError:
        return datetime.now()


def _siguiente_laborable(dia):
    while dia.weekday() >= 5:
        dia += timedelta(days=1)
    return dia


def fecha_entrega(ahora=None):
    """Fecha de entrega automatica (date). Antes de las 13:00 -> +1 dia; despues -> +2;
    fin de semana -> siguiente laborable. Viernes: antes 13:00 lunes, despues martes."""
    ahora = ahora or ahora_espana()
    dias = 1 if ahora.hour < HORA_CORTE else 2
    if ahora.weekday() == 4:  # excepcion del viernes: lunes antes de las 13:00, martes despues
        dias = 3 if ahora.hour < HORA_CORTE else 4
    return _siguiente_laborable(ahora.date() + timedelta(days=dias))


def ajustar_fecha(fecha, ahora=None):
    """Fecha pedida por el usuario: lunes-viernes se respeta; sabado/domingo -> lunes si el
    pedido es antes de las 13:00, martes si es a partir de esa hora."""
    ahora = ahora or ahora_espana()
    if fecha.weekday() < 5:
        return fecha
    lunes = fecha + timedelta(days=7 - fecha.weekday())
    return lunes if ahora.hour < HORA_CORTE else lunes + timedelta(days=1)


def fecha_desde_dia(dia, ahora=None):
    """'dia 25': mes y anio actuales; si ya paso, la siguiente ocurrencia valida. Devuelve la
    fecha pedida SIN ajustar (pasala por ajustar_fecha) o None si el dia no existe nunca."""
    ahora = ahora or ahora_espana()
    hoy = ahora.date()
    anio, mes = hoy.year, hoy.month
    for _ in range(14):
        try:
            candidata = date(anio, mes, dia)
        except ValueError:
            candidata = None
        if candidata and candidata > hoy:
            return candidata
        mes += 1
        if mes > 12:
            anio, mes = anio + 1, 1
    return None


def formato_fecha(fecha):
    return fecha.strftime("%Y%m%d")


# --------------------------------------------------------------------------- dividir pedidos

def _kilos(valor):
    return int(round(float(valor)))


def total_kilos(pedido):
    return sum(_kilos(l["Kilos"]) for g in pedido.get("Lineas", []) for l in g.get("LineasPienso", []))


def dividir_pedido(pedido, maximo=KILOS_MAX, minimo=KILOS_MIN):
    """Divide un pedido de mas de `maximo` kg en varios, a partes iguales, cada uno con total
    entre `minimo` y `maximo`. Si no hace falta dividir, devuelve [pedido]. Los hijos conservan
    Granja, FechaPedido, LoteGranja y Observaciones.

    Cada trozo lleva su parte de cada linea (el mismo pedido en pequeno). Asi tiene la misma
    mezcla de etapas que el pedido entero y, si se puede, cumple el programa por si solo. Antes
    se cortaba en el orden de las lineas y un trozo podia quedarse solo con el pienso de la
    etapa siguiente (lo vio Samuel). Reparte con enteros: siempre da los mismos trozos."""
    try:
        items = [(g["Pienso"], l["Silo"], _kilos(l["Kilos"]))
                 for g in pedido["Lineas"] for l in g["LineasPienso"]]
    except (KeyError, TypeError, ValueError):
        return [pedido]  # pedido incompleto o kilos no numéricos: que lo rechace la validación
    if any(k <= 0 for _, _, k in items):
        return [pedido]  # cada línea > 0: que lo rechace la validación
    total = sum(k for _, _, k in items)
    if total <= maximo:
        return [pedido]
    n = math.ceil(total / maximo)
    base, resto = divmod(total, n)
    objetivos = [base + (1 if i < resto else 0) for i in range(n)]
    if min(objetivos) < minimo:
        return [pedido]  # no se puede cumplir el minimo: lo rechazara la validacion normal

    restantes = [k for _, _, k in items]
    total_restante = total
    hijos = []
    for t, objetivo in enumerate(objetivos):
        if t == n - 1:
            partes = list(restantes)
        else:
            # Parte proporcional de lo que queda de cada linea; los kilos sueltos del redondeo
            # van a las lineas con mas decimales (y, si empatan, a la primera).
            exactas = [k * objetivo for k in restantes]
            partes = [e // total_restante for e in exactas]
            sobran = objetivo - sum(partes)
            orden = sorted(range(len(items)), key=lambda i: (-(exactas[i] % total_restante), i))
            for i in orden[:sobran]:
                partes[i] += 1
        restantes = [r - p for r, p in zip(restantes, partes)]
        total_restante -= objetivo
        grupos = {}
        for (pienso, silo, _), kilos in zip(items, partes):
            if kilos > 0:
                grupos.setdefault(pienso, []).append({"Kilos": str(kilos), "Silo": silo})
        hijo = copy.deepcopy({k: v for k, v in pedido.items() if k != "Lineas"})
        hijo["Lineas"] = [{"Pienso": p, "LineasPienso": ls} for p, ls in grupos.items()]
        hijos.append(hijo)
    return hijos


# --------------------------------------------------------------------------- info de granja

def _num(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return 0.0


def etapa_actual(rows):
    """Etapa mas alta con Real > 0; si todas son 0, la 1 (None si no hay etapas: MADRES)."""
    etapas = [(int(r["Etapa"]), _num(r.get("Real"))) for r in rows if r.get("Etapa") not in (None, "")]
    if not etapas:
        return None
    con_real = [e for e, real in etapas if real > 0]
    return max(con_real) if con_real else 1


def _pendiente(fila):
    return max(0, int(_num(fila.get("Prevista")) - _num(fila.get("Real"))))


def info_granja(farm, programa):
    """`programa` = get_farm_program(...)["program"].
    ENGORDE -> {"tipo","etapa","pienso","pendiente"}; MADRES -> {"tipo","etapa": None,"piensos"}."""
    tipo = programa.get("program_type") or farm.get("TipoGranja")
    rows = programa.get("rows", [])
    etapa = etapa_actual(rows)
    if etapa is None:
        return {"tipo": tipo, "etapa": None, "piensos": sorted({r["Pienso"] for r in rows})}
    fila = next(r for r in rows if int(r["Etapa"]) == etapa)
    return {"tipo": tipo, "etapa": etapa, "pienso": fila["Pienso"], "pendiente": _pendiente(fila)}


def _limites(fila):
    """(mínimo para pasar, máximo) de una etapa, igual que validaciones.limites_etapa.

    Se multiplica antes de dividir: con `22000 * (1 + 40/100)` la coma flotante da 30799,99…
    y el reloj decía que cabía un kilo menos de lo que la validación deja pedir.
    (No se importa de validaciones porque validaciones ya importa este módulo.)
    """
    prevista = _num(fila.get("Prevista"))
    minimo = round(prevista * (100 - _num(fila.get("DesvioInf"))) / 100, 6)
    maximo = round(prevista * (100 + _num(fila.get("Desvio"))) / 100, 6)
    return minimo, maximo


def mensaje_granja(farm, programa):
    """Opcional 5 (etapa, pienso principal y pendiente) más lo que la validación deja pedir.

    Sale de las mismas cuentas que validaciones.validar_programa_engorde, para que el reloj no
    diga «pendiente 2900 kg» y luego acepte 5900 sin explicar por qué (granja 0001, F2-10).
    """
    info = info_granja(farm, programa)
    nombre = farm.get("Nombre", farm.get("Granja"))
    if info["etapa"] is None:
        return f"{nombre} (madres). Piensos: {', '.join(info['piensos'])}."
    rows = programa.get("rows", [])
    fila = next(r for r in rows if int(r["Etapa"]) == info["etapa"])
    real = _num(fila.get("Real"))
    minimo, maximo = _limites(fila)
    cabe = max(0, math.floor(maximo - real))
    if info["pendiente"] == 0:
        # Etapa ya cubierta (prueba P14 del reloj: «etapa 3, pienso CC-31, pendiente 0 kg» no
        # decía qué se podía pedir).
        texto = f"{nombre}: la etapa {info['etapa']} ({info['pienso']}) ya está cubierta"
        texto += f"; caben {cabe} kg más." if cabe else "."
    else:
        texto = f"{nombre}: etapa {info['etapa']}, pienso {info['pienso']}, pendiente {info['pendiente']} kg"
        texto += f" (caben {cabe})." if cabe != info["pendiente"] else "."
    siguiente = next((r for r in rows if int(r["Etapa"]) == info["etapa"] + 1), None)
    if siguiente and real >= minimo:
        texto += f" Ya puedes pedir {siguiente['Pienso']} (etapa {info['etapa'] + 1})."
    return texto


# --------------------------------------------------------------------------- secundarios

def es_secundario(pienso, piensos):
    """True si el pienso es de ENGORDE y no es principal en ninguna etapa del catálogo."""
    filas = [p for p in piensos if p["Pienso"] == pienso and p.get("Etapa") not in (None, "")]
    return bool(filas) and not any(p.get("Principal") for p in filas)


def validar_secundario(pienso, kilos, programa, piensos):
    """Pienso secundario (Principal=false) de ENGORDE: solo en su etapa y hasta el pendiente
    (Prevista - Real) de esa etapa. Devuelve None si vale o un mensaje de error corto.
    `kilos` = kilos de ese pienso en el pedido; `piensos` = get_piensos()["piensos"]."""
    if programa.get("program_type") == "MADRES":
        return "Los piensos secundarios no valen en granjas de madres."
    etapas = {int(p["Etapa"]) for p in piensos
              if p["Pienso"] == pienso and p.get("Etapa") not in (None, "") and not p.get("Principal")}
    if not etapas:
        return f"{pienso} no es un pienso secundario."
    etapa = etapa_actual(programa.get("rows", []))
    if etapa not in etapas:
        return f"{pienso} no corresponde a la etapa actual ({etapa})."
    ultima = max(int(r["Etapa"]) for r in programa["rows"] if r.get("Etapa") not in (None, ""))
    medicado = any(p.get("Medicado") for p in piensos if p["Pienso"] == pienso)
    if medicado and etapa == ultima:  # regla 6 obligatoria: nada medicado en la última etapa
        return f"{pienso} es medicado y no vale en la última etapa."
    fila = next(r for r in programa["rows"] if int(r["Etapa"]) == etapa)
    pendiente = _pendiente(fila)
    if _kilos(kilos) > pendiente:
        return f"{pienso} supera el pendiente de la etapa {etapa} ({pendiente} kg)."
    return None


# --------------------------------------------------------------------------- consultas

def listar_granjas(farms):
    return "; ".join(f"{f['Granja']} {f['Nombre']}" for f in farms) or "Sin granjas."


def listar_piensos(piensos):
    vistos, salida = set(), []
    for p in piensos:
        if p["Pienso"] not in vistos:
            vistos.add(p["Pienso"])
            salida.append(f"{p['Pienso']} {p['Descripcion']}")
    return "; ".join(salida) or "Sin piensos."


def piensos_de_granja(farm, programa, piensos):
    """Opcional 1: qué piensos tiene la granja ahora, en un mensaje corto de reloj.

    MADRES: el pienso de cada silo. ENGORDE: el principal y los secundarios de la etapa actual
    (sin medicados en la última) y el principal de la siguiente. Es orientativo: los kilos, el
    pendiente y el mínimo para pasar de etapa se validan al hacer el pedido.
    `programa` = get_farm_program(...)["program"]; `piensos` = get_piensos()["piensos"].
    """
    nombre = farm.get("Nombre") or farm.get("Granja")
    rows = programa.get("rows") or []
    etapa = etapa_actual(rows)
    if etapa is None:
        partes = [f"{r['Pienso']} silo {r.get('Silo', '?')}" for r in rows]
        return f"Piensos de {nombre} (madres): {', '.join(partes) or 'sin programa'}."
    por_etapa = {int(r["Etapa"]): r for r in rows if r.get("Etapa") not in (None, "")}
    ultima = max(por_etapa)
    principal = por_etapa[etapa]["Pienso"]
    secundarios = sorted({
        p["Pienso"] for p in piensos
        if p.get("Etapa") not in (None, "") and int(p["Etapa"]) == etapa
        and p["Pienso"] != principal and es_secundario(p["Pienso"], piensos)
        and not (p.get("Medicado") and etapa == ultima)
    })
    texto = f"{nombre}, etapa {etapa}: {principal}"
    if secundarios:
        texto += f" (secundarios {', '.join(secundarios)})"
    if etapa + 1 in por_etapa:
        texto += f". Siguiente etapa: {por_etapa[etapa + 1]['Pienso']}"
    return texto + "."


def listar_silos(silos):
    return "; ".join(f"silo {s['Silo']}: {int(s['Capacidad'])} kg" for s in silos) or "Sin silos."


def listar_programa(programa):
    partes = []
    for r in programa.get("rows", []):
        if r.get("Etapa") in (None, ""):
            partes.append(f"{r['Pienso']} silo {r.get('Silo', '?')}")
        else:
            partes.append(f"E{r['Etapa']} {r['Pienso']} {int(_num(r['Real']))}/{int(_num(r['Prevista']))} kg")
    return "; ".join(partes) or "Sin programa."
