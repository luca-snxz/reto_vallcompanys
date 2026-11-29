"""Reglas de negocio de PedidoPienso.

Las funciones de este modulo son puras: reciben datos ya descargados de Brain
y no hacen llamadas. Asi se pueden probar sin red.

Los mensajes no usan comillas « » porque el reloj las muestra como "?".
"""

import copy
import math
import re

from . import opcionales

KILOS_MIN_PEDIDO = 5000
KILOS_MAX_PEDIDO = 27000
ERROR_BRAIN = "No puedo consultar los datos ahora. Prueba otra vez."
_CON_PUNTO_DE_MILES = re.compile(r"\d{1,3}(\.\d{3})+(,\d+)?")


def a_kilos(valor):
    """Convierte un valor de kilos a int. Devuelve None si no es un entero valido.

    En texto, el punto es separador de miles ("6.000" -> 6000) y la coma, decimal.
    """
    if isinstance(valor, bool):
        return None
    texto = str(valor).strip()
    if isinstance(valor, str):
        texto = texto.replace(" ", "")
        if _CON_PUNTO_DE_MILES.fullmatch(texto):
            texto = texto.replace(".", "")
    try:
        numero = float(texto.replace(",", "."))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero) or not numero.is_integer():
        return None
    return int(numero)


def normalizar_silo(silo):
    """'02', 2 y ' 2 ' son el mismo silo: '2'."""
    texto = str(silo if silo is not None else "").strip()
    return str(int(texto)) if texto.isdigit() else texto


def iterar_lineas(pedido):
    """Aplana Lineas -> LineasPienso en tuplas (pienso, silo, kilos_original)."""
    for linea in pedido.get("Lineas") or []:
        pienso = str(linea.get("Pienso") or "").strip()
        for reparto in linea.get("LineasPienso") or []:
            yield pienso, normalizar_silo(reparto.get("Silo")), reparto.get("Kilos")


def validar_kilos(pedido, maximo=KILOS_MAX_PEDIDO):
    """Regla 8: cada linea > 0 y total entre 5000 y 27000 kg (incluidos).

    Con `maximo=None` no se comprueba el maximo (pedido que se va a dividir, opcional 2).
    """
    errores = []
    total = 0
    lineas = list(iterar_lineas(pedido))
    if not lineas:
        return ["El pedido no tiene líneas."]
    for pienso, silo, kilos_original in lineas:
        kilos = a_kilos(kilos_original)
        if kilos is None or kilos <= 0:
            errores.append(f"Kilos no válidos para {pienso} en silo {silo}.")
        else:
            total += kilos
    if errores:
        return errores
    if total < KILOS_MIN_PEDIDO:
        errores.append(f"Total {total} kg. El mínimo es {KILOS_MIN_PEDIDO} kg.")
    elif maximo is not None and total > maximo:
        errores.append(f"Total {total} kg. El máximo es {maximo} kg.")
    return errores


def kilos_por_silo(pedido):
    """Suma los kilos de todas las lineas que van a cada silo."""
    totales = {}
    for _, silo, kilos_original in iterar_lineas(pedido):
        totales[silo] = totales.get(silo, 0) + (a_kilos(kilos_original) or 0)
    return totales


def validar_silos(pedido, silos):
    """Regla 5: cada silo es de la granja y la suma por silo no supera su capacidad.

    `silos` es get_farm_silos(granja)["silos"].
    """
    capacidades = {normalizar_silo(s.get("Silo")): s.get("Capacidad") for s in silos or []}
    errores = []
    for silo, kilos in kilos_por_silo(pedido).items():
        if silo not in capacidades:
            errores.append(f"El silo {silo} no es de esta granja.")
        elif capacidades[silo] is not None and kilos > capacidades[silo]:
            errores.append(
                f"Silo {silo}: {kilos} kg superan su capacidad de {capacidades[silo]} kg."
            )
    return errores


