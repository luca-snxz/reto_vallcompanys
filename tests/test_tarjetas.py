"""Tarjetas del reloj y textos de la investigación UX (Héctor, 2026-11-28).

- `reply` empieza por [INFO], [ELIGE], [CONFIRMA], [OK] o [ERROR] según el momento.
- `voice_reply` nunca lleva la etiqueta (el reloj la leería en voz alta).
- La etiqueta no se guarda en el estado (el LLM no la ve).
- Catalán: «d'acord» confirma y «sortir» sale.
- «¿Qué llevo?» repite el resumen sin cambiar nada.
"""

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PedidoPienso import tarjetas  # noqa: E402
from test_auditoria_pienso import BrainTodas, parms, pedido, turno  # noqa: E402
import test_recordatorios as rec  # noqa: E402


def etiqueta(r):
    return tarjetas.de_texto(r["reply"])


class ModuloTarjetasTest(unittest.TestCase):
    def test_poner_y_quitar(self):
        self.assertEqual(tarjetas.poner("Hola", tarjetas.OK), "[OK] Hola")
        self.assertEqual(tarjetas.poner("[INFO] Hola", tarjetas.OK), "[OK] Hola")  # no se duplica
        self.assertEqual(tarjetas.poner("Hola", None), "Hola")
        self.assertEqual(tarjetas.poner("", tarjetas.OK), "")
        self.assertEqual(tarjetas.quitar("[confirma]  Resumen"), "Resumen")
        self.assertEqual(tarjetas.quitar("[OTRA] x"), "[OTRA] x")  # solo las conocidas


class PedidoPiensoTarjetasTest(unittest.TestCase):
    def resumen(self, brain):
        return turno(brain, "5000 de CC-31 en el silo 1 de la granja 1", "PP_CAPTURE",
                     [pedido("granja 1", ("CC-31", [(5000, "1")]))])

    def test_flujo_completo(self):
        brain = BrainTodas()
        r = turno(brain, "pienso para la granja 1", "PP_CAPTURE",
                  [{"Granja": "granja 1", "FechaPedido": "", "LoteGranja": "", "Lineas": [],
                    "Observaciones": ""}])
        self.assertEqual(etiqueta(r), tarjetas.INFO, r["reply"])  # qué toca
        r = self.resumen(brain)
        self.assertEqual(etiqueta(r), tarjetas.CONFIRMA, r["reply"])
        r2 = turno(brain, "sí", "PP_CREATE", parms(r)["Pedido"], previo=r["agent_state"])
        self.assertEqual(etiqueta(r2), tarjetas.OK, r2["reply"])
        for x in (r, r2):
            self.assertIsNone(etiqueta({"reply": x["voice_reply"]}), x["voice_reply"])
            self.assertNotIn("[", x["agent_state"]["Message_text"])

    def test_error_de_capacidad(self):
        brain = BrainTodas()
        r = turno(brain, "90000 al silo 1", "PP_CAPTURE",
                  [pedido("granja 1", ("CC-31", [(26000, "1")]))])
        self.assertEqual(etiqueta(r), tarjetas.ERROR, r["reply"])
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")

    def test_granja_desconocida_es_error(self):
        r = turno(BrainTodas(), "granja patata", "PP_CAPTURE",
                  [pedido("granja patatera", ("CC-31", [(5000, "1")]))])
        self.assertEqual(etiqueta(r), tarjetas.ERROR, r["reply"])

    def test_salir_es_ok_y_cierra(self):
        r = turno(BrainTodas(), "salir", "PP_EXIT", [])
        self.assertEqual(etiqueta(r), tarjetas.OK)
        self.assertTrue(r["delete_conversation"])

    def test_catalan_dacord_confirma(self):
        brain = BrainTodas()
        r = self.resumen(brain)
        # El LLM no lo entiende y propone seguir capturando: el código sí lo entiende.
        r2 = turno(brain, "d'acord", "PP_CAPTURE", parms(r)["Pedido"], previo=r["agent_state"])
        self.assertEqual(len(brain.creados), 1, r2["reply"])

    def test_catalan_sortir_sale(self):
        r = turno(BrainTodas(), "sortir", "PP_CAPTURE", [])
        self.assertTrue(r["delete_conversation"])

    def test_que_llevo_repite_el_resumen(self):
        brain = BrainTodas()
        r = self.resumen(brain)
        r2 = turno(brain, "¿qué llevo?", "PP_CAPTURE", parms(r)["Pedido"], previo=r["agent_state"])
        self.assertEqual(parms(r2)["Estado"], "PP_CONFIRM")
        self.assertEqual(etiqueta(r2), tarjetas.CONFIRMA)
        self.assertEqual(tarjetas.quitar(r2["reply"]), tarjetas.quitar(r["reply"]))
        self.assertEqual(brain.creados, [])


