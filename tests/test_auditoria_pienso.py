"""Bugs de PedidoPienso encontrados en la auditoría (Héctor, 2026-11-28).

Cada test falla con el código de antes del arreglo. Brain falso con TODAS las granjas
reales de docs/datos/ (algunos casos cambian de granja a mitad de conversación).
"""

import copy
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PedidoPienso import matching, opcionales, validaciones  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent, _parse_kilos  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
FARMS = json.loads((DATOS / "granjas.json").read_text(encoding="utf-8"))["farms"]
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]


def datos_granja(codigo):
    return json.loads((DATOS / "granjas" / f"{codigo}.json").read_text(encoding="utf-8"))


class BrainTodas(dict):
    def __init__(self):
        super().__init__()
        self.creados = []
        self.update({
            "get_farms": lambda vigente_only=True: {
                "farms": [f for f in FARMS if f["Vigente"] or not vigente_only]},
            "get_farm": lambda c: {"farm": datos_granja(c)["farm"]},
            "get_farm_lots": lambda c: datos_granja(c)["lotes"],
            "get_farm_silos": lambda c: datos_granja(c)["silos"],
            "get_farm_program": lambda c: datos_granja(c)["programa"],
            "get_piensos": lambda: {"piensos": PIENSOS},
            "create_pedido": self._create,
        })

    def _create(self, granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
        self.creados.append({"granja": granja, "lote": lote_granja, "lines": lines})
        return {"pedido": {"pedido_id": 100 + len(self.creados),
                           "kilos_totales": sum(l["kilos"] for l in lines)}}


def pedido(granja, *lineas, lote=""):
    return {"Granja": granja, "FechaPedido": "20261201", "LoteGranja": lote, "Observaciones": "",
            "Lineas": [{"Pienso": p, "LineasPienso": [{"Kilos": str(k), "Silo": s} for k, s in rep]}
                       for p, rep in lineas]}


def turno(brain, texto, estado_llm, pedidos_llm, previo=None):
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    agente.set_llm_response({
        "ModelName": "PedidoPienso",
        "ModelParms": {"Pedido": copy.deepcopy(pedidos_llm), "Estado": estado_llm, "Validado": "No"},
        "Message_text": "", "Message_voice": "",
    })
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


def parms(r):
    return r["agent_state"]["ModelParms"]


def pedido_de(r):
    return parms(r)["Pedido"][0]


class LoteAlCambiarDeGranjaTest(unittest.TestCase):
    """Bug 1 (regla 4): el lote de la granja anterior no se arrastra."""

    def resumen_granja_1(self, brain):
        r = turno(brain, "5000 de CC-31 en el silo 1 de la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", ("CC-31", [(5000, "1")]))])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "03")
        return r

    def test_granja_con_varios_lotes_pregunta_aunque_viniera_un_lote(self):
        brain = BrainTodas()
        r = self.resumen_granja_1(brain)
        p = copy.deepcopy(parms(r)["Pedido"])
        p[0]["Granja"] = "granja 2"  # 0002: lotes 02 y 03 activos; el LLM copia el 03
        p[0]["Lineas"][0]["LineasPienso"][0]["Silo"] = "2"
        r = turno(brain, "no, para la granja 2 al silo 2", "PP_CAPTURE", p, r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")
        self.assertIn("02 (entró 12/09/2025) o 03 (entró 18/06/2026)", r["reply"])
        r = turno(brain, "si", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(brain.creados, [])

    def test_granja_con_un_lote_no_da_error_falso(self):
        brain = BrainTodas()
        r = self.resumen_granja_1(brain)
        p = [pedido("granja 3", ("CM-20", [(6000, "1")]), lote="03")]  # 0003: solo el 04
        r = turno(brain, "no, para la granja 3 con 6000 de CM-20 al silo 1", "PP_CAPTURE", p, r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "04")

    def test_lote_dicho_en_el_mismo_mensaje_se_respeta(self):
        brain = BrainTodas()
        r = self.resumen_granja_1(brain)
        p = copy.deepcopy(parms(r)["Pedido"])
        p[0]["Granja"] = "granja 2"
        p[0]["LoteGranja"] = "03"
        p[0]["Lineas"][0]["LineasPienso"][0]["Silo"] = "2"
        r = turno(brain, "para la granja 2 lote 3 al silo 2", "PP_CAPTURE", p, r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "03")

    def test_lotes_ofrecidos_de_otra_granja_no_se_aplican(self):
        brain = BrainTodas()
        r = turno(brain, "5000 de CC-31 en el silo 2 de la granja 2", "PP_CAPTURE",
                  [pedido("granja 2", ("CC-31", [(5000, "2")]))])
        self.assertEqual(parms(r)["Pendiente"]["granja"], "0002")
        # «la granja 3» contiene un 3, que casaría con el lote 03 ofrecido para la 0002.
        p = [pedido("granja 3", ("CM-20", [(6000, "1")]))]
        r = turno(brain, "mejor la granja 3, 6000 de CM-20 al silo 1", "PP_CAPTURE", p, r["agent_state"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "04", r["reply"])


class ConsultaNoCambiaElPedidoTest(unittest.TestCase):
    """Bug 2: preguntar por otra granja no cambia la granja del pedido en curso."""

    def test_silos_de_otra_granja(self):
        brain = BrainTodas()
        r = turno(brain, "5000 de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", ("CC-21", [(5000, "1")]))])
        p = copy.deepcopy(parms(r)["Pedido"])
        p[0]["Granja"] = "granja 9"
        r = turno(brain, "que silos tiene la granja 9", "PP_INFO_SILOS", p, r["agent_state"])
        self.assertIn("Los Olivos", r["reply"])
        self.assertEqual(pedido_de(r)["Granja"], "0001")
        self.assertEqual(pedido_de(r)["LoteGranja"], "03")

    def test_el_llm_no_pone_la_granja_consultada(self):
        # Con el LLM real: deja el pedido como estaba (0001) y propone PP_INFO_SILOS.
        brain = BrainTodas()
        r = turno(brain, "5000 de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", ("CC-21", [(5000, "1")]))])
        r = turno(brain, "que silos tiene la granja 9", "PP_INFO_SILOS", parms(r)["Pedido"], r["agent_state"])
        self.assertIn("Los Olivos", r["reply"])
        self.assertEqual(pedido_de(r)["Granja"], "0001")

    def test_consulta_sin_granja_usa_la_del_pedido(self):
        brain = BrainTodas()
        r = turno(brain, "5000 de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", ("CC-21", [(5000, "1")]))])
        r = turno(brain, "que silos tiene", "PP_INFO_SILOS", [], r["agent_state"])
        self.assertIn("Los Almendros", r["reply"])
        self.assertEqual(pedido_de(r)["Granja"], "0001")

    def test_sin_pedido_en_curso_la_granja_consultada_se_queda(self):
        brain = BrainTodas()
        r = turno(brain, "que silos tiene la granja 9", "PP_INFO_SILOS", [pedido("granja 9")])
        self.assertEqual(pedido_de(r)["Granja"], "0009")

    def test_numero_de_silo_no_cambia_la_granja(self):
        # Con el LLM real (28/11): el «2» llegaba como granja y enseñaba los silos de la 0002.
        brain = BrainTodas()
        r = turno(brain, "que silos tiene la granja 9", "PP_INFO_SILOS", [pedido("granja 9")])
        r = turno(brain, "y cuanto cabe en el 2", "PP_INFO_SILOS", [pedido("2")], r["agent_state"])
        self.assertIn("El silo 2 de Los Olivos admite", r["reply"])
        self.assertNotIn("El Robledal", r["reply"])
        self.assertEqual(pedido_de(r)["Granja"], "0009")

    def test_la_otra_granja_si_cambia(self):
        brain = BrainTodas()
        r = turno(brain, "que silos tiene la granja 9", "PP_INFO_SILOS", [pedido("granja 9")])
        r = turno(brain, "y la 2", "PP_INFO_SILOS", [pedido("2")], r["agent_state"])
        self.assertIn("El Robledal", r["reply"])


