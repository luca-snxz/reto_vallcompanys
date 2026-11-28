"""Opcional 2: cada pedido de un pedido dividido cumple la regla 6 por si solo.

Fallo que encontro Samuel en la #18: los trozos se cortaban en el orden en que se dijeron las
lineas, y si el granjero decia primero el pienso de la etapa siguiente, un trozo podia llevar
solo ese pienso y no llegar al minimo de la etapa actual.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402  (modulo, no clases: asi sus tests no se ejecutan dos veces)
from PedidoPienso import opcionales  # noqa: E402
from PedidoPienso.validaciones import validar_pedido  # noqa: E402


def granja_dos_etapas():
    """ENGORDE en etapa 1 (CC-31, Real 12700): minimo para pasar 18750, maximo 35000."""
    datos = td.sintetica()
    datos["programa"]["program"]["rows"] = [
        {"Etapa": "1", "Pienso": "CC-31", "Prevista": 25000, "Real": 12700, "Desvio": 40, "DesvioInf": 25},
        {"Etapa": "2", "Pienso": "CC-41", "Prevista": 100000, "Real": 0, "Desvio": 0, "DesvioInf": 0},
    ]
    return datos


class TrozosCumplenEtapaTest(unittest.TestCase):
    def test_etapa_siguiente_dicha_primero(self):
        # El caso de Samuel: 20000 de la etapa siguiente + 20000 de la actual.
        brain = td.FakeBrain(granja_dos_etapas())
        p = td.pedido("0099", ("CC-41", [(20000, "1")]), ("CC-31", [(20000, "2")]))
        r = validar_pedido(p, brain, dividir=True)
        self.assertTrue(r["ok"], r["errores"])
        self.assertEqual([td.kilos(t) for t in r["pedidos"]], [20000, 20000])
        self.assertEqual(td.por_pienso_silo(r["pedidos"]), {("CC-41", "1"): 20000, ("CC-31", "2"): 20000})
        for trozo in r["pedidos"]:
            solo = validar_pedido(trozo, brain)
            self.assertTrue(solo["ok"], (trozo, solo["errores"]))

    def test_el_agente_crea_los_mismos_trozos(self):
        brain = td.FakeBrain(granja_dos_etapas())
        p = td.pedido("0099", ("CC-41", [(20000, "1")]), ("CC-31", [(20000, "2")]))
        r = validar_pedido(p, brain, dividir=True)
        self.assertEqual(opcionales.dividir_pedido(r["pedido_normalizado"]), r["pedidos"])

    def test_si_no_se_puede_partir_bien_se_rechaza(self):
        # 7000 de la etapa actual: el pedido entero llega al minimo (19700), pero partido en dos
        # ningun reparto deja a los dos trozos con 6050 kg de CC-31.
        brain = td.FakeBrain(granja_dos_etapas())
        p = td.pedido("0099", ("CC-31", [(7000, "2")]), ("CC-41", [(20000, "1"), (20000, "3")]))
        r = validar_pedido(p, brain, dividir=True)
        self.assertFalse(r["ok"])
        self.assertEqual(r["pedidos"], [])
        self.assertTrue(any("por si solo" in e and "Faltan" in e for e in r["errores"]), r["errores"])


class TrozosIgualesTest(unittest.TestCase):
    turno = td.AgenteDividirTest.turno
    confirmar = td.AgenteDividirTest.confirmar

    def test_trozos_iguales_al_reintentar(self):
        # 60000 kg en un solo silo son 3 trozos identicos de 20000. Falla el segundo y se
        # reintenta: el primero no se repite, pero el segundo y el tercero si hay que crearlos.
        datos = td.sintetica(capacidad=60000)
        brain = td.FakeBrain(datos, fallos={2})
        brain["get_farms"] = lambda vigente_only=True: {"farms": td.FARMS + [datos["farm"]]}
        p = td.pedido("0099", ("CC-31", [(60000, "1")]))
        r = self.turno(brain, "60000 de CC-31 en el silo 1", "PP_CAPTURE", p)
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CONFIRM", r["reply"])
        r = self.confirmar(brain, r)
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31])
        r = self.confirmar(brain, r)
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32, 33])
        self.assertIn("Creados 3 pedidos: 31, 32 y 33", r["reply"])


if __name__ == "__main__":
    unittest.main()
