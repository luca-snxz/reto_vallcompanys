"""Tests del agente Recordatorios (sin LLM ni Brain reales).

Ejecutar desde la raíz del repo:
    python -m unittest tests.test_recordatorios -v
"""

import copy
import sys
import unittest
from datetime import date, datetime, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Recordatorios import fechas  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402

AHORA = datetime(2026, 11, 28, 12, 0)


class FakeBrain:
    def __init__(self, falla=False):
        self.falla = falla
        self.creados = []

    def create_reminder(self, text, scheduled_at, tone="tono1", metadata=None):
        if self.falla:
            raise RuntimeError("Brain caído")
        self.creados.append({"text": text, "scheduled_at": scheduled_at, "tone": tone})
        return {"reminder": {"reminder_id": "42", "text": text,
                             "scheduled_at": scheduled_at, "tone": tone, "status": "pending"}}

    def api(self):
        return {"create_reminder": self.create_reminder,
                "list_reminders": lambda **k: {"count": 0, "reminders": []},
                "cancel_reminder": lambda reminder_id: {"updated": True, "reminder": {}}}


class AgenteFijo(ReminderAgent):
    def ahora(self):
        return AHORA


def llm(estado="REM_CAPTURE", texto="", fecha="", hora="", tono="tono1", msg=""):
    return {
        "ModelName": "Recordatorios",
        "ModelParms": {
            "Estado": estado,
            "Validado": "Si",  # el código no debe fiarse de esto
            "Reminder": {"ReminderId": "", "Texto": texto, "Fecha": fecha,
                         "Hora": hora, "Tono": tono},
        },
        "Message_text": msg,
        "Message_voice": msg,
    }


def turno(user_text, respuesta_llm, estado_previo=None, brain=None):
    """Simula lo que hace app.py en cada mensaje."""
    brain = brain or FakeBrain()
    agente = AgenteFijo({"user_text": user_text, "previous_state": estado_previo}, brain.api())
    agente.set_llm_response(copy.deepcopy(respuesta_llm))
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result(), brain


def estado(resultado):
    return resultado["agent_state"]["ModelParms"]["Estado"]


class TestFechas(unittest.TestCase):
    def test_formatos_fecha(self):
        hoy = date(2026, 11, 28)
        self.assertEqual(fechas.parse_fecha("20-08-2027", hoy), date(2027, 8, 20))
        self.assertEqual(fechas.parse_fecha("20/08/2027", hoy), date(2027, 8, 20))
        self.assertEqual(fechas.parse_fecha("2027-08-20", hoy), date(2027, 8, 20))
        self.assertEqual(fechas.parse_fecha("5-1-27", hoy), date(2027, 1, 5))

    def test_fecha_sin_anio_pasa_al_siguiente_si_ya_paso(self):
        hoy = date(2026, 11, 28)
        self.assertEqual(fechas.parse_fecha("05-01", hoy), date(2027, 1, 5))
        self.assertEqual(fechas.parse_fecha("20-12", hoy), date(2026, 12, 20))

    def test_fechas_imposibles(self):
        for valor in ("31-02-2027", "29-02-2027", "00-05-2027", "12-13-2027", "mañana", "", None):
            self.assertIsNone(fechas.parse_fecha(valor), valor)
        self.assertEqual(fechas.parse_fecha("29-02-2028"), date(2028, 2, 29))

    def test_horas(self):
        self.assertEqual(fechas.parse_hora("09:30"), time(9, 30))
        self.assertEqual(fechas.parse_hora("9:05"), time(9, 5))
        self.assertEqual(fechas.parse_hora("21.15"), time(21, 15))
        self.assertEqual(fechas.parse_hora("10h"), time(10, 0))
        self.assertEqual(fechas.parse_hora("10:00:00"), time(10, 0))
        for valor in ("25:00", "10:60", "abc", "", None):
            self.assertIsNone(fechas.parse_hora(valor), valor)

    def test_tonos(self):
        self.assertEqual(fechas.normalizar_tono("tono2"), "tono2")
        self.assertEqual(fechas.normalizar_tono("Tono 3"), "tono3")
        self.assertEqual(fechas.normalizar_tono("dos"), "tono2")
        for valor in ("tono4", "", None, "rock"):
            self.assertEqual(fechas.normalizar_tono(valor), "tono1", valor)

    def test_scheduled_at(self):
        self.assertEqual(fechas.a_scheduled_at(datetime(2027, 8, 20, 9, 5)), "2027-08-20 09:05")