class KilosTest(unittest.TestCase):
    """Bug 3: el punto y la coma decimales ya no multiplican por 10."""

    def test_decimales(self):
        self.assertEqual(_parse_kilos("6000.0"), 6000)
        self.assertEqual(_parse_kilos("5000,0"), 5000)
        self.assertIsNone(_parse_kilos("6,5"))
        self.assertIsNone(_parse_kilos("12.5"))

    def test_lo_de_siempre(self):
        for texto, kilos in (("6000", 6000), ("6.000", 6000), ("12.000 kg", 12000), ("6 mil", 6000),
                             ("seis mil", 6000), ("0,5 mil", 500), ("2,25 mil kilos", 2250),
                             ("5000kg", 5000), ("5000 kilos", 5000), ("mil", 1000), (7000, 7000)):
            self.assertEqual(_parse_kilos(texto), kilos, texto)
        self.assertEqual(_parse_kilos("-5000"), -5000)  # lo rechaza el agente (> 0)
        self.assertIsNone(_parse_kilos("mucho"))

    def test_en_el_agente(self):
        # CC-31 en la 0001 admite hasta 30800 kg y el silo 1 es de 12000: antes «1200.0» eran
        # 12000 kg y salía un resumen válido de 10 veces lo pedido. Ahora son 1200 (< 5000).
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("granja 1", ("CC-31", [("1200.0", "1")]))])
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE", r["reply"])
        self.assertIn("Total 1200 kg", r["reply"])


