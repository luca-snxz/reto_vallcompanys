"""Fallos de las pruebas por voz con el reloj del 29/11 (docs/PRUEBAS_RELOJ.md).

Cada test lleva el número de la prueba. Brain falso, sin red ni LLM.
"""

import copy
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_dividir as td  # noqa: E402
import test_recordatorios as tr  # noqa: E402
from PedidoPienso import opcionales, ruido_voz  # noqa: E402
from PedidoPienso.matching import resolver_granja, resolver_pienso, resolver_silo  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402


def turno(brain, texto, estado_llm, pedido_llm, previo=None, extra=None):
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    parms = {"Pedido": [copy.deepcopy(pedido_llm)] if pedido_llm else [], "Estado": estado_llm,
             "Validado": "No"}
    parms.update(extra or {})
    agente.set_llm_response({"ModelName": "PedidoPienso", "ModelParms": parms,
                             "Message_text": "Vale.", "Message_voice": "Vale."})
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


def parms(r):
    return r["agent_state"]["ModelParms"]


class LetrasDeLaVozTest(unittest.TestCase):
    """P04, P10, P12: «CC» llegó como «FC» o «CF». P31: «S21»."""

    def test_f_por_c_se_corrige_sin_preguntar(self):
        for texto, codigo in (("FC 31", "CC-31"), ("CF41", "CC-41"), ("FC-21", "CC-21"),
                              ("cs 21", "CC-21")):
            with self.subTest(texto=texto):
                r = resolver_pienso(texto, td.PIENSOS)
                self.assertEqual((r["estado"], r["valor"]), ("ok", codigo))

    def test_letra_sola_se_pregunta(self):
        r = resolver_pienso("S21", td.PIENSOS)
        self.assertEqual(r["estado"], "varios")
        self.assertEqual([c["valor"] for c in r["candidatos"]], ["CC-21"])

    def test_g_por_c_se_sigue_preguntando(self):
        self.assertEqual(resolver_pienso("GC 31", td.PIENSOS)["estado"], "varios")

    def test_codigos_buenos_no_cambian(self):
        for texto, codigo in (("CC31", "CC-31"), ("CM-30", "CM-30"), ("CL 02", "CL-02")):
            self.assertEqual(resolver_pienso(texto, td.PIENSOS)["valor"], codigo, texto)


class CatalanUTest(unittest.TestCase):
    """P31: «sitja u de la granja u» llegó como «la Sitjaú de la Granjaú»."""

    def test_granja_y_sitja_u(self):
        self.assertEqual(resolver_granja("la Granjaú", td.FARMS)["valor"], "0001")
        self.assertEqual(resolver_granja("granja u", td.FARMS)["valor"], "0001")
        silos = [{"Silo": "1"}, {"Silo": "2"}]
        self.assertEqual(resolver_silo("la Sitjaú", silos)["valor"], "1")

    def test_u_suelta_no_es_un_numero(self):
        self.assertEqual(resolver_granja("los olivos", td.FARMS)["valor"], "0009")


