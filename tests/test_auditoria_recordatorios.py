"""Bugs de Recordatorios encontrados en la auditoría (Héctor, 2026-11-28).

Cada test falla con el código de antes del arreglo (salvo los que vigilan que lo que ya
funcionaba siga igual). AHORA fijo = sábado 28-11-2026 12:00 (ver test_recordatorios).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_recordatorios import ALARMA, REGAR, FakeBrain, estado, llm, turno  # noqa: E402
from Recordatorios import fechas  # noqa: E402


def reminder(r):
    return r["agent_state"]["ModelParms"]["Reminder"]


class HoraCorregidaTest(unittest.TestCase):
    """Al corregir la hora vale la corregida, no la primera que se dijo."""

    def test_no_a_las_3_de_la_tarde(self):
        r, _ = turno("recuérdame regar mañana a las 2, no, a las 3 de la tarde",
                     llm(texto="regar", fecha="29-11-2026", hora="15:00"))
        self.assertEqual(reminder(r)["Hora"], "15:00")  # antes 14:00

    def test_mejor_a_las_10_de_la_manana(self):
        r, _ = turno("mañana a las 9, no, mejor a las 10 de la mañana",
                     llm(texto="regar", fecha="29-11-2026", hora="10:00"))
        self.assertEqual(reminder(r)["Hora"], "10:00")  # antes 09:00

    def test_la_franja_de_la_correccion_manda(self):
        r, _ = turno("mañana a las 9 de la noche, no, a las 10 de la mañana",
                     llm(texto="regar", fecha="29-11-2026", hora="10:00"))
        self.assertEqual(reminder(r)["Hora"], "10:00")

    def test_sino(self):
        r, _ = turno("mañana no a las 2 sino a las 4 de la tarde",
                     llm(texto="regar", fecha="29-11-2026", hora="16:00"))
        self.assertEqual(reminder(r)["Hora"], "16:00")

    def test_un_no_que_no_corrige_ninguna_hora(self):
        # «a las 5 que no se me olvide la reunión de las 6»: la hora es la de las 5.
        r, _ = turno("recuérdame mañana a las 5 que no se me olvide la reunión de las 6",
                     llm(texto="no se me olvide la reunion de las 6", fecha="29-11-2026", hora="17:00"))
        self.assertIn("¿A las 5 de la mañana o de la tarde?", r["reply"])


class HoraSueltaTest(unittest.TestCase):
    """A «¿A qué hora?», un «5» suelto también pregunta mañana o tarde."""

    def sin_hora(self):
        r, b = turno("recuérdame regar mañana", llm(texto="regar", fecha="29-11-2026"))
        self.assertEqual(r["reply"], "[SIGO] ¿A qué hora?")
        return r, b

    def test_cinco(self):
        for frase in ("5", "cinco", "pues a las cinco", "la una y media"):
            r1, b = self.sin_hora()
            r2, _ = turno(frase, llm(texto="regar", fecha="29-11-2026", hora="05:00"), r1["agent_state"], b)
            self.assertEqual(estado(r2), "REM_CAPTURE", frase)
            self.assertIn("de la mañana o de la tarde", r2["reply"], frase)

    def test_hora_no_ambigua_no_pregunta(self):
        r1, b = self.sin_hora()
        r2, _ = turno("17", llm(texto="regar", fecha="29-11-2026", hora="17:00"), r1["agent_state"], b)
        self.assertEqual(estado(r2), "REM_CONFIRM")

    def test_respuesta_de_la_tarde(self):
        r1, b = self.sin_hora()
        r2, b = turno("5", llm(texto="regar", fecha="29-11-2026", hora="05:00"), r1["agent_state"], b)
        r3, _ = turno("de la tarde", llm(texto="regar", fecha="29-11-2026"), r2["agent_state"], b)
        self.assertEqual(reminder(r3)["Hora"], "17:00")


class MedianocheTest(unittest.TestCase):
    """Si el LLM repite 24:00 sobre la fecha ya movida, no se suma otro día."""

    def resumen(self):
        r, b = turno("recuérdame regar el viernes a las 12 de la noche",
                     llm(texto="regar", fecha="04-12-2026", hora="24:00"))
        self.assertEqual((reminder(r)["Fecha"], reminder(r)["Hora"]), ("05-12-2026", "00:00"))
        return r, b

    def test_si_con_24_repetido(self):
        r1, b = self.resumen()
        r2, b = turno("sí", llm(estado="REM_CREATE", texto="regar", fecha="05-12-2026", hora="24:00"),
                      r1["agent_state"], b)
        self.assertEqual(b.creados[0]["scheduled_at"], "2026-12-05 00:00")  # antes: sin crear, 06-12

    def test_si_con_la_fecha_original(self):
        r1, b = self.resumen()
        turno("sí", llm(estado="REM_CREATE", texto="regar", fecha="04-12-2026", hora="24:00"), r1["agent_state"], b)
        self.assertEqual(b.creados[0]["scheduled_at"], "2026-12-05 00:00")

    def test_otro_dia_nombrado_si_se_mueve(self):
        r1, b = self.resumen()
        r2, _ = turno("mejor el sábado a las 12 de la noche",
                      llm(texto="regar", fecha="05-12-2026", hora="24:00"), r1["agent_state"], b)
        self.assertEqual((reminder(r2)["Fecha"], reminder(r2)["Hora"]), ("06-12-2026", "00:00"))


class ParaNoEsDudaTest(unittest.TestCase):
    """«para» solo frena la creación si es la orden de parar."""

    def resumen(self):
        return turno("recuérdame regar mañana a las 10 de la mañana",
                     llm(texto="regar", fecha="29-11-2026", hora="10:00"))

    def test_si_crealo_para_manana(self):
        r1, b = self.resumen()
        turno("sí, créalo para mañana", llm(estado="REM_CREATE", texto="regar", fecha="29-11-2026", hora="10:00"),
              r1["agent_state"], b)
        self.assertEqual(len(b.creados), 1)  # antes: «Vale, no lo creo»

    def test_para_sigue_frenando(self):
        for frase in ("para", "vale, para", "sí... para, para", "para, no"):
            r1, b = self.resumen()
            r2, _ = turno(frase, llm(estado="REM_CREATE", texto="regar", fecha="29-11-2026", hora="10:00"),
                          r1["agent_state"], b)
            self.assertEqual(b.creados, [], frase)
            self.assertEqual(estado(r2), "REM_CAPTURE", frase)


class DespuesDeCancelarTest(unittest.TestCase):
    """Tras cancelar no se queda en REM_CANCEL; si falla, un «sí» lo reintenta."""

    def cancelar_12(self, brain):
        r1, brain = turno("cancela el recordatorio 12", llm(estado="REM_CANCEL"), None, brain)
        r2, brain = turno("sí", llm(estado="REM_CANCEL"), r1["agent_state"], brain)
        return r2, brain

    def test_el_5_luego_es_un_dia(self):
        r2, brain = self.cancelar_12(FakeBrain(pendientes=[REGAR, ALARMA]))
        self.assertEqual(brain.cancelados, ["12"])
        self.assertEqual(estado(r2), "REM_WAITING_REQUEST")
        r3, _ = turno("el 5", llm(fecha="05-12-2026"), r2["agent_state"], brain)
        self.assertNotIn("No encuentro el recordatorio 5", r3["reply"])
        self.assertEqual(reminder(r3)["Fecha"], "05-12-2026")

    def test_fallo_y_reintento(self):
        brain = FakeBrain(pendientes=[REGAR], falla_cancel=True)
        r2, brain = self.cancelar_12(brain)
        self.assertIn("¿Lo intento otra vez?", r2["reply"])
        brain.falla_cancel = False
        r3, brain = turno("sí", llm(estado="REM_CANCEL"), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])
        self.assertIn("Cancelado", r3["reply"])

    def test_sin_pendientes(self):
        r, _ = turno("cancela el recordatorio", llm(estado="REM_CANCEL"), None, FakeBrain())
        self.assertEqual(r["reply"], "[INFO] No tienes recordatorios pendientes.")
        self.assertEqual(estado(r), "REM_WAITING_REQUEST")


class CancelaEsteRecordatorioTest(unittest.TestCase):
    """«No, cancela este recordatorio» con uno a medias = no crearlo y salir."""

    def resumen(self, brain):
        return turno("recuérdame regar mañana a las 10 de la mañana",
                     llm(texto="regar", fecha="29-11-2026", hora="10:00"), None, brain)

    def test_sale_sin_crear(self):
        brain = FakeBrain(pendientes=[REGAR])
        r1, brain = self.resumen(brain)
        r2, brain = turno("no, cancela este recordatorio",
                          llm(estado="REM_EXIT", texto="regar", fecha="29-11-2026", hora="10:00"),
                          r1["agent_state"], brain)
        self.assertTrue(r2["delete_conversation"])
        self.assertEqual((brain.creados, brain.cancelados), ([], []))

    def test_cancelar_otro_por_numero_sigue_igual(self):
        brain = FakeBrain(pendientes=[REGAR])
        r1, brain = self.resumen(brain)
        r2, _ = turno("cancela el recordatorio 12", llm(estado="REM_CANCEL", texto="regar",
                                                         fecha="29-11-2026", hora="10:00"),
                      r1["agent_state"], brain)
        self.assertEqual(estado(r2), "REM_CANCEL")
        self.assertIn("¿Cancelo el #12", r2["reply"])


class RelativoDentroDelMensajeTest(unittest.TestCase):
    """Bug de la rama eric (lo arregló Eric en 61ee7df): «en 20 minutos» dentro del aviso no
    pisa la fecha y la hora dichas. Son los dos casos exactos del informe de la auditoría."""

    def test_el_camion_llega_en_20_minutos(self):
        r, _ = turno("recuérdame mañana a las 9 de la mañana que el camión llega en 20 minutos",
                     llm(texto="el camión llega en 20 minutos", fecha="29-11-2026", hora="09:00"))
        self.assertEqual((reminder(r)["Fecha"], reminder(r)["Hora"]), ("29-11-2026", "09:00"))

    def test_en_dos_horas_de_antelacion(self):
        r, _ = turno("recuérdame el lunes a las 10 de la mañana sacar el pienso en dos horas de antelación",
                     llm(texto="sacar el pienso", fecha="30-11-2026", hora="10:00"))
        self.assertEqual((reminder(r)["Fecha"], reminder(r)["Hora"]), ("30-11-2026", "10:00"))

    def test_relativo_de_verdad_sigue_funcionando(self):
        r, _ = turno("recuérdame regar en 10 minutos", llm(texto="regar", fecha="28-11-2026", hora="12:30"))
        self.assertEqual((reminder(r)["Fecha"], reminder(r)["Hora"]), ("28-11-2026", "12:10"))


class TiempoRelativoTest(unittest.TestCase):
    """«y cuarto» y «tres cuartos» también cuentan."""

    def test_fracciones(self):
        casos = {
            "en una hora y cuarto": 75,  # antes 60
            "dentro de hora y cuarto": 75,  # antes None
            "en 2 horas y cuarto": 135,  # antes 120
            "en tres cuartos de hora": 45,  # antes None
            "en dos horas y tres cuartos": 165,
            "en 2 horas y media": 150,
            "en una hora y media": 90,
            "en hora y media": 90,
            "en media hora": 30,
            "en un cuarto de hora": 15,
            "en una hora": 60,
        }
        for texto, minutos in casos.items():
            self.assertEqual(fechas.minutos_relativos(texto), minutos, texto)


class AlarmasSinTextoTest(unittest.TestCase):
    """Otra alarma sin texto ese día, a otra hora: se avisa, pero no es «otro igual»."""

    def resumen(self, hora, brain):
        # La frase dice la hora: una hora que el usuario no dice no vale (F2-13).
        return turno(f"pon una alarma el lunes a las {hora} de la mañana", llm(fecha="30-11-2026", hora=hora),
                     None, brain)

    def test_otra_hora_no_es_igual(self):
        r, _ = self.resumen("08:00", FakeBrain(pendientes=[ALARMA]))  # ALARMA: 30/11 07:30
        self.assertIn('ya tienes "alarma"', r["reply"])  # el aviso de Eric se mantiene
        self.assertIn("a otra hora", r["reply"])
        self.assertNotIn("otro igual", r["reply"] + r["voice_reply"])  # antes: «¿Creo otro igual?»
        self.assertTrue(r["reply"].endswith("¿La pongo también?"))

    def test_misma_hora_si_es_duplicado(self):
        r, _ = self.resumen("07:30", FakeBrain(pendientes=[ALARMA]))
        self.assertTrue(r["reply"].endswith("¿Creo otro igual?"))

    def test_si_la_crea(self):
        brain = FakeBrain(pendientes=[ALARMA])
        r1, brain = self.resumen("08:00", brain)
        turno("sí", llm(estado="REM_CREATE", fecha="30-11-2026", hora="08:00"), r1["agent_state"], brain)
        self.assertEqual(brain.creados, [{"text": "", "scheduled_at": "2026-11-30 08:00", "tone": "tono1"}])


class VariasHorasTest(unittest.TestCase):
    """«a las 2 vacas» dentro del aviso no es otro recordatorio."""

    def test_hora_dentro_del_texto(self):
        r, _ = turno("recuérdame mañana a las 15 dar de comer a las 2 vacas",
                     llm(texto="dar de comer a las 2 vacas", fecha="29-11-2026", hora="15:00"))
        self.assertNotIn("Creo uno cada vez", r["reply"])

    def test_dos_horas_de_verdad_sigue_avisando(self):
        r, _ = turno("recuérdame regar mañana a las 17 y a las 20",
                     llm(texto="regar", fecha="29-11-2026", hora="17:00"))
        self.assertIn("Creo uno cada vez", r["reply"])


if __name__ == "__main__":
    unittest.main()