def validar_catalogo(pedido, piensos, tipo_granja):
    """Regla 6 (catalogo): el pienso existe y es del circuito de la granja.

    En get_piensos(), `Etapa` con valor -> ENGORDE; `None` -> MADRES. No se mezclan.
    """
    catalogo = {str(p.get("Pienso") or "").strip(): p for p in piensos or []}
    tipo = str(tipo_granja or "").strip().upper()
    errores = []
    for pienso in dict.fromkeys(p for p, _, _ in iterar_lineas(pedido)):
        datos = catalogo.get(pienso)
        if datos is None:
            errores.append(f"El pienso {pienso} no existe.")
        elif (datos.get("Etapa") is not None) != (tipo == "ENGORDE"):
            errores.append(f"El pienso {pienso} no es para granjas de {tipo}.")
    return errores


def validar_programa_madres(pedido, rows):
    """Regla 6 (MADRES): el pienso de cada linea debe ser el que el programa asigna a su silo.

    `rows` es get_farm_program(granja)["program"]["rows"]. Sin etapas.
    """
    permitidos = {}
    for row in rows or []:
        silo = normalizar_silo(row.get("Silo"))
        permitidos.setdefault(silo, set()).add(str(row.get("Pienso") or "").strip())
    errores = []
    for pienso, silo, _ in iterar_lineas(pedido):
        if silo not in permitidos:
            errores.append(f"El silo {silo} no tiene pienso en el programa.")
        elif pienso not in permitidos[silo]:
            opciones = ", ".join(sorted(permitidos[silo]))
            # Frase más corta y natural para la voz. En la prueba P11 del reloj (29/11) la de antes
            # («El silo 1 no admite CM-30. Admite: CM-20.») dio «Algo ha fallado» dos veces aunque
            # el servidor sí contestó; la causa no se sabe (ver docs/PRUEBAS_RELOJ.md, P11).
            errores.append(f"En el silo {silo} va {opciones}, no {pienso}.")
    return errores


def etapa_actual(rows):
    """ENGORDE: la etapa mas alta con Real > 0; si todas son 0, la etapa 1."""
    con_consumo = [int(r["Etapa"]) for r in rows if (r.get("Real") or 0) > 0]
    return max(con_consumo) if con_consumo else 1


def limites_etapa(row):
    """ENGORDE: (minimo para pasar de etapa, maximo permitido en la etapa).

    Se multiplica antes de dividir y se redondea: con `22000 * (1 + 40/100)` la coma
    flotante da 30799.999... y un pedido de justo 30800 kg se rechazaria.
    """
    prevista = row.get("Prevista") or 0
    minimo = round(prevista * (100 - (row.get("DesvioInf") or 0)) / 100, 6)
    maximo = round(prevista * (100 + (row.get("Desvio") or 0)) / 100, 6)
    return minimo, maximo


def validar_programa_engorde(pedido, rows, piensos):
    """Regla 6 (ENGORDE): etapa permitida, minimo para pasar, maximo y medicados.

    Los piensos secundarios (opcional 4) se validan con opcionales.validar_secundario.

    `rows` es get_farm_program(granja)["program"]["rows"] y `piensos` es
    get_piensos()["piensos"]. Los limites se aplican a Real + kilos del pedido
    en esa etapa, sumando todas sus lineas.
    """
    por_etapa = {int(r["Etapa"]): r for r in rows or []}
    if not por_etapa:
        return ["La granja no tiene programa de engorde."]
    etapa_de_pienso = {str(r.get("Pienso") or "").strip(): e for e, r in por_etapa.items()}
    medicados = {str(p.get("Pienso") or "").strip() for p in piensos or [] if p.get("Medicado")}
    actual = etapa_actual(rows)
    ultima = max(por_etapa)

    errores = []
    kilos_etapa = {}
    kilos_secundarios = {}
    for pienso, _, kilos_original in iterar_lineas(pedido):
        etapa = etapa_de_pienso.get(pienso)
        if etapa is None and opcionales.es_secundario(pienso, piensos or []):
            # Opcional 4: secundario de ENGORDE. Se valida aparte, con todas sus lineas sumadas.
            kilos_secundarios[pienso] = kilos_secundarios.get(pienso, 0) + (a_kilos(kilos_original) or 0)
            continue
        if etapa is None or etapa < actual:
            errores.append(f"{pienso}: este pienso no está disponible en la etapa actual de la granja.")
            continue
        if etapa == ultima and pienso in medicados:
            errores.append(f"{pienso} es medicado y no se permite en la última etapa.")
            continue
        kilos_etapa[etapa] = kilos_etapa.get(etapa, 0) + (a_kilos(kilos_original) or 0)

    for etapa in sorted(kilos_etapa):
        for anterior in range(actual, etapa):
            fila = por_etapa[anterior]
            minimo, _ = limites_etapa(fila)
            proyectado = (fila.get("Real") or 0) + kilos_etapa.get(anterior, 0)
            if proyectado < minimo:
                faltan = math.ceil(minimo - proyectado)
                errores.append(
                    f"Faltan {faltan} kg de etapa {anterior} para pedir etapa {etapa}."
                )
                break
        fila = por_etapa[etapa]
        _, maximo = limites_etapa(fila)
        real = fila.get("Real") or 0
        if real + kilos_etapa[etapa] > maximo:
            quedan = max(0, math.floor(maximo - real))
            errores.append(f"Etapa {etapa}: solo quedan {quedan} kg hasta el máximo.")

    # Opcional 4: el secundario solo vale en su etapa (la actual) y hasta Prevista - Real.
    # Sus kilos no cuentan para el maximo de la etapa del principal (duda en docs/PLAN.md).
    programa = {"program_type": "ENGORDE", "rows": rows}
    for pienso, kilos in kilos_secundarios.items():
        error = opcionales.validar_secundario(pienso, kilos, programa, piensos)
        if error:
            errores.append(error)
    return errores


