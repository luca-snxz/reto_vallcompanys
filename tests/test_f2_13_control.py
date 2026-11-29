"""F2-13: control de la conversación en los dos agentes (auditoría del 29/11).

Salir, «sí» / «no», ruido de la voz, cambio de agente y bucles. Detalle de cada patrón en
docs/auditoria/control_conversacion.md. Sin red: Brain falso con los datos de docs/datos/
(PedidoPienso) y FakeBrain (Recordatorios). El LLM simulado propone a propósito lo contrario de
lo que toca: el código es el que decide.
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Módulos, no clases: así sus tests no se ejecutan dos veces.
import test_f2_10_base_de_datos as tb  # noqa: E402
import test_recordatorios as tr  # noqa: E402
from PedidoPienso import tarjetas  # noqa: E402

PEDIDO_OK = tb.pedido("0001", [("CC-21", 1, 5000)])


def parms(r):
    return r["agent_state"]["ModelParms"]


# ---------------------------------------------------------------------------- PedidoPienso

def igual(r):
    """Lo que devuelve el LLM cuando no cambia nada: el pedido que ya había."""
    p = parms(r)
    return [copy.deepcopy(p.get("PedidoValidado") or (p.get("Pedido") or [tb.pedido("0001", [])])[0])]


def pp_a_medias(brain):
    """Pedido empezado: granja 1, falta el pienso («¿Qué pienso quieres?»)."""
    r = tb.turno(brain, "Quiero pedir pienso para la granja 1", "PP_CAPTURE", [tb.pedido("0001", [])])
    assert tb.estado(r) == "PP_CAPTURE", r["reply"]
    return r


def pp_resumen(brain):
    r = tb.turno(brain, "5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM", [PEDIDO_OK])
    assert tb.estado(r) == "PP_CONFIRM", r["reply"]
    return r


class PiensoSalirTest(unittest.TestCase):
    SALEN = (
        # Ya funcionaban (regresión).
        "Salir.", "Salud.", "Sal", "Salgo", "Quiero salir", "Terminar", "Termina", "Adiós",
        "Cancela", "Déjalo", "Sortir", "Prou",
        # No salían si el LLM no proponía PP_EXIT.
        "Hasta luego", "Ya está", "Nada más", "Ja està", "Adéu", "Fin", "Déjalo estar",
        "No, salir", "Sí, salir", "Me voy", "Acabamos", "Salut", "Bueno, adiós.",
        "Ya está, gracias", "Adiós, gracias",
    )

    def test_salir_con_cualquier_variante_aunque_el_llm_no_lo_diga(self):
        for frase in self.SALEN:
            for previo in (pp_a_medias, pp_resumen):
                with self.subTest(frase=frase, previo=previo.__name__):
                    brain = tb.BrainDatos()
                    r = previo(brain)
                    r = tb.turno(brain, frase, "PP_CAPTURE", igual(r), r["agent_state"])
                    self.assertEqual(tb.estado(r), "PP_EXIT", r["reply"])
                    self.assertTrue(r["delete_conversation"])
                    self.assertEqual(brain.creados, [])

    def test_lo_que_no_es_salir(self):
        for frase in ("la sal", "Quiero la sal", "salir de la granja", "No quiero salir"):
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r = pp_a_medias(brain)
                r = tb.turno(brain, frase, "PP_CAPTURE", igual(r), r["agent_state"])
                self.assertNotEqual(tb.estado(r), "PP_EXIT", r["reply"])
                self.assertFalse(r["delete_conversation"])

    def test_no_suelto_al_resumen_no_es_salir(self):
        brain = tb.BrainDatos()
        r = pp_resumen(brain)
        r = tb.turno(brain, "No", "PP_EXIT", igual(r), r["agent_state"])
        self.assertEqual(tb.estado(r), "PP_CAPTURE")
        self.assertFalse(r["delete_conversation"])


class PiensoSiNoTest(unittest.TestCase):
    SI = ("Sí", "Si", "Sí, sí", "Vale", "Ok", "OK.", "Venga", "Dale", "Claro", "Perfecto",
          "Correcto", "Adelante", "Hazlo", "Confírmalo", "Sí, d'acord", "Endavant",
          # No creaban:
          "Sí señor", "Sip", "Clar")
    NO_CREAN = ("sí, pero cambia el silo", "vale pero espera", "no, sí", "sí, no", "sí pero el silo 3",
                "Sí, ¿y cuándo llega?", "Ni hablar", "Para", "Espera", "Mejor no", "Que no")

    def test_si_crea(self):
        for frase in self.SI:
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r = pp_resumen(brain)
                # El LLM no propone crear: el «sí» lo reconoce el código.
                r = tb.turno(brain, frase, "PP_CONFIRM", igual(r), r["agent_state"])
                self.assertEqual(len(brain.creados), 1, r["reply"])

    def test_mixtas_y_no_no_crean_aunque_el_llm_diga_crear(self):
        for frase in self.NO_CREAN:
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r = pp_resumen(brain)
                r = tb.turno(brain, frase, "PP_CREATE", igual(r), r["agent_state"])
                self.assertEqual(brain.creados, [], r["reply"])
                self.assertFalse(r["delete_conversation"])

    def test_ni_hablar_y_para_preguntan_que_cambiar(self):
        for frase in ("Ni hablar", "Para", "No, no"):
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r = pp_resumen(brain)
                r = tb.turno(brain, frase, "PP_CONFIRM", igual(r), r["agent_state"])
                self.assertEqual(tb.estado(r), "PP_CAPTURE", r["reply"])
                self.assertIn("cambiar", r["reply"])


AMARA = "Subtítulos por la comunidad de Amara.org"
RESIDENTES = ("Residentes de Monsalud. Camila Reyes Wanted. Residentes de Vildanar. Valdivianes. "
              "Residenteskinacuerda. Camila Reyes Wanted. Valdivianes.")  # registro del 29/11, 03:39


class PiensoRuidoTest(unittest.TestCase):
    def test_frases_inventadas_no_cambian_nada(self):
        for frase in (AMARA, RESIDENTES, "Gracias por ver el vídeo", "Suscríbete"):
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r0 = pp_resumen(brain)
                # El LLM se inventa un «crear» con el ruido: no cuenta.
                r = tb.turno(brain, frase, "PP_CREATE", igual(r0), r0["agent_state"])
                self.assertEqual(brain.creados, [])
                self.assertTrue(tarjetas.quitar(r["reply"]).startswith("No te he oído bien."), r["reply"])
                self.assertEqual(parms(r), parms(r0))

    def test_gracias_en_catalan(self):
        for frase in ("Gràcies", "Moltes gràcies", "Muchas gracias"):
            with self.subTest(frase=frase):
                brain = tb.BrainDatos()
                r0 = pp_resumen(brain)
                r = tb.turno(brain, frase, "PP_CREATE", igual(r0), r0["agent_state"])
                self.assertEqual(brain.creados, [])
                self.assertTrue(tarjetas.quitar(r["reply"]).startswith("De nada."), r["reply"])

    def test_frases_normales_largas_no_son_ruido(self):
        from PedidoPienso import ruido_voz
        for frase in ("Quiero pienso. Para la granja 1. CC-21. En el silo 1. Quiero pienso.",
                      "Quiero pienso. Para Los Almendros. Del CC veintiuno. Quiero pienso.",
                      "Sí. Sí. Sí. Sí.", "No. No. Vale. Vale. Sí."):
            with self.subTest(frase=frase):
                self.assertFalse(ruido_voz.es_inventada(frase))


class PiensoCambioDeAgenteTest(unittest.TestCase):
    def test_recordatorio_en_catalan_cierra(self):
        for frase in ("Avisa'm demà a les 9", "Posa'm un recordatori"):
            with self.subTest(frase=frase):
                r = tb.turno(tb.BrainDatos(), frase, "PP_WAITING_REQUEST", [])
                self.assertTrue(r["delete_conversation"], r["reply"])
                self.assertIn("recordatorio", r["reply"])

    def test_dejalo_y_recordatorio_no_pregunta_lo_dejo(self):
        brain = tb.BrainDatos()
        r = pp_a_medias(brain)
        r = tb.turno(brain, "Déjalo, ponme una alarma mañana", "PP_CAPTURE", igual(r),
                     r["agent_state"])
        self.assertTrue(r["delete_conversation"], r["reply"])
        self.assertEqual(brain.creados, [])

    def test_sal_en_un_recordatorio_sigue_preguntando(self):
        # «sal» aquí es la sal: no basta para dejar el pedido sin preguntar.
        brain = tb.BrainDatos()
        r = pp_a_medias(brain)
        r = tb.turno(brain, "Recuérdame echar sal a las vacas", "PP_CAPTURE", igual(r),
                     r["agent_state"])
        self.assertFalse(r["delete_conversation"])
        self.assertIn("¿Lo dejo", r["reply"])


class PiensoBucleTest(unittest.TestCase):
    def test_misma_pregunta_dos_veces_orienta_sin_cambiar_nada(self):
        brain = tb.BrainDatos()
        r1 = tb.turno(brain, "Quiero pedir pienso", "PP_CAPTURE", [])
        self.assertIn("granja", r1["reply"])
        r2 = tb.turno(brain, "Pues eso", "PP_CAPTURE", [], r1["agent_state"])
        self.assertNotEqual(r2["reply"], r1["reply"])
        self.assertTrue(r2["reply"].startswith(r1["reply"]), r2["reply"])
        self.assertIn("por ejemplo", r2["reply"])
        self.assertIn("di salir", r2["reply"])
        self.assertEqual(tb.estado(r2), tb.estado(r1))
        self.assertFalse(r2["delete_conversation"])
        # La tercera vez sigue orientando (no vuelve a la pregunta pelada).
        r3 = tb.turno(brain, "Pues eso", "PP_CAPTURE", [], r2["agent_state"])
        self.assertEqual(r3["reply"], r2["reply"])
        self.assertEqual(brain.creados, [])

    def test_resumen_repetido_dice_que_contestar(self):
        brain = tb.BrainDatos()
        r = pp_resumen(brain)
        r2 = tb.turno(brain, "¿Y eso?", "PP_CREATE", igual(r), r["agent_state"])
        self.assertIn("Aún no está creado.", r2["reply"])  # lo de F2-01, igual
        r3 = tb.turno(brain, "¿Y eso?", "PP_CREATE", igual(r2), r2["agent_state"])
        self.assertIn('Di "sí" para crearlo', r3["reply"])
        self.assertTrue(r3["reply"].startswith("[CONFIRMA]"), r3["reply"])
        self.assertEqual(tb.estado(r3), "PP_CONFIRM")
        self.assertEqual(brain.creados, [])

    def test_esa_regla_no_me_la_puedo_saltar_se_respeta(self):
        brain = tb.BrainDatos()
        malo = [tb.pedido("0001", [("CC-21", 1, 4000)])]
        r1 = tb.turno(brain, "4000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM", malo)
        self.assertIn("mínimo", r1["reply"])
        r2 = tb.turno(brain, "me da igual", "PP_CONFIRM", malo, r1["agent_state"])
        self.assertIn("Esa regla no me la puedo saltar.", r2["reply"])
        self.assertNotIn("por ejemplo", r2["reply"])
        r3 = tb.turno(brain, "me da igual", "PP_CONFIRM", malo, r2["agent_state"])
        self.assertIn("Esa regla no me la puedo saltar.", r3["reply"])
        self.assertIn("por ejemplo", r3["reply"])
        self.assertEqual(brain.creados, [])

    def test_consulta_repetida_no_se_toca(self):
        brain = tb.BrainDatos()
        r1 = tb.turno(brain, "¿Qué granjas hay?", "PP_INFO_FARMS", [])
        r2 = tb.turno(brain, "¿Qué granjas hay?", "PP_INFO_FARMS", [], r1["agent_state"])
        self.assertEqual(r2["reply"], r1["reply"])


# ---------------------------------------------------------------------------- Recordatorios

def rem_a_medias(brain):
    r, _ = tr.turno("Recuérdame regar mañana a las 9", tr.llm(texto="regar", fecha="29-11-2026"),
                    brain=brain)
    assert tr.estado(r) == "REM_CAPTURE", r["reply"]  # pregunta la hora que falta
    return r


def rem_resumen(brain):
    r, _ = tr.turno("Recuérdame regar mañana a las 9 de la mañana",
                    tr.llm(texto="regar", fecha="29-11-2026", hora="09:00"), brain=brain)
    assert tr.estado(r) == "REM_CONFIRM", r["reply"]
    return r


LLM_RESUMEN = dict(texto="regar", fecha="29-11-2026", hora="09:00")


class RecordatoriosSalirTest(unittest.TestCase):
    SALEN = (
        "Salir.", "Salud.", "Sal", "Salgo", "Quiero salir", "Terminar", "Termina", "Ya está",
        "Nada más", "Adiós", "Hasta luego", "Cancela", "Déjalo", "Sortir", "Prou",
        # No salían si el LLM no proponía REM_EXIT:
        "Ja està", "Adéu", "Me voy", "No, salir", "Vale, salir", "Sí, salir", "Déjalo estar",
        "Acabamos", "Salut", "Bueno, adiós.", "Ya está, gracias", "Adiós, gracias",
    )

    def test_salir_con_cualquier_variante_aunque_el_llm_no_lo_diga(self):
        for frase in self.SALEN:
            for previo in (rem_a_medias, rem_resumen):
                with self.subTest(frase=frase, previo=previo.__name__):
                    brain = tr.FakeBrain()
                    r = previo(brain)
                    r, _ = tr.turno(frase, tr.llm("REM_CREATE", **LLM_RESUMEN), r["agent_state"], brain)
                    self.assertEqual(tr.estado(r), "REM_EXIT", r["reply"])
                    self.assertTrue(r["delete_conversation"])
                    self.assertEqual(brain.creados, [])

    def test_vale_salir_a_cancelo_no_cancela(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR])
        r, _ = tr.turno("Cancela el recordatorio 12", tr.llm("REM_CANCEL"), brain=brain)
        self.assertIn("¿Cancelo", r["reply"])
        for frase in ("Vale, salir", "Sí, salir", "Sí, déjalo"):
            with self.subTest(frase=frase):
                r2, _ = tr.turno(frase, tr.llm("REM_CANCEL"), r["agent_state"], brain)
                self.assertEqual(brain.cancelados, [], r2["reply"])

    def test_si_cancelalo_sigue_cancelando(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR])
        r, _ = tr.turno("Cancela el recordatorio 12", tr.llm("REM_CANCEL"), brain=brain)
        r2, _ = tr.turno("Sí, cancélalo", tr.llm("REM_CANCEL"), r["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"], r2["reply"])


class RecordatoriosSiNoTest(unittest.TestCase):
    SI = ("Sí", "Si", "Sí, sí", "Vale", "Ok", "OK.", "Venga", "Dale", "Claro", "Perfecto",
          "Correcto", "Adelante", "Hazlo", "Sí, d'acord", "Endavant",
          # No creaban:
          "Confírmalo", "Confirma", "Sip", "Clar")
    NO_CREAN = ("sí, pero cambia el silo", "vale pero espera", "no, sí", "sí, no",
                "Sí, ¿y a qué hora suena?", "Vale, pero luego lo miro", "Ni hablar", "Para",
                "Espera", "Mejor no", "Que no")

    def test_si_crea(self):
        for frase in self.SI:
            with self.subTest(frase=frase):
                brain = tr.FakeBrain()
                r = rem_resumen(brain)
                r, _ = tr.turno(frase, tr.llm("REM_CONFIRM", **LLM_RESUMEN), r["agent_state"], brain)
                self.assertEqual(len(brain.creados), 1, r["reply"])

    def test_mixtas_y_no_no_crean_aunque_el_llm_diga_crear(self):
        for frase in self.NO_CREAN:
            with self.subTest(frase=frase):
                brain = tr.FakeBrain()
                r = rem_resumen(brain)
                r, _ = tr.turno(frase, tr.llm("REM_CREATE", **LLM_RESUMEN), r["agent_state"], brain)
                self.assertEqual(brain.creados, [], r["reply"])

    def test_ni_hablar_pregunta_que_cambiar(self):
        brain = tr.FakeBrain()
        r = rem_resumen(brain)
        r, _ = tr.turno("Ni hablar", tr.llm("REM_CONFIRM", **LLM_RESUMEN), r["agent_state"], brain)
        self.assertEqual(tr.estado(r), "REM_CAPTURE", r["reply"])
        self.assertIn("no lo creo", r["reply"])

    def test_ninguno_a_cancelo_no_cancela(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR])
        r, _ = tr.turno("Cancela el recordatorio 12", tr.llm("REM_CANCEL"), brain=brain)
        r2, _ = tr.turno("Ninguno", tr.llm("REM_CANCEL"), r["agent_state"], brain)
        self.assertEqual(brain.cancelados, [])
        self.assertIn("no cancelo nada", r2["reply"])
        self.assertNotIn("¿Cuál cancelo", r2["reply"])

    def test_ninguno_de_esos_a_cual_cancelo(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.REGAR_HUERTO])
        r, _ = tr.turno("Cancela el de regar", tr.llm("REM_CANCEL"), brain=brain)
        self.assertIn("¿Cuál cancelo", r["reply"])
        r2, _ = tr.turno("Ninguno de esos", tr.llm("REM_CANCEL"), r["agent_state"], brain)
        self.assertEqual(brain.cancelados, [])
        self.assertIn("no cancelo nada", r2["reply"])


class RecordatoriosRuidoTest(unittest.TestCase):
    def test_frases_inventadas_no_cambian_nada(self):
        for frase in (AMARA, RESIDENTES, "Moltes gràcies"):
            with self.subTest(frase=frase):
                brain = tr.FakeBrain()
                r0 = rem_resumen(brain)
                r, _ = tr.turno(frase, tr.llm("REM_CREATE", **LLM_RESUMEN), r0["agent_state"], brain)
                self.assertEqual(brain.creados, [])
                self.assertEqual(parms(r), parms(r0))


class RecordatoriosCambioDeAgenteTest(unittest.TestCase):
    def test_pienso_mal_transcrito_y_en_catalan(self):
        for frase in ("¿Qué piensas hay?", "¿Qué piensas ahí?", "Vull 5000 quilos de pinso",
                      "Quiero hacer un pedido"):
            with self.subTest(frase=frase):
                r, brain = tr.turno(frase, tr.llm("REM_WAITING_REQUEST", msg="Dime qué recordatorio."))
                self.assertTrue(r["delete_conversation"], r["reply"])
                self.assertIn("pienso", r["reply"])

    def test_que_piensas_a_secas_no_es_pienso(self):
        r, _ = tr.turno("¿Tú qué piensas?", tr.llm("REM_WAITING_REQUEST", msg="Dime qué recordatorio quieres crear."))
        self.assertFalse(r["delete_conversation"], r["reply"])

    def test_dejalo_y_pienso_no_pregunta_lo_dejo(self):
        brain = tr.FakeBrain()
        r = rem_a_medias(brain)
        r, _ = tr.turno("Déjalo, quiero pedir pienso", tr.llm(), r["agent_state"], brain)
        self.assertTrue(r["delete_conversation"], r["reply"])
        self.assertEqual(brain.creados, [])


class RecordatoriosBucleTest(unittest.TestCase):
    def test_luca_0141_que_recordatorio_quieres_retrasar(self):
        """Registro de Luca, 01:41-01:42: «¿Qué recordatorio quieres retrasar?» dos veces."""
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.REGAR_HUERTO])
        pregunta = "¿Qué recordatorio quieres retrasar?"
        previo = {"ModelName": "Recordatorios",
                  "ModelParms": {"Estado": "REM_WAITING_REQUEST", "Validado": "No",
                                 "Reminder": {"ReminderId": "", "Texto": "", "Fecha": "", "Hora": "",
                                              "Tono": "tono1"}},
                  "Message_text": pregunta, "Message_voice": pregunta}
        r, _ = tr.turno("El de regar.", tr.llm("REM_WAITING_REQUEST", msg=pregunta), previo, brain)
        self.assertNotEqual(tarjetas.quitar(r["reply"]), pregunta)
        self.assertTrue(tarjetas.quitar(r["reply"]).startswith(pregunta), r["reply"])
        self.assertIn("retrasa el de regar media hora", r["reply"])
        self.assertIn("di salir", r["reply"])
        self.assertEqual(tr.estado(r), "REM_WAITING_REQUEST")
        self.assertFalse(r["delete_conversation"])
        self.assertEqual((brain.creados, brain.cancelados), ([], []))

    def test_cual_cancelo_repetido_da_un_numero_de_ejemplo(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.REGAR_HUERTO])
        r1, _ = tr.turno("Cancela el de regar", tr.llm("REM_CANCEL"), brain=brain)
        r2, _ = tr.turno("El de regar", tr.llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertTrue(r2["reply"].startswith(r1["reply"]), r2["reply"])
        self.assertIn('"el 12"', r2["reply"])
        self.assertIn("ninguno", r2["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_resumen_repetido_tres_veces(self):
        brain = tr.FakeBrain()
        r = rem_resumen(brain)
        r2, _ = tr.turno("Te paso el plomo", tr.llm("REM_CREATE", **LLM_RESUMEN), r["agent_state"], brain)
        self.assertIn("No te he entendido.", r2["reply"])  # R6, igual que antes
        self.assertNotIn('Di "sí"', r2["reply"])
        r3, _ = tr.turno("Te paso el plomo", tr.llm("REM_CREATE", **LLM_RESUMEN), r2["agent_state"], brain)
        self.assertIn('Di "sí" o "no"', r3["reply"])
        self.assertEqual(tr.estado(r3), "REM_CONFIRM")
        self.assertEqual(brain.creados, [])

    def test_franja_repetida(self):
        brain = tr.FakeBrain()
        r = rem_a_medias(brain)
        r2, _ = tr.turno("Pues eso", tr.llm(**dict(texto="regar", fecha="29-11-2026", hora="09:00")),
                         r["agent_state"], brain)
        self.assertIn('"de la mañana"', r2["reply"])

    def test_consulta_repetida_no_se_toca(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR])
        r1, _ = tr.turno("¿Qué recordatorios tengo?", tr.llm("REM_INFO_LIST"), brain=brain)
        r2, _ = tr.turno("¿Qué recordatorios tengo?", tr.llm("REM_INFO_LIST"), r1["agent_state"], brain)
        self.assertEqual(r2["reply"], r1["reply"])


if __name__ == "__main__":
    unittest.main()
