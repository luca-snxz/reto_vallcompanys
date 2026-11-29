"""Pedido dividido que se queda a medias: los trozos ya creados no se vuelven a crear,
aunque el granjero diga «no» o haga una consulta antes de volver a confirmar."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402  (módulo, no la clase: así sus tests no se ejecutan dos veces)


class PedidosCreadosSeRecuerdanTest(unittest.TestCase):
    turno = td.AgenteDividirTest.turno
    resumen = td.AgenteDividirTest.resumen
    confirmar = td.AgenteDividirTest.confirmar
    PEDIDO_30000 = td.AgenteDividirTest.PEDIDO_30000

    def a_medias(self):
        brain = td.FakeBrain(td.granja("0001"), fallos={2})
        r = self.confirmar(brain, self.resumen(brain))
        self.assertEqual([c["PedidoId"] for c in r["agent_state"]["ModelParms"]["PedidosCreados"]], [31])
        return brain, r

    def test_no_y_volver_a_confirmar_no_repite_el_primero(self):
        brain, r = self.a_medias()
        validado = r["agent_state"]["ModelParms"]["PedidoValidado"]  # lo que el LLM devolvería
        r = self.turno(brain, "no", "PP_CAPTURE", validado, r["agent_state"])
        # Issue #43: a medias no se deja cambiar; se sigue en el resumen del pedido de antes.
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CONFIRM")
        self.assertIn("El pedido 31 ya está creado y no se puede cambiar.", r["reply"])
        self.assertEqual([c["PedidoId"] for c in r["agent_state"]["ModelParms"]["PedidosCreados"]], [31])

        r = self.confirmar(brain, r)
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32])  # el 31 no se repite
        self.assertIn("Creados 2 pedidos: 31 y 32", r["reply"])
        # Sigue abierta tras crear (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Algo más?", r["reply"])

    def test_consulta_en_medio_no_lo_olvida(self):
        brain, r = self.a_medias()
        r = self.turno(brain, "qué granjas hay", "PP_INFO_FARMS", self.PEDIDO_30000, r["agent_state"])
        self.assertEqual([c["PedidoId"] for c in r["agent_state"]["ModelParms"]["PedidosCreados"]], [31])


if __name__ == "__main__":
    unittest.main()