class RuidoTest(unittest.TestCase):
    """R09: «salir» llegó como «Subtítulos por la comunidad de Amara.org». P15: «Muchas gracias»."""

    def test_detecta(self):
        for t in ("Subtítulos por la comunidad de Amara.org", "Subtítulos realizados por la comunidad de Amara.org",
                  "¡Gracias por ver el vídeo!", "Suscríbete al canal"):
            self.assertTrue(ruido_voz.es_inventada(t), t)
        for t in ("Muchas gracias.", "gracias", "Pues muchas gracias"):
            self.assertTrue(ruido_voz.es_gracias(t), t)
        for t in ("Quiero 5000 kilos de CC-21", "gracias, ¿y cuándo llega?", "sí", "salir"):
            self.assertIsNone(ruido_voz.respuesta(t, {"Message_text": "x", "ModelParms": {}}), t)

    def pedido_a_medias(self, brain):
        return turno(brain, "4000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                     td.pedido("0001", ("CC-21", [(4000, "1")])))

    def test_pienso_a_medias_no_cambia_nada(self):
        brain = td.FakeBrain(td.granja("0001"))
        r = self.pedido_a_medias(brain)
        antes = copy.deepcopy(parms(r))
        for frase, aviso in (("Subtítulos por la comunidad de Amara.org", "No te he oído bien."),
                             ("Muchas gracias.", "De nada. Para terminar, di salir.")):
            with self.subTest(frase=frase):
                r2 = turno(brain, frase, "PP_EXIT", None, r["agent_state"])
                self.assertTrue(r2["reply"].startswith("[SIGO] " + aviso), r2["reply"])
                self.assertIn("5000 kg", r2["reply"])  # repite el error de antes
                self.assertEqual(parms(r2), antes)
                self.assertFalse(r2["delete_conversation"])
                self.assertEqual(brain.creados, [])

    def test_no_se_acumulan_avisos(self):
        brain = td.FakeBrain(td.granja("0001"))
        r = self.pedido_a_medias(brain)
        r = turno(brain, "Subtítulos por la comunidad de Amara.org", "PP_CAPTURE", None, r["agent_state"])
        r = turno(brain, "Subtítulos por la comunidad de Amara.org", "PP_CAPTURE", None, r["agent_state"])
        self.assertEqual(r["reply"].count("No te he oído bien."), 1, r["reply"])

    def test_primer_mensaje_cierra_para_que_brain_elija_otra_vez(self):
        r = turno(td.FakeBrain(td.granja("0001")), "Subtítulos por la comunidad de Amara.org",
                  "PP_WAITING_REQUEST", None, None)
        self.assertTrue(r["delete_conversation"])
        self.assertIn("¿Me lo repites?", r["reply"])

    def test_recordatorio_a_medias_no_cambia_nada(self):
        r, brain = tr.turno("Recuérdame regar ayer a las nueve",
                            tr.llm("REM_CAPTURE", "regar", "27-11-2026", "09:00"))
        antes = copy.deepcopy(r["agent_state"]["ModelParms"])
        r2, brain = tr.turno("Subtítulos por la comunidad de Amara.org", tr.llm("REM_WAITING_REQUEST"),
                             r["agent_state"], brain)
        self.assertTrue(r2["reply"].startswith("[SIGO] No te he oído bien."), r2["reply"])
        self.assertEqual(r2["agent_state"]["ModelParms"], antes)
        self.assertFalse(r2["delete_conversation"])
        self.assertEqual(brain.creados, [])


class ConsultasPiensoTest(unittest.TestCase):
    def test_p26_que_llevo_dice_lineas_y_lo_que_falta_y_no_pierde_el_lote(self):
        brain = td.FakeBrain(td.granja("0002"))
        pedido = td.pedido("0002", ("CC-31", [(5000, "1")]))
        r = turno(brain, "5000 kilos de CC-31 para la granja 2 en el silo 1", "PP_CAPTURE", pedido)
        self.assertIn("lote", r["reply"].lower())
        r = turno(brain, "¿Qué llevo?", "PP_INFO_PEDIDO", pedido, r["agent_state"])
        self.assertIn("CC-31 5000 kg silo 1", r["reply"])
        self.assertIn("Falta el lote: 02 o 03.", r["reply"])
        r = turno(brain, "El 3", "PP_CAPTURE", pedido, r["agent_state"])
        self.assertEqual(parms(r)["Estado"], "PP_CONFIRM", r["reply"])
        self.assertIn("lote 03", r["reply"])

    def test_p14_etapa_cubierta_dice_que_toca(self):
        datos = td.granja("0009")
        texto = opcionales.mensaje_granja(datos["farm"], datos["programa"]["program"])
        self.assertEqual(texto, "Los Olivos: la etapa 3 (CC-31) ya está cubierta; caben 2000 kg más. "
                                "Ya puedes pedir CC-41 (etapa 4).")

    def test_p28_la_entrega_lleva_el_dia_de_la_semana(self):
        self.assertEqual(PedidoPiensoAgent._fecha_txt("20261207"), "lun 07/12")
        brain = td.FakeBrain(td.granja("0001"))
        r = turno(brain, "5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
                  td.pedido("0001", ("CC-21", [(5000, "1")])))
        self.assertRegex(r["reply"], r"entrega (lun|mar|mié|jue|vie) \d\d/\d\d\.")


class RecordatoriosVozTest(unittest.TestCase):
    def brain(self):
        return tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA, tr.pendiente(16, "regar", "2026-12-20T10:00:00")])

    def test_r24_retraso_en_primera_persona(self):
        r, _ = tr.turno("Retraso el de regar media hora.", tr.llm("REM_WAITING_REQUEST"), None, self.brain())
        self.assertTrue(r["reply"].startswith("[ELIGE] ¿Cuál muevo?"), r["reply"])

    def test_r25_cambia_el_tono_de_regar(self):
        brain = self.brain()
        r, _ = tr.turno("¿Cambia el tono de regar a tono 2?", tr.llm("REM_WAITING_REQUEST", tono="tono2"),
                        None, brain)
        self.assertTrue(r["reply"].startswith("[ELIGE] ¿Cuál cambio?"), r["reply"])
        r, brain = tr.turno("12", tr.llm("REM_CAPTURE"), r["agent_state"], brain)
        self.assertTrue(r["reply"].startswith('[CONFIRMA] ¿Cambio "regar" a tono2?'), r["reply"])
        self.assertEqual((brain.creados, brain.cancelados), ([], []))

    def test_r21_ninguno_no_cancela_nada(self):
        brain = self.brain()
        r, _ = tr.turno("Cancela el de regar", tr.llm("REM_CANCEL"), None, brain)
        self.assertIn("¿Cuál cancelo?", r["reply"])
        r, brain = tr.turno("Ninguno.", tr.llm("REM_CANCEL"), r["agent_state"], brain)
        self.assertEqual(r["reply"], "[SIGO] Vale, no cancelo nada.")
        self.assertEqual(brain.cancelados, [])

    def test_ninguno_no_mueve_nada(self):
        brain = self.brain()
        r, _ = tr.turno("Pasa el de regar a las 11 de la mañana", tr.llm("REM_CAPTURE"), None, brain)
        self.assertIn("¿Cuál muevo?", r["reply"])
        r, brain = tr.turno("ninguno de los dos", tr.llm("REM_CAPTURE"), r["agent_state"], brain)
        self.assertEqual(r["reply"], "[SIGO] Vale, no muevo ninguno.")
        self.assertEqual((brain.creados, brain.cancelados), ([], []))


if __name__ == "__main__":
    unittest.main()
