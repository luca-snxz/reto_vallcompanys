"""Detalles de robustez de PedidoPienso que encontró Eric en su revisión."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402  (módulo, no clases: así sus tests no se ejecutan dos veces)
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent, _parse_kilos  # noqa: E402

PEDIDO_5000 = td.pedido("0001", ("CC-21", [(5000, "1")]))


def turno(brain, texto, estado_llm, pedido_llm, previo=None):
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    agente.set_llm_response({
        "ModelName": "PedidoPienso",
        "ModelParms": {"Pedido": [copy.deepcopy(pedido_llm)], "Estado": estado_llm, "Validado": "No"},
        "Message_text": "", "Message_voice": "",
    })
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


class DudaNoCreaTest(unittest.TestCase):
    def resumen(self, brain):
        r = turno(brain, "5000 de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE", PEDIDO_5000)
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CONFIRM", r["reply"])
        return r

    def test_duda_en_medio_de_la_frase_no_crea_aunque_el_llm_diga_crear(self):
        for frase in ("vale, no, espera", "ok pero espera", "venga, un momento", "si... aun no"):
            brain = td.FakeBrain(td.granja("0001"))
            r = self.resumen(brain)
            validado = r["agent_state"]["ModelParms"]["PedidoValidado"]
            r = turno(brain, frase, "PP_CREATE", validado, r["agent_state"])
            self.assertEqual(brain.creados, [], frase)
            self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CAPTURE", frase)

    def test_si_claro_sigue_creando(self):
        brain = td.FakeBrain(td.granja("0001"))
        r = self.resumen(brain)
        validado = r["agent_state"]["ModelParms"]["PedidoValidado"]
        turno(brain, "sí, adelante", "PP_CREATE", validado, r["agent_state"])
        self.assertEqual(len(brain.creados), 1)


class KilosConDecimalesTest(unittest.TestCase):
    def test_mil_con_decimales(self):
        self.assertEqual(_parse_kilos("0,5 mil"), 500)
        self.assertEqual(_parse_kilos("6.5 mil"), 6500)
        self.assertEqual(_parse_kilos("2,25 mil kilos"), 2250)

    def test_lo_de_antes_no_cambia(self):
        self.assertEqual(_parse_kilos("6.000"), 6000)
        self.assertEqual(_parse_kilos("6 mil"), 6000)
        self.assertEqual(_parse_kilos("6000"), 6000)
        self.assertEqual(_parse_kilos(6000), 6000)
        self.assertIsNone(_parse_kilos("mucho"))


if __name__ == "__main__":
    unittest.main()