def normalizar_pedido(pedido):
    """Copia del pedido con Granja, Lote y Pienso sin espacios, Silo normalizado y Kilos int."""
    normalizado = copy.deepcopy(pedido)
    for campo in ("Granja", "LoteGranja", "FechaPedido"):
        normalizado[campo] = str(normalizado.get(campo) or "").strip()
    for linea in normalizado.get("Lineas") or []:
        linea["Pienso"] = str(linea.get("Pienso") or "").strip()
        for reparto in linea.get("LineasPienso") or []:
            reparto["Silo"] = normalizar_silo(reparto.get("Silo"))
            kilos = a_kilos(reparto.get("Kilos"))
            if kilos is not None:
                reparto["Kilos"] = kilos
    return normalizado


def _mismo_lote(a, b):
    """'3' y '03' son el mismo lote (como los silos): el LLM no siempre pone el cero."""
    a, b = str(a or "").strip(), str(b or "").strip()
    if a.isdigit() and b.isdigit():
        return int(a) == int(b)
    return a.upper() == b.upper()


def validar_lote(lote_pedido, lots):
    """Regla 4: devuelve (lote, errores, pregunta, candidatos). Nunca elige entre varios."""
    activos = [str(l.get("Lote")).strip() for l in lots or [] if l.get("Estado") is True]
    if not activos:
        return "", ["La granja no tiene ningún lote activo."], None, []
    elegido = next((a for a in activos if lote_pedido and _mismo_lote(lote_pedido, a)), None)
    if elegido:
        return elegido, [], None, []  # siempre con el codigo oficial ('03', no '3')
    errores = [f"El lote {lote_pedido} no está activo."] if lote_pedido else []
    if len(activos) == 1:
        return ("", errores, None, []) if lote_pedido else (activos[0], [], None, [])
    pregunta = f"Hay {len(activos)} lotes activos: {', '.join(activos)}. ¿Cuál quieres?"
    return "", errores, pregunta, activos


