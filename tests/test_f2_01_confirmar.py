"""F2-01 (issue #41, regla 9): el pedido solo se crea con un «sí» real del usuario.

El LLM puede devolver PP_CREATE ante cualquier frase en el resumen; el código no se fía:
solo crea si _usuario_afirma(). Brain falso, sin red (FakeBrain de test_dividir).
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402  (módulo, no clases: así sus tests no se ejecutan dos veces)
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402

PEDIDO_5000 = td.pedido("0001", ("CC-21", [(5000, "1")]))
PEDIDO_30000 = td.pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (9000, "3")]))

NO_SON_SI = (
    "¿Y cuándo llega el camión?",   # la frase del issue
    "y cuando llega el camion",     # igual, sin signos (así llega a veces del reloj)
    "vale pero espera",
    "¿Y el precio?",
    "gracias",
    "vale, ¿y el precio?",
    "sí, ¿y cuándo llega?",
    "otra vez",
)
SI_SON_SI = ("sí", "vale", "confírmalo", "Sí, sí.", "Perfecto, gracias.", "vale, créalo",
             "sí, por favor", "de acuerdo", "muy bien", "d'acord")


def turno(brain, texto, estado_llm, pedido_llm, previo=None):
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    agente.set_llm_response({
        "ModelName": "PedidoPienso",
        "ModelParms": {"Pedido": [copy.deepcopy(pedido_llm)], "Estado": estado_llm, "Validado": "No"},
        "Message_text": "Pedido creado.", "Message_voice": "Pedido creado.",
    })
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


def parms(r):
    return r["agent_state"]["ModelParms"]


class SoloSiCreaTest(unittest.TestCase):
    def resumen(self, brain, pedido=PEDIDO_5000):
        r = turno(brain, "pedido para la granja 1", "PP_CAPTURE", pedido)
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        return r

    def test_lo_que_no_es_si_no_crea_aunque_el_llm_diga_crear(self):
        for frase in NO_SON_SI:
            with self.subTest(frase=frase):
                brain = td.FakeBrain(td.granja("0001"))
                r = self.resumen(brain)
                r = turno(brain, frase, "PP_CREATE", parms(r)["PedidoValidado"], r["agent_state"])
                self.assertEqual(brain.creados, [])
                self.assertIn(parms(r)["Estado"], ("PP_CONFIRM", "PP_CAPTURE"))
                self.assertFalse(r["delete_conversation"])
                self.assertNotIn("creado.", r["reply"].lower().replace("no está creado.", ""))

    def test_la_frase_del_issue_vuelve_a_ensenar_el_resumen(self):
        brain = td.FakeBrain(td.granja("0001"))
        r = self.resumen(brain)
        r = turno(brain, "¿Y cuándo llega el camión?", "PP_CREATE", parms(r)["PedidoValidado"],
                  r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM")
        self.assertIn("Aún no está creado.", r["reply"])
        self.assertIn("entrega", r["reply"])  # la fecha de entrega está en el resumen
        self.assertTrue(r["reply"].endswith("¿Confirmo?"))
        # Y luego un «sí» de verdad sí lo crea.
        r = turno(brain, "sí", "PP_CREATE", parms(r)["PedidoValidado"], r["agent_state"])
        self.assertEqual(len(brain.creados), 1)

    def test_el_dividido_del_issue_tampoco_se_crea(self):
        # Caso exacto del issue: 30000 kg en la 0001 se habrían creado como 31 y 32.
        brain = td.FakeBrain(td.granja("0001"))
        r = self.resumen(brain, PEDIDO_30000)
        r = turno(brain, "y cuándo llega el camión", "PP_CREATE", parms(r)["PedidoValidado"],
                  r["agent_state"])
        self.assertEqual(brain.creados, [])
        self.assertNotIn("Creados", r["reply"])

    def test_un_si_de_verdad_crea(self):
        for frase in SI_SON_SI:
            with self.subTest(frase=frase):
                brain = td.FakeBrain(td.granja("0001"))
                r = self.resumen(brain)
                r = turno(brain, frase, "PP_CREATE", parms(r)["PedidoValidado"], r["agent_state"])
                self.assertEqual(len(brain.creados), 1, r["reply"])

    def test_un_si_crea_aunque_el_llm_no_diga_crear(self):
        # El que decide es el código: «sí» al resumen crea aunque el LLM se quede en PP_CONFIRM.
        brain = td.FakeBrain(td.granja("0001"))
        r = self.resumen(brain)
        turno(brain, "sí", "PP_CONFIRM", parms(r)["PedidoValidado"], r["agent_state"])
        self.assertEqual(len(brain.creados), 1)

    def test_reintentar_tras_un_fallo(self):
        # «¿Lo intento otra vez?» -> «inténtalo otra vez» es un sí.
        brain = td.FakeBrain(td.granja("0001"), fallos={1})
        r = self.resumen(brain)
        r = turno(brain, "sí", "PP_CREATE", parms(r)["PedidoValidado"], r["agent_state"])
        self.assertEqual(brain.creados, [])
        self.assertIn("¿Lo intento otra vez?", r["reply"])
        r = turno(brain, "inténtalo otra vez", "PP_CREATE", parms(r)["PedidoValidado"], r["agent_state"])
        self.assertEqual(len(brain.creados), 1, r["reply"])


if __name__ == "__main__":
    unittest.main()
