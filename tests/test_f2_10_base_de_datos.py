"""F2-10: todas las granjas de la base de datos contra las reglas de PedidoPienso.

Para cada granja de docs/datos/ (foto de Brain, igual a la de hoy) se generan pedidos de una
línea con cada pienso del catálogo y cada silo, más los casos límite de kilos y capacidad. Un
«oráculo» escrito aparte, leyendo solo los datos y las reglas oficiales
(REGLAS_RETO_PEDIDO_PIENSO.md y GUIA_PEDIDO_PIENSO.md), dice si el pedido es válido. El agente
completo (validateResponse + processResponse, con el LLM simulado) tiene que coincidir:

- válido   -> resumen (PP_CONFIRM) y, con «sí», crea exactamente esas líneas;
- inválido -> sigue en captura y, aunque el LLM diga PP_CREATE con un «sí», no crea nada.

El oráculo no importa nada de PedidoPienso: si discrepa, uno de los dos está mal y hay que
mirar la regla.
"""

import copy
import json
import math
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
FARMS = json.loads((DATOS / "granjas.json").read_text(encoding="utf-8"))["farms"]
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]
GRANJAS = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((DATOS / "granjas").glob("*.json"))}

KILOS_MIN, KILOS_MAX = 5000, 27000


# --------------------------------------------------------------------------- Brain falso