class NoNoEsSalirTest(unittest.TestCase):
    """Bug 4: un «no» al resumen no cierra aunque el LLM proponga PP_EXIT."""

    def resumen(self, brain):
        return turno(brain, "5000 de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                     [pedido("granja 1", ("CC-21", [(5000, "1")]))])

    def test_no_suelto(self):
        brain = BrainTodas()
        r = self.resumen(brain)
        r = turno(brain, "no", "PP_EXIT", parms(r)["Pedido"], r["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")
        self.assertEqual(pedido_de(r)["Granja"], "0001")

    def test_no_y_el_llm_vacia_el_pedido(self):
        brain = BrainTodas()
        r = self.resumen(brain)
        r = turno(brain, "no", "PP_EXIT", [], r["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(pedido_de(r)["Granja"], "0001")

    def test_no_dejalo_si_sale(self):
        for frase in ("no, déjalo", "no, cancela", "no quiero nada", "salir"):
            brain = BrainTodas()
            r = self.resumen(brain)
            r = turno(brain, frase, "PP_EXIT", parms(r)["Pedido"], r["agent_state"])
            self.assertTrue(r["delete_conversation"], frase)

    def test_salida_sin_no_se_respeta(self):
        brain = BrainTodas()
        r = self.resumen(brain)
        r = turno(brain, "ya está, gracias", "PP_EXIT", parms(r)["Pedido"], r["agent_state"])
        self.assertTrue(r["delete_conversation"])


class OrdinalesEntreCandidatosTest(unittest.TestCase):
    """Bug 7: «el segundo» / «la primera» eligen entre las opciones ofrecidas."""

    def test_indice_ordinal(self):
        self.assertEqual(matching.indice_ordinal("la segunda", 2), 1)
        self.assertEqual(matching.indice_ordinal("el primero", 3), 0)
        self.assertEqual(matching.indice_ordinal("la última", 3), 2)
        self.assertIsNone(matching.indice_ordinal("la tercera", 2))
        self.assertIsNone(matching.indice_ordinal("la 2", 2))

    def test_granja(self):
        brain = BrainTodas()
        r = turno(brain, "granja can", "PP_CAPTURE", [pedido("can")])  # Can Rovira o Can Ferrer
        self.assertEqual(parms(r)["Pendiente"]["campo"], "Granja")
        cands = [c["valor"] for c in parms(r)["Pendiente"]["candidatos"]]
        self.assertEqual(cands, ["0003", "0008"])
        r2 = turno(brain, "el segundo", "PP_CAPTURE", [pedido("el segundo")], r["agent_state"])
        self.assertEqual(pedido_de(r2)["Granja"], "0008", r2["reply"])  # antes: 0002
        r3 = turno(brain, "la primera", "PP_CAPTURE", [pedido("can")], r["agent_state"])
        self.assertEqual(pedido_de(r3)["Granja"], "0003", r3["reply"])

    def test_pienso(self):
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("granja 1", ("acabado", [(5000, "1")]))])
        self.assertEqual([c["valor"] for c in parms(r)["Pendiente"]["candidatos"]], ["CC-41", "CC-42"])
        r = turno(brain, "el primero", "PP_CAPTURE",
                  [pedido("0001", ("el primero", [(5000, "1")]))], r["agent_state"])
        self.assertEqual(pedido_de(r)["Lineas"][0]["Pienso"], "CC-41", r["reply"])  # antes: CL-01

    def test_por_nombre_entre_los_candidatos(self):
        brain = BrainTodas()
        r = turno(brain, "granja can", "PP_CAPTURE", [pedido("can")])
        r = turno(brain, "la de Ferrer", "PP_CAPTURE", [pedido("ferrer")], r["agent_state"])
        self.assertEqual(pedido_de(r)["Granja"], "0008")

    def test_lote(self):
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("granja 2", ("CC-31", [(5000, "2")]))])
        r = turno(brain, "la segunda", "PP_CAPTURE", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "03", r["reply"])