class TestAgente(unittest.TestCase):
    def test_flujo_completo_crea_tras_confirmar(self):
        r1, _ = turno("recuérdame reunión el 20-08-2027 a las 15:00",
                      llm("REM_CREATE", "Reunión", "20-08-2027", "15:00"))
        # Aunque el LLM diga REM_CREATE, primero hay que confirmar.
        self.assertEqual(estado(r1), "REM_CONFIRM")
        self.assertIn("¿Lo creo?", r1["reply"])

        r2, brain = turno("sí", llm("REM_CREATE", "Reunión", "20-08-2027", "15:00"),
                          r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CREATE")
        self.assertEqual(brain.creados, [{"text": "Reunión",
                                          "scheduled_at": "2027-08-20 15:00", "tone": "tono1"}])
        self.assertEqual(r2["agent_state"]["ModelParms"]["Reminder"]["ReminderId"], "42")
        self.assertTrue(r2["delete_conversation"])
        self.assertIn("creado", r2["reply"])

    def test_alarma_sin_texto(self):
        r1, _ = turno("avísame el 20-08-2027 a las 10:00", llm(fecha="20-08-2027", hora="10:00"))
        self.assertEqual(estado(r1), "REM_CONFIRM")
        r2, brain = turno("vale", llm("REM_CAPTURE", "", "20-08-2027", "10:00"), r1["agent_state"])
        self.assertEqual(brain.creados[0]["text"], "")
        self.assertEqual(brain.creados[0]["scheduled_at"], "2027-08-20 10:00")

    def test_falta_hora(self):
        r, brain = turno("recuérdame regar mañana", llm(texto="regar", fecha="29-11-2026"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("hora", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_falta_fecha(self):
        r, _ = turno("a las 9", llm(hora="09:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("día", r["reply"])

    def test_fecha_imposible(self):
        r, _ = turno("el 31 de febrero a las 9", llm(fecha="31-02-2027", hora="09:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("no existe", r["reply"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Validado"], "No")

    def test_hora_imposible(self):
        r, _ = turno("a las 25", llm(fecha="20-08-2027", hora="25:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("no es válida", r["reply"])

    def test_pasado_rechazado(self):
        r, _ = turno("ayer a las 9", llm(fecha="27-11-2026", hora="09:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("ya ha pasado", r["reply"])
        r, _ = turno("hoy a las 11", llm(fecha="28-11-2026", hora="11:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")

    def test_pasado_al_crear_no_crea(self):
        previo = llm("REM_CONFIRM", "x", "28-11-2026", "11:00")
        r, brain = turno("sí", llm("REM_CREATE", "x", "28-11-2026", "11:00"), previo)
        self.assertNotEqual(estado(r), "REM_CREATE")
        self.assertEqual(brain.creados, [])

    def test_tono_invalido_pasa_a_tono1(self):
        r, _ = turno("con tono 7", llm(fecha="20-08-2027", hora="10:00", tono="tono7"))
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Tono"], "tono1")
        r, _ = turno("tono 3", llm(fecha="20-08-2027", hora="10:00", tono="tono 3"))
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Tono"], "tono3")

    def test_correccion_en_confirmacion_vuelve_a_confirmar(self):
        r1, _ = turno("x", llm(texto="regar", fecha="20-08-2027", hora="10:00"))
        r2, brain = turno("sí, pero a las 11", llm("REM_CREATE", "regar", "20-08-2027", "11:00"),
                          r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertIn("11:00", r2["reply"])
        self.assertEqual(brain.creados, [])

    def test_no_en_confirmacion_no_crea(self):
        r1, _ = turno("x", llm(texto="regar", fecha="20-08-2027", hora="10:00"))
        r2, brain = turno("no", llm("REM_CREATE", "regar", "20-08-2027", "10:00"), r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CAPTURE")
        self.assertEqual(brain.creados, [])

    def test_crear_sin_confirmacion_previa_no_crea(self):
        previo = llm("REM_CAPTURE", "regar", "20-08-2027", "10:00")
        r, brain = turno("sí", llm("REM_CREATE", "regar", "20-08-2027", "10:00"), previo)
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(brain.creados, [])

    def test_error_de_brain_no_anuncia_exito(self):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "10:00")
        r, brain = turno("sí", llm("REM_CREATE", "regar", "20-08-2027", "10:00"), previo,
                         FakeBrain(falla=True))
        self.assertNotIn("creado", r["reply"].lower())
        self.assertFalse(r["delete_conversation"])
        self.assertEqual(estado(r), "REM_CONFIRM")

    def test_salir_en_cualquier_momento(self):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "10:00")
        for frase, estado_llm in (("salir", "REM_CONFIRM"), ("cancelar", "REM_CAPTURE"),
                                  ("terminar", "REM_CAPTURE"), ("me voy", "REM_EXIT")):
            r, brain = turno(frase, llm(estado_llm, "regar", "20-08-2027", "10:00"), previo)
            self.assertEqual(estado(r), "REM_EXIT", frase)
            self.assertTrue(r["delete_conversation"], frase)
            self.assertEqual(brain.creados, [])

    def test_saludo_queda_en_espera(self):
        r, _ = turno("hola", llm("REM_WAITING_REQUEST", msg="Hola, ¿qué recordatorio?"))
        self.assertEqual(estado(r), "REM_WAITING_REQUEST")
        self.assertFalse(r["delete_conversation"])

    def test_respuesta_llm_rota_no_rompe(self):
        r, brain = turno("hola", "esto no es json")
        self.assertEqual(r["agent_state"]["ModelName"], "Recordatorios")
        self.assertEqual(brain.creados, [])

    def test_campos_que_faltan_se_toman_del_estado_previo(self):
        previo = llm("REM_CAPTURE", "regar", "20-08-2027", "")
        respuesta = llm("REM_CAPTURE", hora="10:00")
        del respuesta["ModelParms"]["Reminder"]["Texto"]
        del respuesta["ModelParms"]["Reminder"]["Fecha"]
        r, _ = turno("a las 10", respuesta, previo)
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Texto"], "regar")


if __name__ == "__main__":
    unittest.main()