class BrainDatos(dict):
    def __init__(self):
        super().__init__()
        self.creados = []
        self.update({
            "get_farms": lambda vigente_only=True: {
                "farms": [f for f in FARMS if f["Vigente"] or not vigente_only]},
            "get_farm": lambda c: {"farm": GRANJAS[c]["farm"]},
            "get_farm_lots": lambda c: copy.deepcopy(GRANJAS[c]["lotes"]),
            "get_farm_silos": lambda c: copy.deepcopy(GRANJAS[c]["silos"]),
            "get_farm_program": lambda c: copy.deepcopy(GRANJAS[c]["programa"]),
            "get_piensos": lambda: {"piensos": copy.deepcopy(PIENSOS)},
            "create_pedido": self._create,
        })

    def _create(self, granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
        self.creados.append({"granja": granja, "lote": lote_granja, "lines": lines})
        return {"pedido": {"pedido_id": 500 + len(self.creados),
                           "kilos_totales": sum(l["kilos"] for l in lines)}}


def pedido(granja, lineas, lote=""):
    """lineas: [(pienso, silo, kilos), ...] -> un Pedido como lo devuelve el LLM."""
    por_pienso = {}
    for pienso, silo, kilos in lineas:
        por_pienso.setdefault(pienso, []).append({"Kilos": str(kilos), "Silo": str(silo)})
    return {"Granja": granja, "FechaPedido": "20261201", "LoteGranja": lote, "Observaciones": "",
            "Lineas": [{"Pienso": p, "LineasPienso": lp} for p, lp in por_pienso.items()]}


def turno(brain, texto, estado_llm, pedidos, previo=None):
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    agente.set_llm_response({
        "ModelName": "PedidoPienso",
        "ModelParms": {"Pedido": copy.deepcopy(pedidos), "Estado": estado_llm, "Validado": "No"},
        "Message_text": "", "Message_voice": "",
    })
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


def estado(r):
    return r["agent_state"]["ModelParms"].get("Estado")


# --------------------------------------------------------------------------- oráculo

def _farm(cod):
    return GRANJAS[cod]["farm"]


def lotes_activos(cod):
    return [l["Lote"] for l in GRANJAS[cod]["lotes"].get("lots", []) if l.get("Estado")]


def silos(cod):
    return {str(s["Silo"]): s["Capacidad"] for s in GRANJAS[cod]["silos"]["silos"]}


def filas(cod):
    return GRANJAS[cod]["programa"]["program"]["rows"]


def tipo(cod):
    return GRANJAS[cod]["programa"]["program"]["program_type"]


def catalogo(pienso):
    return [p for p in PIENSOS if p["Pienso"] == pienso]


def es_medicado(pienso):
    return any(p.get("Medicado") for p in catalogo(pienso))


def etapas_engorde(cod):
    return {int(r["Etapa"]): r for r in filas(cod)}


def etapa_en_curso(cod):
    """GUIA: la etapa más alta con Real > 0; si todas son 0, la 1."""
    con_real = [e for e, r in etapas_engorde(cod).items() if (r.get("Real") or 0) > 0]
    return max(con_real) if con_real else 1


def minimo(r):
    return r["Prevista"] * (100 - r["DesvioInf"]) / 100  # Prevista * (1 - DesvioInf/100), sin coma flotante


def maximo(r):
    return r["Prevista"] * (100 + r["Desvio"]) / 100


def motivo_programa(cod, lineas):
    """Motivo por el que el programa rechaza el pedido, o None si lo permite."""
    if tipo(cod) == "MADRES":
        permitidos = {}
        for r in filas(cod):
            permitidos.setdefault(str(r["Silo"]), set()).add(r["Pienso"])
        for pienso, silo, _ in lineas:
            cat = catalogo(pienso)
            if not cat or any(p.get("Etapa") is not None for p in cat):
                return f"{pienso} no es de MADRES"
            if pienso not in permitidos.get(str(silo), set()):
                return f"silo {silo} no lleva {pienso}"
        return None

    etapas = etapas_engorde(cod)
    actual = etapa_en_curso(cod)
    ultima = max(etapas)
    principal = {r["Pienso"]: e for e, r in etapas.items()}
    kilos_etapa = {}
    kilos_secundario = {}
    for pienso, _, kilos in lineas:
        cat = catalogo(pienso)
        if not cat or all(p.get("Etapa") is None for p in cat):
            return f"{pienso} no es de ENGORDE"
        if pienso in principal:
            e = principal[pienso]
            if e < actual:
                return f"{pienso} es de una etapa ya pasada"
            if e == ultima and es_medicado(pienso):
                return f"{pienso} medicado en la última etapa"
            kilos_etapa[e] = kilos_etapa.get(e, 0) + kilos
        else:  # secundario (opcional 4): solo en su etapa y hasta Prevista - Real
            sus_etapas = {int(p["Etapa"]) for p in cat if p.get("Etapa") is not None and not p.get("Principal")}
            if actual not in sus_etapas:
                return f"{pienso} secundario de otra etapa"
            if actual == ultima and es_medicado(pienso):
                return f"{pienso} medicado en la última etapa"
            # Todas las líneas de ese secundario juntas, como los kilos de una etapa.
            kilos_secundario[pienso] = kilos_secundario.get(pienso, 0) + kilos
            fila = etapas[actual]
            if kilos_secundario[pienso] > fila["Prevista"] - fila["Real"]:
                return f"{pienso} supera el pendiente"
    for e, kilos in kilos_etapa.items():
        for anterior in range(actual, e):
            fila = etapas[anterior]
            if fila["Real"] + kilos_etapa.get(anterior, 0) < minimo(fila):
                return f"no llega al mínimo de la etapa {anterior}"
        fila = etapas[e]
        if fila["Real"] + kilos > maximo(fila):
            return f"etapa {e} pasa del máximo"
    return None


def motivo_rechazo(cod, lineas):
    """None si el pedido es válido; si no, por qué (para el mensaje del fallo)."""
    if cod not in GRANJAS:
        return "granja inexistente"
    if not _farm(cod).get("Vigente"):
        return "granja no vigente"
    if not lotes_activos(cod):
        return "sin lote activo"
    capacidad = silos(cod)
    por_silo = {}
    for _, silo, kilos in lineas:
        if kilos <= 0:
            return "línea sin kilos"
        if str(silo) not in capacidad:
            return f"silo {silo} no existe"
        por_silo[str(silo)] = por_silo.get(str(silo), 0) + kilos
    for silo, kilos in por_silo.items():
        if kilos > capacidad[silo]:
            return f"silo {silo} pasa de su capacidad"
    total = sum(k for _, _, k in lineas)
    if not KILOS_MIN <= total <= KILOS_MAX:
        return "total fuera de 5000-27000"
    return motivo_programa(cod, lineas)


# --------------------------------------------------------------------------- casos

def silo_mayor(cod):
    return max(silos(cod).items(), key=lambda kv: kv[1])


def silo_menor(cod):
    return min(silos(cod).items(), key=lambda kv: kv[1])


def pienso_valido(cod):
    """Un pienso y silo que el oráculo acepta con 5000 kg, o None si la granja no admite ninguno."""
    for pienso in dict.fromkeys(p["Pienso"] for p in PIENSOS):
        for silo in silos(cod):
            if motivo_rechazo(cod, [(pienso, silo, KILOS_MIN)]) is None:
                return pienso, silo
    return None


def casos(cod):
    """[(descripcion, lineas)] para una granja."""
    salida = []
    silo_g, cap_g = silo_mayor(cod)
    # Cada pienso del catálogo, en cada silo, con 5000 kg.
    for pienso in dict.fromkeys(p["Pienso"] for p in PIENSOS):
        for silo in silos(cod):
            salida.append((f"{pienso} silo {silo} 5000", [(pienso, silo, KILOS_MIN)]))
    # Límites de etapa en ENGORDE: justo lo que cabe y un kilo más.
    if tipo(cod) == "ENGORDE":
        for e, r in etapas_engorde(cod).items():
            quedan = math.floor(maximo(r) - r["Real"])
            for kilos in (quedan, quedan + 1):
                if KILOS_MIN <= kilos <= min(KILOS_MAX, cap_g):
                    salida.append((f"{r['Pienso']} {kilos} (máximo etapa {e})", [(r["Pienso"], silo_g, kilos)]))
    valido = pienso_valido(cod)
    if valido:
        pienso, silo = valido
        cap = silos(cod)[silo]
        salida += [
            ("4999 kg", [(pienso, silo, KILOS_MIN - 1)]),
            ("silo que no existe", [(pienso, "99", KILOS_MIN)]),
            ("una línea a 0 kg", [(pienso, silo, KILOS_MIN), (pienso, silo_menor(cod)[0], 0)]),
            ("capacidad + 1 kg", [(pienso, silo, cap + 1)]),
            ("dos líneas al mismo silo que suman más que su capacidad",
             [(pienso, silo, cap // 2 + 1), (pienso, silo, cap // 2 + 1)]),
        ]
    return salida


def casos_dos_lineas(cod):
    """Reglas 2 y 6: dos piensos (o el mismo) en los dos silos mayores, en los dos órdenes.

    Es donde importa sumar los kilos del pedido a la etapa anterior para pasar de etapa.
    """
    if len(silos(cod)) < 2:
        return []
    (s1, _), (s2, _) = sorted(silos(cod).items(), key=lambda kv: -kv[1])[:2]
    if tipo(cod) == "MADRES":
        candidatos = sorted({r["Pienso"] for r in filas(cod)})
    else:
        candidatos = [r["Pienso"] for r in filas(cod)]
        candidatos += sorted({p["Pienso"] for p in PIENSOS if p.get("Etapa") is not None and not p.get("Principal")})
    salida = []
    for a in candidatos:
        for b in candidatos:
            for ka, kb in ((5000, 5000), (3000, 3000), (8000, 2000)):
                salida.append((f"{a} {ka} silo {s1} + {b} {kb} silo {s2}", [(a, s1, ka), (b, s2, kb)]))
    return salida


def lote_para(cod):
    activos = lotes_activos(cod)
    return activos[-1] if len(activos) > 1 else ""


# --------------------------------------------------------------------------- tests

class TodasLasGranjasTest(unittest.TestCase):
    maxDiff = None

    def comprobar(self, cod, descripcion, lineas):
        esperado = motivo_rechazo(cod, lineas)
        brain = BrainDatos()
        p = [pedido(cod, lineas, lote=lote_para(cod))]
        r = turno(brain, "pedido de prueba", "PP_CAPTURE", p)
        texto = f"{cod} {descripcion}: oráculo={esperado or 'válido'} | reloj: {r['reply']}"
        if esperado is None:
            self.assertEqual(estado(r), "PP_CONFIRM", texto)
            r2 = turno(brain, "sí", "PP_CREATE", r["agent_state"]["ModelParms"]["Pedido"], r["agent_state"])
            self.assertEqual(len(brain.creados), 1, f"{texto} | tras «sí»: {r2['reply']}")
            creado = brain.creados[0]
            self.assertEqual(creado["granja"], cod, texto)
            self.assertIn(creado["lote"], lotes_activos(cod), texto)
            pedidas = sorted((pi, str(si), k) for pi, si, k in lineas if k)
            hechas = sorted((l["pienso"], str(l["silo"]), l["kilos"]) for l in creado["lines"])
            self.assertEqual(hechas, pedidas, texto)
        else:
            self.assertNotEqual(estado(r), "PP_CONFIRM", texto)
            turno(brain, "sí", "PP_CREATE", r["agent_state"]["ModelParms"]["Pedido"], r["agent_state"])
            self.assertEqual(brain.creados, [], texto)

    def test_cada_granja_con_cada_pienso_silo_y_limite(self):
        total = 0
        for cod in GRANJAS:
            for descripcion, lineas in casos(cod):
                total += 1
                with self.subTest(granja=cod, caso=descripcion):
                    self.comprobar(cod, descripcion, lineas)
        self.assertGreater(total, 500)  # 12 granjas x 14 piensos x sus silos, más los límites

    def test_pedidos_de_dos_lineas(self):
        for cod in GRANJAS:
            if not (_farm(cod)["Vigente"] and lotes_activos(cod)):
                continue  # ya se rechazan antes de mirar las líneas
            for descripcion, lineas in casos_dos_lineas(cod):
                with self.subTest(granja=cod, caso=descripcion):
                    self.comprobar(cod, descripcion, lineas)


class MensajeDeGranjaCuadraConLaValidacionTest(unittest.TestCase):
    """Lo que dice el reloj de la granja (opcional 5) tiene que ser lo que luego deja pedir.

    Antes, la 0001 decía «pendiente 2900 kg» y aceptaba 5900 sin decir por qué ni que ya
    tocaba CC-31; y «caben» salía con coma flotante (un kilo menos con Desvio 40).
    """

    def test_caben_y_siguiente_etapa_en_cada_granja_de_engorde(self):
        from PedidoPienso import opcionales
        import re
        for cod in GRANJAS:
            if tipo(cod) != "ENGORDE":
                continue
            with self.subTest(granja=cod):
                texto = opcionales.mensaje_granja(_farm(cod), GRANJAS[cod]["programa"]["program"])
                e = etapa_en_curso(cod)
                fila = etapas_engorde(cod)[e]
                caben = math.floor(maximo(fila) - fila["Real"])
                m = re.search(r"caben (\d+)", texto)
                pendiente = fila["Prevista"] - fila["Real"]
                if caben != pendiente:
                    self.assertIsNotNone(m, texto)
                    self.assertEqual(int(m.group(1)), caben, texto)
                siguiente = etapas_engorde(cod).get(e + 1)
                dice_siguiente = "Ya puedes pedir" in texto
                if siguiente:
                    puede = fila["Real"] >= minimo(fila)
                    self.assertEqual(dice_siguiente, puede, texto)
                    if puede:
                        self.assertIn(siguiente["Pienso"], texto)
                else:
                    self.assertFalse(dice_siguiente, texto)

    def test_sin_coma_flotante(self):
        from PedidoPienso import opcionales
        programa = {"program_type": "ENGORDE", "rows": [
            {"Etapa": "1", "Pienso": "CC-31", "Prevista": 22000.0, "Real": 1.0, "Desvio": 40.0, "DesvioInf": 25.0},
        ]}
        texto = opcionales.mensaje_granja({"Nombre": "Prueba"}, programa)
        self.assertIn("caben 30799)", texto)  # 30800 - 1; con coma flotante salía 30798


class GranjaPorNumeroSueltoTest(unittest.TestCase):
    """Banco C2: el resultado no puede depender de cómo recorte la frase el LLM (regla 7)."""

    FRASE = "5000 kilos de CC-31 para 34.300 germans jakesa colomé cb número 2"

    def test_cualquier_recorte_del_llm_pregunta(self):
        for granja, silo in (("2", "34.300"), ("número 2", "34.300"), ("0002", "34.300"),
                             ("2", ""), (self.FRASE, "")):
            with self.subTest(granja=granja, silo=silo):
                brain = BrainDatos()
                r = turno(brain, self.FRASE, "PP_CAPTURE", [pedido(granja, [("CC-31", silo, 5000)])])
                self.assertIn("¿Qué granja", r["reply"])
                self.assertNotEqual(estado(r), "PP_CONFIRM")

    def test_contestar_la_granja_sigue(self):
        brain = BrainDatos()
        r = turno(brain, self.FRASE, "PP_CAPTURE", [pedido("2", [("CC-31", "34.300", 5000)])])
        p = [pedido("granja 2", [("CC-31", "34.300", 5000)])]
        r = turno(brain, "sí, la granja 2", "PP_CAPTURE", p, r["agent_state"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Pedido"][0]["Granja"], "0002", r["reply"])
        self.assertNotIn("¿Qué granja", r["reply"])

    def test_con_la_palabra_granja_no_pregunta(self):
        r = turno(BrainDatos(), "5000 kilos de CC-31 en el silo 1 de la granja 2", "PP_CAPTURE",
                  [pedido("2", [("CC-31", "1", 5000)])])
        self.assertNotIn("¿Qué granja", r["reply"])


class PreguntaPorUnaGranjaTest(unittest.TestCase):
    """Banco B6b: «¿Qué es el Robledal?» da la ficha de esa granja, diga lo que diga el LLM."""

    def test_ficha_con_cualquier_estado_del_llm(self):
        for frase, cod in (("¿Qué es el Robledal?", "0002"), ("¿Qué tal Los Olivos?", "0009"),
                           ("Háblame de Can Rovira", "0003")):
            for estado_llm in ("PP_WAITING_REQUEST", "PP_INFO_FARMS"):
                with self.subTest(frase=frase, llm=estado_llm):
                    r = turno(BrainDatos(), frase, estado_llm, [])
                    self.assertTrue(r["reply"].startswith(f"[INFO] {_farm(cod)['Nombre']}"), r["reply"])
                    self.assertFalse(r.get("delete_conversation"))

    def test_otras_preguntas_no_cambian(self):
        r = turno(BrainDatos(), "¿Qué granjas hay?", "PP_INFO_FARMS", [])
        self.assertIn("Granjas:", r["reply"])
        r = turno(BrainDatos(), "¿Qué silos tiene El Robledal?", "PP_INFO_SILOS",
                  [{"Granja": "El Robledal", "FechaPedido": "", "LoteGranja": "", "Observaciones": "", "Lineas": []}])
        self.assertIn("Silos de El Robledal", r["reply"])
        r = turno(BrainDatos(), "¿Qué es el silo 2?", "PP_WAITING_REQUEST", [])
        self.assertNotIn("El Robledal:", r["reply"])


class UltimaEtapaYGranjaInexistenteTest(unittest.TestCase):
    """Casos que la foto de Brain no trae con lote activo: se prueban con una copia retocada."""

    def setUp(self):
        self.original = copy.deepcopy(GRANJAS["0004"])
        # 0004 está en la etapa 4 (la última) pero sin lote activo: se activa uno solo aquí.
        GRANJAS["0004"]["lotes"]["lots"][-1]["Estado"] = True

    def tearDown(self):
        GRANJAS["0004"] = self.original

    def test_etapa_4_de_la_0004(self):
        self.assertEqual(etapa_en_curso("0004"), max(etapas_engorde("0004")))
        medicados = sorted({p["Pienso"] for p in PIENSOS if p.get("Medicado")})
        self.assertTrue(medicados)
        silo, _ = silo_mayor("0004")
        for pienso in medicados + [r["Pienso"] for r in filas("0004")]:
            lineas = [(pienso, silo, KILOS_MIN)]
            with self.subTest(pienso=pienso):
                if pienso in medicados:
                    self.assertIsNotNone(motivo_rechazo("0004", lineas))
                TodasLasGranjasTest.comprobar(self, "0004", f"{pienso} en la última etapa", lineas)

    def test_granja_que_no_existe(self):
        brain = BrainDatos()
        r = turno(brain, "5000 de CC-21 al silo 1 de la granja 13", "PP_CAPTURE",
                  [pedido("0013", [("CC-21", "1", 5000)])])
        self.assertNotEqual(estado(r), "PP_CONFIRM", r["reply"])
        turno(brain, "sí", "PP_CREATE", r["agent_state"]["ModelParms"]["Pedido"], r["agent_state"])
        self.assertEqual(brain.creados, [])


class LotesTest(unittest.TestCase):
    """Regla 4 en las granjas reales: ninguno -> rechazar; varios -> preguntar sin elegir."""

    def test_varios_lotes_pregunta_cual(self):
        for cod in GRANJAS:
            activos = lotes_activos(cod)
            if len(activos) < 2 or not _farm(cod).get("Vigente"):
                continue
            pienso, silo = pienso_valido(cod)
            with self.subTest(granja=cod):
                brain = BrainDatos()
                r = turno(brain, "pedido", "PP_CAPTURE", [pedido(cod, [(pienso, silo, KILOS_MIN)])])
                self.assertNotEqual(estado(r), "PP_CONFIRM", r["reply"])
                for lote in activos:
                    self.assertIn(lote, r["reply"])
                turno(brain, "sí", "PP_CREATE", r["agent_state"]["ModelParms"]["Pedido"], r["agent_state"])
                self.assertEqual(brain.creados, [])

    def test_hay_granjas_de_cada_caso(self):
        """Si Brain cambia y desaparece un caso, el banco deja de probarlo: que se note."""
        vigentes = [c for c in GRANJAS if _farm(c)["Vigente"]]
        self.assertTrue([c for c in GRANJAS if not _farm(c)["Vigente"]])
        self.assertTrue([c for c in vigentes if not lotes_activos(c)])
        self.assertTrue([c for c in vigentes if len(lotes_activos(c)) > 1])
        self.assertTrue([c for c in vigentes if tipo(c) == "MADRES"])
        self.assertTrue([c for c in vigentes if tipo(c) == "ENGORDE" and lotes_activos(c)])


if __name__ == "__main__":
    unittest.main()
