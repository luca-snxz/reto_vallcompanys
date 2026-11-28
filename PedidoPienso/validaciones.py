"""Reglas de negocio de PedidoPienso.

Las funciones de este modulo son puras: reciben datos ya descargados de Brain
y no hacen llamadas. Asi se pueden probar sin red.

Los mensajes van sin tildes porque la fuente del reloj solo tiene ASCII.
"""

import math

KILOS_MIN_PEDIDO = 5000
KILOS_MAX_PEDIDO = 27000


def a_kilos(valor):
    """Convierte un valor de kilos a int. Devuelve None si no es un entero valido."""
    if isinstance(valor, bool):
        return None
    try:
        numero = float(str(valor).strip().replace(",", "."))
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


def validar_kilos(pedido):
    """Regla 8: cada linea > 0 y total entre 5000 y 27000 kg (incluidos)."""
    errores = []
    total = 0
    lineas = list(iterar_lineas(pedido))
    if not lineas:
        return ["El pedido no tiene lineas."]
    for pienso, silo, kilos_original in lineas:
        kilos = a_kilos(kilos_original)
        if kilos is None or kilos <= 0:
            errores.append(f"Kilos no validos para {pienso} en silo {silo}.")
        else:
            total += kilos
    if errores:
        return errores
    if total < KILOS_MIN_PEDIDO:
        errores.append(f"Total {total} kg. El minimo es {KILOS_MIN_PEDIDO} kg.")
    elif total > KILOS_MAX_PEDIDO:
        errores.append(f"Total {total} kg. El maximo es {KILOS_MAX_PEDIDO} kg.")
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
            errores.append(f"El silo {silo} no admite {pienso}. Admite: {opciones}.")
    return errores


def etapa_actual(rows):
    """ENGORDE: la etapa mas alta con Real > 0; si todas son 0, la etapa 1."""
    con_consumo = [int(r["Etapa"]) for r in rows if (r.get("Real") or 0) > 0]
    return max(con_consumo) if con_consumo else 1


def limites_etapa(row):
    """ENGORDE: (minimo para pasar de etapa, maximo permitido en la etapa)."""
    prevista = row.get("Prevista") or 0
    minimo = prevista * (1 - (row.get("DesvioInf") or 0) / 100)
    maximo = prevista * (1 + (row.get("Desvio") or 0) / 100)
    return minimo, maximo


def validar_programa_engorde(pedido, rows, piensos):
    """Regla 6 (ENGORDE): etapa permitida, minimo para pasar, maximo y medicados.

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
    for pienso, _, kilos_original in iterar_lineas(pedido):
        etapa = etapa_de_pienso.get(pienso)
        if etapa is None or etapa < actual:
            errores.append(f"{pienso}: este pienso no esta disponible en la granja-etapa actual.")
            continue
        if etapa == ultima and pienso in medicados:
            errores.append(f"{pienso} es medicado y no se permite en la ultima etapa.")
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
            errores.append(f"Etapa {etapa}: solo quedan {quedan} kg hasta el maximo.")
    return errores