class LotesPorFechaTest(unittest.TestCase):
    """Varios lotes activos: se enseñan con su fecha de entrada y se elige igual que antes."""

    def preguntar(self, brain):
        p = pedido("granja 2", ("CC-31", [(8000, "2")]))
        p["FechaPedido"] = ""
        return turno(brain, "ocho mil al silo dos de El Robledal", "PP_CAPTURE", [p])

    def test_pregunta_con_fechas(self):
        r = self.preguntar(BrainTodas())
        self.assertEqual(etiqueta(r), tarjetas.ELIGE)
        self.assertIn("02 (entró 12/09/2025) o 03 (entró 18/06/2026)", r["reply"])
        self.assertIn("de septiembre", r["voice_reply"])
        self.assertIn("entró 18/06/2026", parms(r)["Pendiente"]["candidatos"][1]["texto"])

    def test_elegir_por_codigo_y_por_ordinal(self):
        for dice, lote in (("el 03", "03"), ("el segundo", "03"), ("el 2", "02")):
            brain = BrainTodas()
            r = self.preguntar(brain)
            p = parms(r)["Pedido"]
            p[0]["LoteGranja"] = dice
            r = turno(brain, dice, "PP_CAPTURE", p, previo=r["agent_state"])
            self.assertEqual(parms(r)["Pedido"][0]["LoteGranja"], lote, (dice, r["reply"]))
            self.assertEqual(etiqueta(r), tarjetas.CONFIRMA)


class RecordatoriosTarjetasTest(unittest.TestCase):
    def test_resumen_confirma_con_dia_de_la_semana(self):
        r, _ = rec.turno("recuérdame regar mañana a las 10 de la mañana",
                         rec.llm(texto="regar", fecha="29-11-2026", hora="10:00"))
        self.assertEqual(etiqueta(r), tarjetas.CONFIRMA, r["reply"])
        self.assertIn("dom 29/11/2026", r["reply"])  # el 29-11-2026 es domingo
        self.assertIn("domingo", r["voice_reply"])
        self.assertIsNone(etiqueta({"reply": r["voice_reply"]}))

    def test_creado_es_ok(self):
        r, b = rec.turno("recuérdame regar mañana a las 10 de la mañana",
                         rec.llm(texto="regar", fecha="29-11-2026", hora="10:00"))
        r2, _ = rec.turno("sí", rec.llm(estado="REM_CREATE", texto="regar", fecha="29-11-2026",
                                         hora="10:00"), estado_previo=r["agent_state"], brain=b)
        self.assertEqual(etiqueta(r2), tarjetas.OK, r2["reply"])

    def test_pregunta_sin_tarjeta(self):
        # Sin tarjeta propia: [SIGO] (docs/decisiones/2026-11-29-respuestas-siempre-con-etiqueta.md).
        r, _ = rec.turno("recuérdame regar mañana", rec.llm(texto="regar", fecha="29-11-2026"))
        self.assertEqual(etiqueta(r), tarjetas.SIGO)

    def test_catalan_dacord_confirma(self):
        r, b = rec.turno("recuérdame regar mañana a las 10 de la mañana",
                         rec.llm(texto="regar", fecha="29-11-2026", hora="10:00"))
        rec.turno("d'acord", rec.llm(texto="regar", fecha="29-11-2026", hora="10:00"),
                  estado_previo=r["agent_state"], brain=b)
        self.assertEqual(len(b.creados), 1)


if __name__ == "__main__":
    unittest.main()
