"""Tras crear un pedido o un recordatorio, la conversación sigue abierta.

Decisión: docs/decisiones/2026-11-29-no-cerrar-tras-crear.md. Si se cerrara, Brain volvería a
elegir agente con la frase siguiente y las consultas sueltas se las queda él (F2-09). Lo que
no puede pasar nunca: que un «sí» de después vuelva a crear lo mismo sin que se vea.

    python -X utf8 -m unittest tests.test_no_cerrar_tras_crear -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_f2_10_base_de_datos as td  # noqa: E402
import test_recordatorios as tr  # noqa: E402

PEDIDO = td.pedido("granja 1", [("CC-21", "1", 5000)])
FRASE = "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1"


def parms(r):
    return r["agent_state"]["ModelParms"]


class PiensoTest(unittest.TestCase):
    def crear(self):
        brain = td.BrainDatos()
        r = td.turno(brain, FRASE, "PP_CONFIRM", [PEDIDO])
        self.assertEqual(td.estado(r), "PP_CONFIRM", r["reply"])
        r = td.turno(brain, "Sí", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(len(brain.creados), 1, r["reply"])
        return brain, r

    def test_sigue_abierta_y_vacia(self):
        _, r = self.crear()
        self.assertFalse(r["delete_conversation"])
        self.assertTrue(r["reply"].startswith("[OK] Pedido 501 creado."), r["reply"])
        self.assertIn("¿Algo más? Di salir para terminar.", r["reply"])
        self.assertEqual(td.estado(r), "PP_WAITING_REQUEST")
        self.assertEqual(parms(r)["Pedido"], [])
        self.assertEqual(parms(r)["UltimoCreado"]["Ids"], ["501"])

    def test_otro_si_no_vuelve_a_crear(self):
        # El LLM, con la conversación de Brain, puede volver a proponer crear el mismo pedido.
        brain, r = self.crear()
        for estado_llm in ("PP_CREATE", "PP_CONFIRM", "PP_WAITING_REQUEST"):
            with self.subTest(llm=estado_llm):
                r2 = td.turno(brain, "Sí", estado_llm, [PEDIDO], r["agent_state"])
                self.assertEqual(len(brain.creados), 1, r2["reply"])

    def test_el_mismo_otra_vez_avisa_antes_del_si(self):
        brain, r = self.crear()
        r = td.turno(brain, FRASE, "PP_CONFIRM", [PEDIDO], r["agent_state"])
        self.assertEqual(td.estado(r), "PP_CONFIRM")
        self.assertIn("Ojo: es igual que el pedido 501, que ya está creado.", r["reply"])
        self.assertEqual(len(brain.creados), 1)
        # Si después de verlo dice «sí», se crea: lo ha confirmado sabiéndolo.
        r = td.turno(brain, "Sí", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(len(brain.creados), 2)

    def test_otro_pedido_distinto_no_avisa(self):
        brain, r = self.crear()
        otro = td.pedido("granja 1", [("CC-21", "1", 6000)])
        r = td.turno(brain, "Ahora 6000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM",
                     [otro], r["agent_state"])
        self.assertNotIn("Ojo", r["reply"])

    def test_salir_cierra_y_dice_lo_creado(self):
        brain, r = self.crear()
        r = td.turno(brain, "Salir", "PP_EXIT", [], r["agent_state"])
        self.assertTrue(r["delete_conversation"])
        self.assertIn("El pedido 501 está creado", r["reply"])
        self.assertNotIn("No se ha pedido nada", r["reply"])

    def test_salir_con_otro_a_medias(self):
        brain, r = self.crear()
        r = td.turno(brain, "Ahora 6000 de CC-21", "PP_CAPTURE",
                     [td.pedido("", [("CC-21", "", 6000)])], r["agent_state"])
        r = td.turno(brain, "Salir", "PP_EXIT", [], r["agent_state"])
        self.assertTrue(r["delete_conversation"])
        self.assertIn("el pedido 501 sí está creado", r["reply"])
        self.assertEqual(len(brain.creados), 1)

    def test_una_consulta_despues_la_contesta_este_agente(self):
        brain, r = self.crear()
        r = td.turno(brain, "¿Qué es el Robledal?", "PP_WAITING_REQUEST", [], r["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertIn("Robledal", r["reply"])
        self.assertEqual(len(brain.creados), 1)


class RecordatoriosTest(unittest.TestCase):
    def crear(self):
        brain = tr.FakeBrain()
        respuesta = tr.llm("REM_CONFIRM", "Reunión", "20-08-2027", "15:00")
        r, _ = tr.turno("recuérdame reunión el 20-08-2027 a las 15:00", respuesta, None, brain)
        r, _ = tr.turno("sí", tr.llm("REM_CREATE", "Reunión", "20-08-2027", "15:00"), r["agent_state"], brain)
        self.assertEqual(len(brain.creados), 1, r["reply"])
        return brain, r

    def test_sigue_abierta_y_vacia(self):
        _, r = self.crear()
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Algo más? Di salir para terminar.", r["reply"])
        self.assertEqual(tr.estado(r), "REM_WAITING_REQUEST")
        self.assertEqual(parms(r)["Reminder"]["Texto"], "")

    def test_otro_si_no_vuelve_a_crear(self):
        brain, r = self.crear()
        for estado_llm in ("REM_CREATE", "REM_CONFIRM"):
            with self.subTest(llm=estado_llm):
                r2, _ = tr.turno("sí", tr.llm(estado_llm, "Reunión", "20-08-2027", "15:00"),
                                 r["agent_state"], brain)
                self.assertEqual(len(brain.creados), 1, r2["reply"])

    def test_el_mismo_otra_vez_avisa(self):
        brain, r = self.crear()
        r, _ = tr.turno("recuérdame reunión el 20-08-2027 a las 15:00",
                        tr.llm("REM_CONFIRM", "Reunión", "20-08-2027", "15:00"), r["agent_state"], brain)
        self.assertIn("Ojo: es igual que el #42, que ya está creado.", r["reply"])
        self.assertEqual(len(brain.creados), 1)

    def test_salir_cierra(self):
        brain, r = self.crear()
        r, _ = tr.turno("salir", tr.llm("REM_EXIT"), r["agent_state"], brain)
        self.assertTrue(r["delete_conversation"])
        self.assertEqual(len(brain.creados), 1)


if __name__ == "__main__":
    unittest.main()
