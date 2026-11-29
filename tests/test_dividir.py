"""Opcional 2: dividir pedidos de mas de 27000 kg. Brain falso, sin red.

Granja real 0001 (docs/datos/): ENGORDE en etapa 2 con el minimo para pasar ya cumplido, asi
que admite CC-31 (etapa 3) hasta 22000 * 1.40 = 30800 kg. Silos 1/2/3 de 12000/9000/10000 kg.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402
from PedidoPienso.validaciones import validar_pedido  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]
FARMS = json.loads((DATOS / "granjas.json").read_text(encoding="utf-8"))["farms"]


def granja(cod):
    return json.loads((DATOS / "granjas" / f"{cod}.json").read_text(encoding="utf-8"))


class FakeBrain(dict):
    """brain_api con los datos de una granja. `fallos` = numeros de llamada a create_pedido
    que fallan (1 = la primera)."""

    def __init__(self, datos, fallos=()):
        super().__init__()
        self.creados = []
        self.llamadas = 0
        self.fallos = set(fallos)
        self.update({
            "get_farms": lambda vigente_only=True: {"farms": FARMS},
            "get_farm": lambda g: {"farm": datos["farm"]},
            "get_farm_lots": lambda g: datos["lotes"],
            "get_farm_silos": lambda g: datos["silos"],
            "get_farm_program": lambda g: datos["programa"],
            "get_piensos": lambda: {"piensos": PIENSOS},
            "create_pedido": self._create_pedido,
        })

    def _create_pedido(self, granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
        self.llamadas += 1
        if self.llamadas in self.fallos:
            raise RuntimeError("Brain no responde")
        pedido_id = 30 + len(self.creados) + 1
        self.creados.append({"pedido_id": pedido_id, "granja": granja, "lines": lines})
        return {"pedido": {"pedido_id": pedido_id, "kilos_totales": sum(l["kilos"] for l in lines)}}


def sintetica(capacidad=30000, prevista=100000, real=10):
    """Granja ENGORDE inventada para totales grandes: una etapa de CC-31 y 3 silos."""
    return {
        "farm": {"Granja": "0099", "Nombre": "Prueba", "TipoGranja": "ENGORDE", "Vigente": True},
        "lotes": {"lots": [{"Lote": "03", "Estado": True}]},
        "silos": {"silos": [{"Silo": str(s), "Capacidad": capacidad} for s in (1, 2, 3)]},
        "programa": {"program": {"program_type": "ENGORDE", "rows": [
            {"Etapa": "1", "Pienso": "CC-31", "Prevista": prevista, "Real": real, "Desvio": 0, "DesvioInf": 0},
            {"Etapa": "2", "Pienso": "CC-41", "Prevista": prevista, "Real": 0, "Desvio": 0, "DesvioInf": 0},
        ]}},
    }


def pedido(cod, *lineas):
    return {
        "Granja": cod,
        "FechaPedido": "20261201",
        "LoteGranja": "",
        "Lineas": [
            {"Pienso": p, "LineasPienso": [{"Kilos": str(k), "Silo": s} for k, s in reparto]}
            for p, reparto in lineas
        ],
        "Observaciones": "",
    }


def kilos(p):
    return sum(int(lp["Kilos"]) for l in p["Lineas"] for lp in l["LineasPienso"])


def por_pienso_silo(trozos):
    suma = {}
    for t in trozos:
        for l in t["Lineas"]:
            for lp in l["LineasPienso"]:
                clave = (l["Pienso"], str(lp["Silo"]))
                suma[clave] = suma.get(clave, 0) + int(lp["Kilos"])
    return suma


class ValidarDividirTest(unittest.TestCase):
    def test_30000_son_2_pedidos_de_15000(self):
        p = pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (9000, "3")]))
        r = validar_pedido(p, FakeBrain(granja("0001")), dividir=True)
        self.assertTrue(r["ok"], r["errores"])
        self.assertEqual([kilos(t) for t in r["pedidos"]], [15000, 15000])
        for t in r["pedidos"]:
            self.assertEqual((t["Granja"], t["LoteGranja"], t["FechaPedido"]), ("0001", "03", "20261201"))

    def test_54001_son_3_pedidos(self):
        p = pedido("0099", ("CC-31", [(30000, "1"), (24001, "2")]))
        r = validar_pedido(p, FakeBrain(sintetica()), dividir=True)
        self.assertTrue(r["ok"], r["errores"])
        self.assertEqual([kilos(t) for t in r["pedidos"]], [18001, 18000, 18000])
        for t in r["pedidos"]:
            self.assertTrue(5000 <= kilos(t) <= 27000)

    def test_un_pienso_en_dos_silos_se_reparte_entre_trozos(self):
        p = pedido("0099", ("CC-31", [(20000, "1"), (15000, "2")]))
        r = validar_pedido(p, FakeBrain(sintetica()), dividir=True)
        self.assertTrue(r["ok"], r["errores"])
        trozos = r["pedidos"]
        self.assertEqual([kilos(t) for t in trozos], [17500, 17500])
        self.assertEqual(por_pienso_silo(trozos), {("CC-31", "1"): 20000, ("CC-31", "2"): 15000})
        # Cada trozo lleva su parte de cada silo, bajo una sola linea de CC-31.
        self.assertEqual([[lp["Silo"] for lp in t["Lineas"][0]["LineasPienso"]] for t in trozos],
                         [["1", "2"], ["1", "2"]])
        for t in trozos:
            self.assertTrue(all(int(lp["Kilos"]) > 0 for l in t["Lineas"] for lp in l["LineasPienso"]))

    def test_limite_de_etapa_con_la_suma_aunque_cada_trozo_cabria(self):
        # 31000 kg de CC-31 en 0001: cada trozo de 15500 cabe en la etapa 3, la suma (> 30800) no.
        p = pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (10000, "3")]))
        r = validar_pedido(p, FakeBrain(granja("0001")), dividir=True)
        self.assertFalse(r["ok"])
        self.assertEqual(r["pedidos"], [])
        self.assertTrue(any("Etapa 3" in e for e in r["errores"]), r["errores"])

    def test_capacidad_de_silo_con_la_suma_aunque_cada_trozo_cabria(self):
        p = pedido("0099", ("CC-31", [(30000, "1")]))
        r = validar_pedido(p, FakeBrain(sintetica(capacidad=20000)), dividir=True)
        self.assertFalse(r["ok"])
        self.assertTrue(any("Silo 1" in e for e in r["errores"]), r["errores"])

    def test_hasta_27000_no_se_divide(self):
        p = pedido("0099", ("CC-31", [(27000, "1")]))
        r = validar_pedido(p, FakeBrain(sintetica()), dividir=True)
        self.assertTrue(r["ok"], r["errores"])
        self.assertEqual(len(r["pedidos"]), 1)

    def test_minimo_sigue_valiendo_al_dividir(self):
        p = pedido("0099", ("CC-31", [(4000, "1")]))
        r = validar_pedido(p, FakeBrain(sintetica()), dividir=True)
        self.assertFalse(r["ok"])
        self.assertTrue(any("mínimo" in e for e in r["errores"]), r["errores"])

    def test_sin_dividir_mas_de_27000_sigue_siendo_error(self):
        p = pedido("0099", ("CC-31", [(30000, "1")]))
        r = validar_pedido(p, FakeBrain(sintetica()))
        self.assertFalse(r["ok"])
        self.assertIn("Total 30000 kg. El máximo es 27000 kg.", r["errores"])
        self.assertNotIn("pedidos", r)


class AgenteDividirTest(unittest.TestCase):
    """Conversacion completa sin LLM: se le da al agente el JSON que propondria el LLM."""

    PEDIDO_30000 = pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (9000, "3")]))

    def turno(self, brain, texto, estado_llm, pedido_llm, previo=None):
        agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
        agente.set_llm_response({
            "ModelName": "PedidoPienso",
            "ModelParms": {"Pedido": [copy.deepcopy(pedido_llm)] if pedido_llm else [],
                           "Estado": estado_llm, "Validado": "No"},
            "Message_text": "", "Message_voice": "",
        })
        agente.validateResponse()
        agente.processResponse()
        return agente.build_result()

    def resumen(self, brain):
        r = self.turno(brain, "30000 kilos de CC-31 para la granja 0001", "PP_CAPTURE", self.PEDIDO_30000)
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CONFIRM", r["reply"])
        return r

    def confirmar(self, brain, previo):
        validado = previo["agent_state"]["ModelParms"]["PedidoValidado"]
        return self.turno(brain, "si", "PP_CREATE", validado, previo["agent_state"])

    def test_resumen_dice_cuantos_pedidos(self):
        r = self.resumen(FakeBrain(granja("0001")))
        self.assertIn("Son 30000 kg: haré 2 pedidos de 15000 kg.", r["reply"])
        self.assertTrue(r["reply"].endswith("¿Confirmo?"))
        # PedidoValidado sigue siendo el pedido entero.
        self.assertEqual(kilos(r["agent_state"]["ModelParms"]["PedidoValidado"]), 30000)

    def test_confirmar_crea_los_dos_y_sigue(self):
        brain = FakeBrain(granja("0001"))
        r = self.confirmar(brain, self.resumen(brain))
        self.assertEqual([sum(l["kilos"] for l in c["lines"]) for c in brain.creados], [15000, 15000])
        self.assertIn("Creados 2 pedidos: 31 y 32", r["reply"])
        # Sigue abierta tras crear (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Algo más?", r["reply"])

    def test_fallo_del_segundo_no_repite_el_primero_al_reintentar(self):
        brain = FakeBrain(granja("0001"), fallos={2})
        r = self.confirmar(brain, self.resumen(brain))
        parms = r["agent_state"]["ModelParms"]
        self.assertEqual(r["reply"], "[ERROR] Creado el pedido 31. El 2 ha fallado. ¿Lo intento otra vez?")
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(parms["Estado"], "PP_CONFIRM")
        self.assertEqual([c["PedidoId"] for c in parms["PedidosCreados"]], [31])

        r2 = self.confirmar(brain, r)
        self.assertEqual(brain.llamadas, 3)  # 1 ok, 2 falla, 3 = reintento del segundo
        self.assertEqual([c["pedido_id"] for c in brain.creados], [31, 32])
        self.assertIn("Creados 2 pedidos: 31 y 32", r2["reply"])
        # Sigue abierta tras crear (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertFalse(r2["delete_conversation"])
        self.assertIn("¿Algo más?", r2["reply"])

    def test_fallo_del_primero_no_anuncia_nada_creado(self):
        brain = FakeBrain(granja("0001"), fallos={1})
        r = self.confirmar(brain, self.resumen(brain))
        self.assertEqual(r["reply"], "[ERROR] No he podido crear el pedido. No lo des por hecho. ¿Lo intento otra vez?")
        self.assertEqual(brain.creados, [])
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CONFIRM")

    def test_limite_de_etapa_superado_no_llega_al_resumen(self):
        p = pedido("0001", ("CC-31", [(12000, "1"), (9000, "2"), (10000, "3")]))
        r = self.turno(FakeBrain(granja("0001")), "31000 kilos", "PP_CAPTURE", p)
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "PP_CAPTURE")
        self.assertIn("Etapa 3", r["reply"])

    def test_pedido_normal_no_cambia(self):
        brain = FakeBrain(granja("0001"))
        p = pedido("0001", ("CC-31", [(6000, "1")]))
        r = self.turno(brain, "6000 kilos", "PP_CAPTURE", p)
        self.assertNotIn("pedidos de", r["reply"])
        self.assertIn("Total 6000 kg.", r["reply"])
        r2 = self.confirmar(brain, r)
        self.assertEqual(len(brain.creados), 1)
        self.assertTrue(r2["reply"].startswith("[OK] Pedido 31 creado."))


if __name__ == "__main__":
    unittest.main()