class LoteSinCeroTest(unittest.TestCase):
    """Bug 8: «3» es el lote «03»."""

    def test_validar_lote(self):
        lots = datos_granja("0002")["lotes"]["lots"]
        self.assertEqual(validaciones.validar_lote("3", lots), ("03", [], None, []))
        lote, errores, _, _ = validaciones.validar_lote("1", lots)  # el 01 no está activo
        self.assertEqual(lote, "")
        self.assertTrue(errores)

    def test_en_el_agente(self):
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("granja 1", ("CC-21", [(5000, "1")]), lote="3")])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertEqual(pedido_de(r)["LoteGranja"], "03")


class VariosPedidosTest(unittest.TestCase):
    """Bug 13: si el LLM parte el pedido en dos y el primero no tiene granja, no se pierde."""

    def test_se_junta_en_el_que_tiene_granja(self):
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("", ("CC-21", [(3000, "1")])),
                                               pedido("granja 1", ("CC-21", [(2000, "2")]))])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        p = pedido_de(r)
        self.assertEqual(p["Granja"], "0001")
        self.assertEqual(len(p["Lineas"]), 1)  # el mismo pienso, en una sola línea
        self.assertEqual(sorted(lp["Silo"] for lp in p["Lineas"][0]["LineasPienso"]), ["1", "2"])

    def test_misma_granja_dicha_distinto(self):
        brain = BrainTodas()
        r = turno(brain, "...", "PP_CAPTURE", [pedido("granja 1", ("CC-21", [(3000, "1")])),
                                               pedido("0001", ("CC-21", [(2000, "2")]))])
        self.assertNotIn("una sola granja", r["reply"])


class SiloAntesQueKilosTest(unittest.TestCase):
    """Luca en el reloj: «silo 7» en la 0002 (2 silos) se rechaza ya, sin pedir antes los kilos."""

    def test(self):
        brain = BrainTodas()
        r = turno(brain, "CC-31 en el silo 7 de la granja 2", "PP_CAPTURE",
                  [pedido("granja 2", ("CC-31", [("", "7")]), lote="03")])
        self.assertIn('silo "7"', r["reply"])


class ConsultaPiensosTest(unittest.TestCase):
    """Luca en el reloj (opcional 1): «¿Qué piensos hay?» enseña los piensos."""

    def test_con_granja_engorde(self):
        brain = BrainTodas()
        r = turno(brain, "granja 1", "PP_CAPTURE", [pedido("granja 1")])
        # El LLM no tiene estado para esto y propone captura: el código lo reconoce.
        r = turno(brain, "¿Qué piensos hay disponibles?", "PP_CAPTURE", [pedido("0001")], r["agent_state"])
        self.assertIn("etapa 2: CC-21", r["reply"])
        self.assertIn("CC-31", r["reply"])  # principal de la siguiente etapa
        self.assertEqual(pedido_de(r)["Granja"], "0001")
        self.assertEqual(brain.creados, [])

    def test_madres(self):
        brain = BrainTodas()
        r = turno(brain, "qué piensos puedo pedir en la granja 3", "PP_INFO_PIENSOS", [pedido("granja 3")])
        self.assertIn("CM-20 silo 1", r["reply"])

    def test_sin_granja(self):
        brain = BrainTodas()
        r = turno(brain, "qué piensos hay", "PP_INFO_PIENSOS", [])
        self.assertIn("CM-40", r["reply"])
        self.assertEqual(parms(r)["Estado"], "PP_WAITING_REQUEST")

    def test_ultima_etapa_sin_medicados(self):
        farm = datos_granja("0004")["farm"]  # 0004 va por la etapa 4 (la última)
        texto = opcionales.piensos_de_granja(farm, datos_granja("0004")["programa"]["program"], PIENSOS)
        self.assertIn("etapa 4: CC-41", texto)
        self.assertIn("CC-42", texto)
        self.assertNotIn("CL-03", texto)


if __name__ == "__main__":
    unittest.main()
