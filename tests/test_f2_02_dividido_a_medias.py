"""F2-02 (issue #43): pedido dividido que se queda a medias (el 31 se crea, el 2.º falla).

- Al salir o cambiar de agente se dice qué pedido ya existe (antes: «No se ha pedido nada»).
- No se deja corregir: los trozos cambiarían y se volvería a crear lo que ya está. Se vuelve
  al resumen de antes; «sí» crea solo lo que falta.
Brain falso, sin red (FakeBrain de test_dividir).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402  (módulo, no clases: así sus tests no se ejecutan dos veces)

# 28000 kg: también se divide, pero en trozos distintos (2 de 14000) que los del 30000.
PEDIDO_28000 = td.pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (7000, "3")]))


def parms(r):
    return r["agent_state"]["ModelParms"]


class DivididoAMediasTest(unittest.TestCase):
    turno = td.AgenteDividirTest.turno
    resumen = td.AgenteDividirTest.resumen
    confirmar = td.AgenteDividirTest.confirmar
    PEDIDO_30000 = td.AgenteDividirTest.PEDIDO_30000

    def a_medias(self):
        """El caso del issue: FakeBrain(granja("0001"), fallos={2}) → «sí» → se crea el 31."""
        brain = td.FakeBrain(td.granja("0001"), fallos={2})
        r = self.confirmar(brain, self.resumen(brain))
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM")
        return brain, r

    # --- salir -------------------------------------------------------------------------

    def test_salir_dice_que_el_31_ya_esta_creado(self):
        for frase, estado_llm in (("salir", "PP_EXIT"), ("Salud.", "PP_WAITING_REQUEST"),
                                  ("cancela el pedido", "PP_CAPTURE")):
            with self.subTest(frase=frase):
                brain, r = self.a_medias()
                r = self.turno(brain, frase, estado_llm, self.PEDIDO_30000, r["agent_state"])
                self.assertEqual(r["reply"], "[INFO] Salgo. Ojo: el pedido 31 ya está creado; el resto no.")
                self.assertNotIn("No se ha pedido nada", r["reply"])
                self.assertTrue(r["delete_conversation"])
                self.assertEqual(len(brain.creados), 1)

    def test_salir_sin_nada_creado_no_cambia(self):
        brain = td.FakeBrain(td.granja("0001"))
        r = self.resumen(brain)
        r = self.turno(brain, "salir", "PP_EXIT", self.PEDIDO_30000, r["agent_state"])
        self.assertIn("Pedido cancelado. No se ha pedido nada.", r["reply"])

    # --- cambiar de agente ---------------------------------------------------------------

    def test_cambiar_de_agente_tambien_lo_dice(self):
        brain, r = self.a_medias()
        r = self.turno(brain, "pon una alarma para las 8", "PP_CAPTURE", None, r["agent_state"])
        self.assertIn("¿Lo dejo", r["reply"])
        self.assertFalse(r["delete_conversation"])
        r = self.turno(brain, "sí", "PP_CREATE", self.PEDIDO_30000, r["agent_state"])
        self.assertIn("Ojo: el pedido 31 ya está creado; el resto no.", r["reply"])
        self.assertIn("recordatorio", r["reply"])
        self.assertTrue(r["delete_conversation"])
        self.assertEqual(len(brain.creados), 1)  # el «sí» a «¿Lo dejo?» no crea nada

    # --- corregir --------------------------------------------------------------------

    def test_corregir_no_vuelve_a_crear_lo_que_ya_esta(self):
        brain, r = self.a_medias()
        r = self.turno(brain, "mejor 7000 en el silo 3", "PP_CONFIRM", PEDIDO_28000, r["agent_state"])
        self.assertEqual(len(brain.creados), 1)
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM")
        self.assertEqual(
            r["reply"],
            "[CONFIRMA] El pedido 31 ya está creado y no se puede cambiar. "
            "¿Creo lo que falta tal cual? Si no, di salir.",
        )
        self.assertEqual(td.kilos(parms(r)["PedidoValidado"]), 30000)  # el de antes, no el nuevo

        # «sí» crea solo el trozo que faltaba del pedido de antes.
        r = self.turno(brain, "sí", "PP_CREATE", PEDIDO_28000, r["agent_state"])
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32])
        self.assertEqual([sum(l["kilos"] for l in c["lines"]) for c in brain.creados], [15000, 15000])
        self.assertIn("Creados 2 pedidos: 31 y 32", r["reply"])
        # Sigue abierta tras crear (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Algo más?", r["reply"])

    def test_corregir_tras_una_consulta_tampoco(self):
        brain, r = self.a_medias()
        r = self.turno(brain, "qué granjas hay", "PP_INFO_FARMS", self.PEDIDO_30000, r["agent_state"])
        r = self.turno(brain, "ponme 28000", "PP_CAPTURE", PEDIDO_28000, r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM")
        self.assertIn("no se puede cambiar", r["reply"])
        r = self.turno(brain, "sí", "PP_CREATE", PEDIDO_28000, r["agent_state"])
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32])
        self.assertEqual([sum(l["kilos"] for l in c["lines"]) for c in brain.creados], [15000, 15000])

    def test_mismo_pedido_tras_una_consulta_si_sigue(self):
        brain, r = self.a_medias()
        r = self.turno(brain, "qué granjas hay", "PP_INFO_FARMS", self.PEDIDO_30000, r["agent_state"])
        r = self.turno(brain, "vale, sigue con el pedido", "PP_CAPTURE", self.PEDIDO_30000, r["agent_state"])
        self.assertTrue(r["reply"].startswith("[CONFIRMA] Ya está creado el pedido 31."), r["reply"])
        r = self.confirmar(brain, r)
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32])


if __name__ == "__main__":
    unittest.main()