def validar_pedido(pedido, brain_api, dividir=False):
    """Aplica las reglas de negocio 1, 3, 4, 5, 6 y 8. No crea nada.

    `pedido` llega con codigos oficiales (el matching ya esta hecho). Puede ser
    el dict del pedido o la lista ModelParms["Pedido"].

    Con `dividir=True` (opcional 2, pedidos de mas de 27000 kg) se valida el pedido
    ENTERO con todas las reglas menos el maximo de 27000 (capacidad de silos y limites
    de etapa con la suma total), y despues se divide con opcionales.dividir_pedido.
    El resultado lleva ademas `pedidos`: la lista de trozos (o [pedido] si no hace falta
    dividir), cada uno entre 5000 y 27000 kg.
    """
    resultado = {"ok": False, "errores": [], "pregunta": None, "lotes_candidatos": [], "pedido_normalizado": {}}
    if dividir:
        resultado["pedidos"] = []
    if isinstance(pedido, list):
        if len(pedido) != 1:
            resultado["errores"].append(
                "Solo se puede pedir para una granja cada vez." if pedido else "No hay pedido."
            )
            return resultado
        pedido = pedido[0]
    pedido = normalizar_pedido(pedido or {})
    resultado["pedido_normalizado"] = pedido
    errores = resultado["errores"]
    granja = pedido["Granja"]
    programa = None  # (tipo, rows, piensos): para validar cada trozo si hay que dividir

    if not granja:
        errores.append("Falta la granja.")
        return resultado
    try:
        farm = brain_api["get_farm"](granja)["farm"]
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        errores.append(f"La granja {granja} no existe." if status == 404 else ERROR_BRAIN)
        return resultado
    if not farm or not farm.get("Vigente"):
        errores.append(f"La granja {granja} no está vigente.")
        return resultado

    try:
        lote, errores_lote, pregunta, candidatos = validar_lote(
            pedido["LoteGranja"], brain_api["get_farm_lots"](granja)["lots"]
        )
        pedido["LoteGranja"] = lote
        errores.extend(errores_lote)
        resultado["pregunta"] = pregunta
        resultado["lotes_candidatos"] = candidatos

        errores.extend(validar_kilos(pedido, None if dividir else KILOS_MAX_PEDIDO))
        if pedido.get("Lineas"):
            errores.extend(validar_silos(pedido, brain_api["get_farm_silos"](granja)["silos"]))
            program = brain_api["get_farm_program"](granja)["program"]
            piensos = brain_api["get_piensos"]()["piensos"]
            tipo = str(farm.get("TipoGranja") or program.get("program_type") or "").strip().upper()
            errores_catalogo = validar_catalogo(pedido, piensos, tipo)
            errores.extend(errores_catalogo)
            if not errores_catalogo:
                rows = program.get("rows") or []
                programa = (tipo, rows, piensos)
                if tipo == "MADRES":
                    errores.extend(validar_programa_madres(pedido, rows))
                elif tipo == "ENGORDE":
                    errores.extend(validar_programa_engorde(pedido, rows, piensos))
                else:
                    errores.append(f"Tipo de granja desconocido: {tipo or 'vacío'}.")
    except Exception:
        errores.append(ERROR_BRAIN)

    resultado["ok"] = not errores and resultado["pregunta"] is None
    if dividir and resultado["ok"]:
        _dividir(resultado, programa)
    return resultado


def _errores_programa(pedido, programa):
    tipo, rows, piensos = programa
    if tipo == "MADRES":
        return validar_programa_madres(pedido, rows)
    if tipo == "ENGORDE":
        return validar_programa_engorde(pedido, rows, piensos)
    return []


def _dividir(resultado, programa=None):
    """Opcional 2: parte el pedido ya validado entero y comprueba cada trozo (5000-27000 kg).

    Cada pedido generado tiene que cumplir todas las reglas por si solo. Silos y maximos ya
    cumplen, porque el pedido entero los cumple. El minimo para pasar de etapa no: un trozo
    puede llevar poco pienso de la etapa actual. Por eso se valida el programa trozo a trozo."""
    pedido = resultado["pedido_normalizado"]
    total = sum(kilos_por_silo(pedido).values())
    if total <= KILOS_MAX_PEDIDO:
        resultado["pedidos"] = [pedido]
        return
    trozos = opcionales.dividir_pedido(pedido, KILOS_MAX_PEDIDO, KILOS_MIN_PEDIDO)
    if len(trozos) < 2 or any(validar_kilos(trozo) for trozo in trozos):
        resultado["errores"].append(f"Total {total} kg. El máximo es {KILOS_MAX_PEDIDO} kg.")
        resultado["ok"] = False
        return
    for trozo in trozos if programa else []:
        errores = _errores_programa(trozo, programa)
        if errores:
            resultado["errores"].append(
                f"Partido en {len(trozos)} pedidos, cada uno tiene que cumplir el programa "
                f"por sí solo. {errores[0]}"
            )
            resultado["ok"] = False
            return
    resultado["pedidos"] = trozos
