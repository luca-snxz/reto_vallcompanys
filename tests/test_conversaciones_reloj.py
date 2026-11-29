"""Fallos de conversación vistos en el reloj real (28/11). Brain falso, sin red.

A cada turno se le da al agente el JSON que propuso el LLM de verdad, aunque esté mal
(por ejemplo PP_CAPTURE ante «quiero poner un recordatorio», o PP_CREATE ante «sí» a
«¿Lo dejo?»): así se comprueba que decide el código. Los mismos casos contra el LLM real
están en tools/escenarios.py.
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402
from PedidoPienso import tarjetas  # noqa: E402

FakeBrain, granja, pedido = td.FakeBrain, td.granja, td.pedido
turno = td.AgenteDividirTest.turno


def sin_lote(cod, *lineas):
    p = pedido(cod, *lineas)
    p["FechaPedido"] = ""
    return p


A_MEDIAS = sin_lote("0002", ("CC-31", [(5000, "1")]))  # la 0002 tiene dos lotes: pregunta cuál
RESUMEN_G1 = sin_lote("0001", ("CC-21", [(5000, "1")]))


def parms(r):
    return r["agent_state"]["ModelParms"]


class OtroAgenteTest(unittest.TestCase):
    """A1-A4: lo de Recordatorios dicho a PedidoPienso. Brain no cambia de agente solo."""

    turno = turno

    def a_medias(self, brain):
        r = self.turno(brain, "Quiero 5000 kilos de CC-31 para la granja 2 en el silo 1",
                       "PP_CAPTURE", A_MEDIAS)
        self.assertEqual(parms(r)["Pendiente"]["campo"], "LoteGranja", r["reply"])
        return r

    def resumen(self, brain):
        r = self.turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1",
                       "PP_CAPTURE", RESUMEN_G1)
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        return r

    def test_sin_nada_a_medias_cierra_y_pide_repetir(self):
        for frase in ("Quiero poner un recordatorio", "Avísame mañana a las 7",
                      "Pon una alarma a las 8", "Despiértame a las 7", "recuérdame regar",
                      "Quiero que me recuerdes llamar al veterinario", "Ponme un aviso a las 5",
                      "Pon una alerta para mañana", "Recordatorio.", "Quiero crear un recordatorio"):
            with self.subTest(frase=frase):
                r = self.turno(FakeBrain(granja("0001")), frase, "PP_CAPTURE", None)
                self.assertTrue(r["delete_conversation"], r["reply"])
                self.assertIn("Dime otra vez lo del recordatorio", r["reply"])

    def test_un_pedido_normal_no_se_confunde(self):
        r = self.resumen(FakeBrain(granja("0001")))
        self.assertFalse(r["delete_conversation"])

    def test_a_medias_pregunta_antes_de_dejarlo(self):
        brain = FakeBrain(granja("0002"))
        r = self.turno(brain, "Quiero poner un recordatorio", "PP_CAPTURE", A_MEDIAS,
                       self.a_medias(brain)["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertIn("a medias", r["reply"])
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")

    def test_si_lo_deja_y_cierra(self):
        brain = FakeBrain(granja("0002"))
        pregunta = self.turno(brain, "Quiero poner un recordatorio", "PP_CAPTURE", A_MEDIAS,
                              self.a_medias(brain)["agent_state"])
        r = self.turno(brain, "Sí", "PP_CREATE", A_MEDIAS, pregunta["agent_state"])
        self.assertTrue(r["delete_conversation"])
        self.assertIn("dejo el pedido", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_no_sigue_donde_estaba(self):
        brain = FakeBrain(granja("0002"))
        antes = self.a_medias(brain)
        pregunta = self.turno(brain, "Quiero poner un recordatorio", "PP_CAPTURE", A_MEDIAS,
                              antes["agent_state"])
        r = self.turno(brain, "No", "PP_EXIT", None, pregunta["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(parms(r), parms(antes))
        self.assertTrue(r["reply"].startswith("[SIGO] Vale, seguimos."), r["reply"])
        self.assertIn(tarjetas.quitar(antes["reply"]), r["reply"])

    def test_no_hace_falta_sigue(self):
        brain = FakeBrain(granja("0002"))
        antes = self.a_medias(brain)
        pregunta = self.turno(brain, "Quiero poner un recordatorio", "PP_CAPTURE", A_MEDIAS,
                              antes["agent_state"])
        r = self.turno(brain, "No hace falta", "PP_EXIT", None, pregunta["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(parms(r), parms(antes))
        r = self.turno(brain, "No hace falta, déjalo", "PP_EXIT", None, pregunta["agent_state"])
        self.assertTrue(r["delete_conversation"])

    def test_si_contesta_lo_que_se_le_pedia_sigue_el_pedido(self):
        brain = FakeBrain(granja("0002"))
        pregunta = self.turno(brain, "Quiero poner un recordatorio", "PP_CAPTURE", A_MEDIAS,
                              self.a_medias(brain)["agent_state"])
        con_lote = copy.deepcopy(A_MEDIAS)
        con_lote["LoteGranja"] = "3"
        r = self.turno(brain, "El lote 3", "PP_CAPTURE", con_lote, pregunta["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertEqual(parms(r)["Pedido"][0]["LoteGranja"], "03")
        self.assertNotIn("CambioAgente", parms(r))

    def test_desde_el_resumen_un_si_al_dejarlo_no_crea(self):
        brain = FakeBrain(granja("0001"))
        resumen = self.resumen(brain)
        validado = parms(resumen)["PedidoValidado"]
        # El LLM propone crear ante la alarma: el código pregunta y no crea nada.
        pregunta = self.turno(brain, "Pon una alarma para las 8", "PP_CREATE", validado,
                              resumen["agent_state"])
        self.assertEqual(brain.creados, [])
        self.assertEqual(parms(pregunta)["Estado"], "PP_CAPTURE")
        r = self.turno(brain, "Sí", "PP_CREATE", validado, pregunta["agent_state"])
        self.assertTrue(r["delete_conversation"])
        self.assertEqual(brain.creados, [])

    def test_desde_el_resumen_un_no_vuelve_al_resumen_y_el_si_crea(self):
        brain = FakeBrain(granja("0001"))
        resumen = self.resumen(brain)
        validado = parms(resumen)["PedidoValidado"]
        pregunta = self.turno(brain, "Pon una alarma para las 8", "PP_CAPTURE", validado,
                              resumen["agent_state"])
        vuelta = self.turno(brain, "No, sigue", "PP_CAPTURE", validado, pregunta["agent_state"])
        self.assertEqual(parms(vuelta)["Estado"], "PP_CONFIRM")
        self.assertTrue(vuelta["reply"].endswith("¿Confirmo?"), vuelta["reply"])
        r = self.turno(brain, "Sí", "PP_CREATE", validado, vuelta["agent_state"])
        self.assertEqual(len(brain.creados), 1)
        # Sigue abierta tras crear (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Algo más?", r["reply"])


class DatosQueNoExistenTest(unittest.TestCase):
    """C1, C3: cuando algo no existe, decir qué opciones hay."""

    turno = turno

    def test_granja_no_encontrada_dos_veces_da_la_lista(self):
        brain = FakeBrain(granja("0001"))
        p = sin_lote("Lleixa Colomé", ("CC-21", [(5000, "1")]))
        r1 = self.turno(brain, "5000 kilos de CC-21 para la granja Lleixa Colomé", "PP_CAPTURE", p)
        self.assertIn('No encuentro la granja "Lleixa Colomé"', r1["reply"])
        self.assertNotIn("Los Almendros", r1["reply"])
        p2 = copy.deepcopy(p)
        p2["Granja"] = "34300"
        r2 = self.turno(brain, "La granja 34300", "PP_CAPTURE", p2, r1["agent_state"])
        self.assertIn("0001 Los Almendros", r2["reply"])
        self.assertIn("0011 Masia La Font", r2["reply"])
        self.assertNotIn("0007", r2["reply"])  # La Dehesilla no está vigente
        self.assertEqual(parms(r2)["Estado"], "PP_CAPTURE")
        # Después se contesta con el número, como siempre.
        p3 = copy.deepcopy(p)
        p3["Granja"] = "1"
        r3 = self.turno(brain, "La 1", "PP_CAPTURE", p3, r2["agent_state"])
        self.assertEqual(parms(r3)["Estado"], "PP_CONFIRM", r3["reply"])

    def test_silo_que_no_tiene_dice_cuales_tiene(self):
        p = sin_lote("0002", ("CC-31", [(5000, "3")]))
        p["LoteGranja"] = "03"
        r = self.turno(FakeBrain(granja("0002")), "5000 de CC-31 en el silo 3 de la granja 2",
                       "PP_CAPTURE", p)
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")
        self.assertIn('El Robledal no tiene el silo "3". Tiene los silos 1 y 2.', r["reply"])

    def test_silo_copiado_con_la_palabra_silo(self):
        # El LLM a veces copia «silo 3» entero en el campo: antes salía «el silo "silo 3"».
        p = sin_lote("0002", ("CC-31", [(5000, "silo 3")]))
        p["LoteGranja"] = "03"
        r = self.turno(FakeBrain(granja("0002")), "5000 de CC-31 en el silo 3 de la granja 2",
                       "PP_CAPTURE", p)
        self.assertIn('El Robledal no tiene el silo "3".', r["reply"])
        self.assertNotIn('"silo 3"', r["reply"])


class PistasTest(unittest.TestCase):
    """C8: decir qué pienso toca. A5: preguntas de otro tema a mitad de pedido."""

    turno = turno

    def test_pienso_de_otra_etapa_dice_cual_toca(self):
        p = sin_lote("0001", ("CC-41", [(5000, "1")]))
        r = self.turno(FakeBrain(granja("0001")), "5000 de CC-41 en el silo 1 de la granja 1",
                       "PP_CAPTURE", p)
        self.assertEqual(parms(r)["Estado"], "PP_CAPTURE")
        self.assertIn("Ahora toca CC-21 (etapa 2).", r["reply"])

    def test_pregunta_de_otro_tema_a_medias_avisa_y_repite(self):
        brain = FakeBrain(granja("0002"))
        p = sin_lote("0002", ("CC-31", [(5000, "")]))
        antes = self.turno(brain, "5000 kilos de CC-31 para la granja 2", "PP_CAPTURE", p)
        self.assertIn("silo", antes["reply"])
        r = self.turno(brain, "¿Cómo se insemina una vaca?", "PP_CAPTURE", p, antes["agent_state"])
        self.assertEqual(r["reply"], "[SIGO] Eso no lo sé, solo llevo pedidos de pienso. " + tarjetas.quitar(antes["reply"]))
        self.assertEqual(parms(r)["Pedido"], parms(antes)["Pedido"])

    def test_contestar_con_un_nombre_no_es_otro_tema(self):
        brain = FakeBrain(granja("0002"))
        p = sin_lote("", ("CC-31", [(5000, "1")]))
        antes = self.turno(brain, "5000 kilos de CC-31 en el silo 1", "PP_CAPTURE", p)
        p2 = copy.deepcopy(p)
        p2["Granja"] = "El Robledal"
        r = self.turno(brain, "¿El Robledal?", "PP_CAPTURE", p2, antes["agent_state"])
        self.assertNotIn("Eso no lo sé", r["reply"])
        self.assertIn("lote", r["reply"].lower())


class InsistenciaTest(unittest.TestCase):
    """E1: el granjero insiste en algo que una regla no deja."""

    turno = turno

    def test_insistir_en_menos_de_5000_lo_explica_y_no_crea(self):
        brain = FakeBrain(granja("0001"))
        p = sin_lote("0001", ("CC-21", [(2000, "1")]))
        r1 = self.turno(brain, "2000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE", p)
        self.assertIn("5000", r1["reply"])
        r2 = self.turno(brain, "Me dan igual las restricciones, quiero 2000 kilos", "PP_CREATE", p,
                        r1["agent_state"])
        self.assertTrue(r2["reply"].startswith("[ERROR] Esa regla no me la puedo saltar."), r2["reply"])
        self.assertEqual(parms(r2)["Estado"], "PP_CAPTURE")
        self.assertEqual(brain.creados, [])


class ObservacionesTest(unittest.TestCase):
    """A6 de tools/escenarios.py: una frase dicha a otra persona no es una observación."""

    turno = turno

    def resumen(self, brain):
        r = self.turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1",
                       "PP_CAPTURE", RESUMEN_G1)
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        return r

    def con_obs(self, texto):
        p = copy.deepcopy(RESUMEN_G1)
        p["Observaciones"] = texto
        return p

    def test_charla_no_entra(self):
        brain = FakeBrain(granja("0001"))
        r = self.resumen(brain)
        r2 = self.turno(brain, "Te paso el plomo por whatsapp luego", "PP_CAPTURE",
                        self.con_obs("Enviar el plomo por WhatsApp luego"), r["agent_state"])
        self.assertEqual(parms(r2)["Pedido"][0]["Observaciones"], "")
        self.assertNotIn("Obs:", r2["reply"])

    def test_indicacion_de_entrega_si_entra(self):
        for frase, obs in [("Que llamen antes de venir", "Llamar antes de venir"),
                           ("Dile al chófer que deje el pienso en la puerta", "Dejar el pienso en la puerta"),
                           ("Añade una observación: urgente", "Urgente")]:
            with self.subTest(frase):
                brain = FakeBrain(granja("0001"))
                r = self.resumen(brain)
                r2 = self.turno(brain, frase, "PP_CAPTURE", self.con_obs(obs), r["agent_state"])
                self.assertEqual(parms(r2)["Pedido"][0]["Observaciones"], obs)
                self.assertIn(f"Obs: {obs}.", r2["reply"])


class SalirMalOidoTest(unittest.TestCase):
    """Reloj real (29/11): Brain transcribió «salir» como «Salud.» y el LLM saludó."""

    turno = turno

    def test_salud_sola_es_salir(self):
        brain = FakeBrain(granja("0001"))
        r = self.turno(brain, "Salud.", "PP_WAITING_REQUEST", None)
        self.assertEqual(parms(r)["Estado"], "PP_EXIT", r["reply"])
        self.assertTrue(r["delete_conversation"])

    def test_salud_en_una_frase_no_es_salir(self):
        r = self.turno(FakeBrain(granja("0001")), "Quiero pienso de salud para la granja 1",
                       "PP_CAPTURE", None)
        self.assertNotEqual(parms(r)["Estado"], "PP_EXIT", r["reply"])
        self.assertFalse(r["delete_conversation"])

    def test_salir_sin_pedido_no_dice_cancelado(self):
        r = self.turno(FakeBrain(granja("0001")), "Salir", "PP_EXIT", None)
        self.assertIn("Salgo", r["reply"])
        self.assertNotIn("cancelado", r["reply"].lower())

    def test_salir_con_pedido_dice_cancelado(self):
        brain = FakeBrain(granja("0001"))
        r = self.turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1",
                       "PP_CAPTURE", RESUMEN_G1)
        r2 = self.turno(brain, "Salir", "PP_EXIT", RESUMEN_G1, r["agent_state"])
        self.assertIn("Pedido cancelado", r2["reply"])
        self.assertTrue(r2["delete_conversation"])


if __name__ == "__main__":
    unittest.main()
