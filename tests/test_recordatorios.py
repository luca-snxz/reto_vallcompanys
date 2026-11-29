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
    def __init__(self, falla=False, pendientes=None, falla_lista=False, cancel_updated=True,
                 falla_cancel=False):
        self.falla = falla
        self.creados = []
        self.pendientes = list(pendientes or [])
        self.falla_lista = falla_lista
        self.cancel_updated = cancel_updated
        self.falla_cancel = falla_cancel
        self.cancelados = []
        self.listados = []

    def create_reminder(self, text, scheduled_at, tone="tono1", metadata=None):
        if self.falla:
            raise RuntimeError("Brain caído")
        self.creados.append({"text": text, "scheduled_at": scheduled_at, "tone": tone})
        return {"reminder": {"reminder_id": "42", "text": text,
                             "scheduled_at": scheduled_at, "tone": tone, "status": "pending"}}

    def list_reminders(self, include_closed=False, limit=10):
        self.listados.append({"include_closed": include_closed, "limit": limit})
        if self.falla_lista:
            raise RuntimeError("Brain caído")
        return {"count": len(self.pendientes), "reminders": self.pendientes[:limit]}

    def cancel_reminder(self, reminder_id):
        if self.falla_cancel:
            raise RuntimeError("Brain caído")
        self.cancelados.append(str(reminder_id))
        return {"updated": self.cancel_updated, "reminder": {"reminder_id": str(reminder_id)}}

    def api(self):
        return {"create_reminder": self.create_reminder,
                "list_reminders": self.list_reminders,
                "cancel_reminder": self.cancel_reminder}


def pendiente(rid, texto, cuando):
    return {"reminder_id": str(rid), "device_id": "raton8", "text": texto,
            "scheduled_at": cuando, "status": "pending", "shown_at": None,
            "dismissed_at": None, "tone": "tono1"}


REGAR = pendiente(12, "regar", "2026-11-29T09:00:00")
ALARMA = pendiente(13, "", "2026-11-30T07:30:00")
VACUNAR = pendiente(14, "vacunar cerdas", "2026-12-05T17:00:00")
REGAR_HUERTO = pendiente(15, "regar huerto", "2026-12-06T18:00:00")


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
        self.assertEqual(brain.creados, [{"text": "Reunión",
                                          "scheduled_at": "2027-08-20 15:00", "tone": "tono1"}])
        # Sigue abierta tras crear, con el estado vacío (decisión 2026-11-29-no-cerrar-tras-crear).
        self.assertEqual(estado(r2), "REM_WAITING_REQUEST")
        self.assertEqual(r2["agent_state"]["ModelParms"]["UltimoCreado"]["ReminderId"], "42")
        self.assertFalse(r2["delete_conversation"])
        self.assertIn("creado", r2["reply"])
        self.assertIn("¿Algo más?", r2["reply"])

    def test_alarma_sin_texto(self):
        r1, _ = turno("avísame el 20-08-2027 a las 10 de la mañana", llm(fecha="20-08-2027", hora="10:00"))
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
        r, _ = turno("a las 21", llm(hora="21:00"))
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
        r, _ = turno("ayer a las 9 de la mañana", llm(fecha="27-11-2026", hora="09:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("ya ha pasado", r["reply"])
        r, _ = turno("hoy a las 11 de la mañana", llm(fecha="28-11-2026", hora="11:00"))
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
        r2, brain = turno("sí, pero a las 11 de la mañana", llm("REM_CREATE", "regar", "20-08-2027", "11:00"),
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

    def test_salud_sola_es_salir(self):
        # Reloj real (29/11): Brain transcribió «salir» como «Salud.».
        r, brain = turno("Salud.", llm("REM_WAITING_REQUEST", msg="Hola, ¿qué recordatorio?"))
        self.assertEqual(estado(r), "REM_EXIT")
        self.assertTrue(r["delete_conversation"])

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
        r, _ = turno("a las 10 de la mañana", respuesta, previo)
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Texto"], "regar")


class TestFranjaHoraria(unittest.TestCase):
    """«a las 2»: el código pregunta si es de la mañana o de la tarde."""

    def test_deteccion_en_texto(self):
        n = lambda t: fechas.quitar_acentos(t)  # noqa: E731
        self.assertEqual(fechas.hora_dicha(n("ponme regar a las 2")), 2)
        self.assertEqual(fechas.hora_dicha(n("a la una y media")), 1)
        self.assertEqual(fechas.hora_dicha(n("para las dos")), 2)
        self.assertEqual(fechas.hora_dicha(n("a las 20")), 20)
        self.assertIsNone(fechas.hora_dicha(n("en 2 horas")))
        self.assertIsNone(fechas.hora_dicha(n("riega las 2 parcelas")))
        self.assertEqual(fechas.franja(n("mañana a las 2"), estricta=True), None)
        self.assertEqual(fechas.franja(n("a las 2 de la mañana"), estricta=True), "am")
        self.assertEqual(fechas.franja(n("mañana por la tarde a las 2"), estricta=True), "pm")
        self.assertEqual(fechas.aplicar_franja("02:30", "pm"), "14:30")
        self.assertEqual(fechas.aplicar_franja("08:00", "am"), "08:00")

    def preguntar(self, frase, hora_llm, fecha="20-08-2027"):
        r, _ = turno(frase, llm(texto="regar", fecha=fecha, hora=hora_llm))
        self.assertEqual(estado(r), "REM_CAPTURE", frase)
        self.assertIn("de la mañana o de la tarde", r["reply"], frase)
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], "")
        return r

    def test_pregunta_si_la_hora_es_ambigua(self):
        # Da igual lo que haya elegido el LLM: el código pregunta.
        self.preguntar("ponme regar el 20 de agosto de 2027 a las 2", "02:00")
        self.preguntar("ponme regar el 20 de agosto de 2027 a las 2", "14:00")
        self.preguntar("regar el 20 de agosto de 2027 a las dos", "14:00")
        # «mañana» suelto es el día siguiente, no la franja.
        self.preguntar("regar mañana a las 9", "09:00", fecha="29-11-2026")

    def test_responde_tarde(self):
        r1 = self.preguntar("regar el 20 de agosto de 2027 a las 2", "02:00")
        self.assertIn("¿A las 2 ", r1["reply"])
        r2, brain = turno("de la tarde", llm(texto="regar", fecha="20-08-2027", hora=""),
                          r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertEqual(r2["agent_state"]["ModelParms"]["Reminder"]["Hora"], "14:00")
        self.assertNotIn("PendienteHora", r2["agent_state"]["ModelParms"])
        self.assertEqual(brain.creados, [])

    def test_responde_manana_no_cambia_el_dia(self):
        r1 = self.preguntar("regar el 20 de agosto de 2027 a las 8 y media", "20:30")
        self.assertIn("8:30", r1["reply"])
        # El LLM confunde «de la mañana» con «mañana» y cambia la fecha: el código la mantiene.
        r2, _ = turno("de la mañana", llm(texto="regar", fecha="29-11-2026", hora="08:30"),
                      r1["agent_state"])
        rem = r2["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("20-08-2027", "08:30"))
        self.assertEqual(estado(r2), "REM_CONFIRM")

    def test_franja_dicha_se_aplica_aunque_el_llm_falle(self):
        r, _ = turno("regar el 20 de agosto de 2027 a las 2 de la tarde",
                     llm(texto="regar", fecha="20-08-2027", hora="02:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], "14:00")

    def test_horas_no_ambiguas_no_preguntan(self):
        for frase, hora in (("a las 14", "14:00"), ("a las 21", "21:00"),
                            ("a las 12 del mediodía", "12:00"), ("a las 9 de la noche", "21:00")):
            r, _ = turno(f"regar el 20 de agosto de 2027 {frase}",
                         llm(texto="regar", fecha="20-08-2027", hora=hora))
            self.assertEqual(estado(r), "REM_CONFIRM", frase)
            self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], hora, frase)

    def test_pendiente_y_da_otra_hora_clara(self):
        r1 = self.preguntar("regar el 20 de agosto de 2027 a las 2", "02:00")
        r2, _ = turno("mejor a las 15", llm(texto="regar", fecha="20-08-2027", hora="15:00"),
                      r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertEqual(r2["agent_state"]["ModelParms"]["Reminder"]["Hora"], "15:00")

    def test_pendiente_y_no_contesta_sigue_preguntando(self):
        r1 = self.preguntar("regar el 20 de agosto de 2027 a las 2", "02:00")
        r2, _ = turno("eh?", llm(texto="regar", fecha="20-08-2027", hora="02:00"), r1["agent_state"])
        self.assertIn("de la mañana o de la tarde", r2["reply"])

    def test_pendiente_y_salir(self):
        r1 = self.preguntar("regar el 20 de agosto de 2027 a las 2", "02:00")
        r2, _ = turno("salir", llm(texto="regar", fecha="20-08-2027"), r1["agent_state"])
        self.assertEqual(estado(r2), "REM_EXIT")
        self.assertTrue(r2["delete_conversation"])

    def test_fecha_imposible_se_avisa_antes(self):
        r, _ = turno("regar el 31 de febrero a las 2",
                     llm(texto="regar", fecha="31-02-2027", hora="02:00"))
        self.assertIn("no existe", r["reply"])
        self.assertEqual(r["agent_state"]["ModelParms"]["PendienteHora"], "02:00")


class TestArreglosPruebasReales(unittest.TestCase):
    """Fallos encontrados probando con el LLM real (2026-11-28)."""

    def confirmar(self, frase_usuario, estado_llm="REM_CREATE"):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "17:00")
        return turno(frase_usuario, llm(estado_llm, "regar", "20-08-2027", "17:00"), previo)

    def test_dudas_en_confirmacion_no_crean(self):
        for frase in ("vale, no, espera", "ok mejor no", "sí... espera un momento",
                      "vale pero cámbialo", "venga, para", "claro que no"):
            r, brain = self.confirmar(frase)
            self.assertEqual(brain.creados, [], frase)
            self.assertNotEqual(estado(r), "REM_CREATE", frase)

    def test_confirmaciones_claras_crean(self):
        for frase in ("sí", "vale", "sí, créalo", "ok perfecto", "venga dale", "confirmo"):
            r, brain = self.confirmar(frase)
            self.assertEqual(len(brain.creados), 1, frase)

    def test_medianoche_es_fin_del_dia(self):
        # «el viernes 4 a las 12 de la noche» -> sábado 5 a las 00:00
        r, _ = turno("recuérdame algo el viernes a las 12 de la noche",
                     llm(texto="algo", fecha="04-12-2026", hora="24:00"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("05-12-2026", "00:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        # Y al confirmar (el LLM copia el estado previo) se crea esa misma hora.
        r2, brain = turno("sí", llm("REM_CREATE", "algo", "05-12-2026", "00:00"), r["agent_state"])
        self.assertEqual(brain.creados[0]["scheduled_at"], "2026-12-05 00:00")

    def test_medianoche_si_el_llm_repite_24(self):
        r, _ = turno("recuérdame algo el viernes a las 12 de la noche",
                     llm(texto="algo", fecha="04-12-2026", hora="24:00"))
        r2, brain = turno("sí", llm("REM_CREATE", "algo", "04-12-2026", "24:00"), r["agent_state"])
        self.assertEqual(brain.creados[0]["scheduled_at"], "2026-12-05 00:00")

    def test_hora_sin_a_las_tambien_pregunta_franja(self):
        n = lambda t: fechas.quitar_acentos(t).replace(",", "")  # noqa: E731
        self.assertEqual(fechas.hora_dicha(n("recuérdame regar mañana, las 9")), 9)
        self.assertEqual(fechas.hora_dicha(n("recuérdame regar mañana 9:00")), 9)
        self.assertEqual(fechas.hora_dicha(n("regar las 8 y media")), 8)
        self.assertIsNone(fechas.hora_dicha(n("riega las 2 parcelas mañana")))
        for frase in ("recuérdame regar el 20 de agosto de 2027, las 9",
                      "recuérdame regar el 20 de agosto de 2027 9:00"):
            r, _ = turno(frase, llm(texto="regar", fecha="20-08-2027", hora="09:00"))
            self.assertIn("de la mañana o de la tarde", r["reply"], frase)

    def test_dos_recordatorios_en_una_frase_avisa(self):
        r, _ = turno("recuérdame regar a las 17 y comer a las 20 el 20 de agosto de 2027",
                     llm(texto="regar", fecha="20-08-2027", hora="17:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertIn("uno cada vez", r["reply"])

    def test_correccion_de_hora_no_es_dos_recordatorios(self):
        n = fechas.quitar_acentos
        self.assertFalse(fechas.varias_horas(n("no a las 17 sino a las 18")))
        self.assertFalse(fechas.varias_horas(n("mejor a las 18 en vez de a las 17")))
        self.assertTrue(fechas.varias_horas(n("regar a las 17 y comer a las 20")))


class TestDiaSinMes(unittest.TestCase):
    """«para el 1»: el código pone la próxima vez que llega ese día (criterio de la
    organización en PedidoPienso: mes actual; si ya ha pasado, la siguiente ocurrencia)."""

    def test_deteccion(self):
        n = lambda t: fechas.quitar_acentos(t).replace(",", "")  # noqa: E731
        d = lambda t, suelto=False: fechas.dia_sin_mes(n(t), n(t), suelto)  # noqa: E731
        self.assertEqual(d("para el 1"), 1)
        self.assertEqual(d("recuérdame regar el día 5 a las 17"), 5)
        self.assertEqual(d("el primero"), 1)
        self.assertEqual(d("1", suelto=True), 1)
        self.assertIsNone(d("1"))                              # número suelto sin contexto
        self.assertIsNone(d("el 1 de diciembre"))
        self.assertIsNone(d("el 1 del mes que viene"))
        self.assertIsNone(d("el 20/08/2027 a las 17"))
        self.assertIsNone(d("mañana a las 2"))
        self.assertIsNone(d("el viernes a las 2"))
        self.assertIsNone(d("dentro de 3 días"))
        self.assertIsNone(d("regar a las 2"))                  # una hora no es un día
        self.assertIsNone(d("con el tono 1"))

    def test_proximo_dia(self):
        hoy = date(2026, 11, 28)
        self.assertEqual(fechas.proximo_dia(1, hoy), "01-12-2026")   # el 1 de nov ya pasó
        self.assertEqual(fechas.proximo_dia(30, hoy), "30-11-2026")  # este mes todavía
        self.assertEqual(fechas.proximo_dia(28, hoy), "28-11-2026")  # hoy cuenta
        self.assertEqual(fechas.proximo_dia(31, hoy), "31-12-2026")  # noviembre no tiene 31
        self.assertEqual(fechas.proximo_dia(5, date(2026, 12, 20)), "05-01-2027")
        self.assertEqual(fechas.proximo_dia(30, date(2027, 2, 1)), "30-03-2027")

    def test_caso_real_de_eric(self):
        # «recuerda regar a las 2» -> «de la tarde» -> «1»: el LLM no entendía el «1».
        r1, _ = turno("recuerda regar a las 2", llm(texto="regar", hora="02:00"))
        self.assertIn("de la mañana o de la tarde", r1["reply"])
        r2, _ = turno("de la tarde", llm(texto="regar"), r1["agent_state"])
        self.assertIn("día", r2["reply"])
        r3, _ = turno("1", llm(texto="regar", hora="14:00"), r2["agent_state"])
        self.assertEqual(estado(r3), "REM_CONFIRM")
        rem = r3["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("01-12-2026", "14:00"))
        self.assertIn("01/12/2026", r3["reply"])  # el usuario ve la fecha antes de confirmar

    def test_el_codigo_manda_aunque_el_llm_ponga_otro_mes(self):
        previo = llm("REM_CAPTURE", "regar", "", "14:00")
        r, _ = turno("para el 1", llm(texto="regar", fecha="01-03-2027", hora="14:00"), previo)
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "01-12-2026")

    def test_dia_que_no_existe_este_mes(self):
        r, _ = turno("recuérdame algo el 31 a las 17", llm(texto="algo", hora="17:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "31-12-2026")

    def test_dia_y_franja(self):
        r1, _ = turno("recuérdame regar el 1 a las 2", llm(texto="regar", hora="02:00"))
        self.assertIn("de la mañana o de la tarde", r1["reply"])
        r2, _ = turno("por la tarde", llm(texto="regar", fecha="01-12-2026"), r1["agent_state"])
        rem = r2["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("01-12-2026", "14:00"))

    def test_con_mes_se_usa_el_del_usuario(self):
        r, _ = turno("recuérdame regar el 1 de marzo a las 17",
                     llm(texto="regar", fecha="01-03-2027", hora="17:00"))
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "01-03-2027")

    def test_corregir_solo_el_dia_mantiene_el_mes(self):
        # Revisión de Luca: «el 5 de enero» -> resumen 05/01/2027 -> «no, el 6» daba 06/12/2026.
        r1, _ = turno("recuérdame regar el 5 de enero a las 9 de la mañana",
                      llm(texto="regar", fecha="05-01-2027", hora="09:00"))
        self.assertEqual(r1["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "05-01-2027")
        for frase, hora_llm, hora in (("no, el 6", "09:00", "09:00"),
                                      ("cámbialo al día 6", "09:00", "09:00"),
                                      ("mejor el 6 a las 18", "18:00", "18:00")):
            r2, brain = turno(frase, llm(texto="regar", fecha="06-01-2027", hora=hora_llm),
                              r1["agent_state"])
            rem = r2["agent_state"]["ModelParms"]["Reminder"]
            self.assertEqual((rem["Fecha"], rem["Hora"]), ("06-01-2027", hora), frase)
            self.assertEqual(estado(r2), "REM_CONFIRM", frase)
            self.assertEqual(brain.creados, [], frase)

    def test_corregir_dia_que_no_existe_en_ese_mes(self):
        # 30 de enero -> «el 31»: existe en enero, se queda en enero.
        previo = llm("REM_CONFIRM", "regar", "30-01-2027", "17:00")
        r, _ = turno("mejor el 31", llm(texto="regar", fecha="31-01-2027", hora="17:00"), previo)
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "31-01-2027")
        # 5 de febrero -> «el 30»: febrero no tiene 30 -> el siguiente 30 desde febrero.
        previo = llm("REM_CONFIRM", "regar", "05-02-2027", "17:00")
        r, _ = turno("mejor el 30", llm(texto="regar", fecha="30-02-2027", hora="17:00"), previo)
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "30-03-2027")
        # 29 de noviembre (este mes) -> «el 2»: el 2 de noviembre ya pasó -> 2 de diciembre.
        previo = llm("REM_CONFIRM", "regar", "29-11-2026", "17:00")
        r, _ = turno("mejor el 2", llm(texto="regar", fecha="02-11-2026", hora="17:00"), previo)
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "02-12-2026")

    def test_hoy_con_hora_pasada_avisa(self):
        # «el 28» es hoy; a las 11 ya ha pasado (son las 12): se avisa, no se inventa otro mes.
        r, _ = turno("recuérdame algo el 28 a las 11 de la mañana",
                     llm(texto="algo", hora="11:00"))
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertIn("ya ha pasado", r["reply"])


class TestNoEsSalir(unittest.TestCase):
    """Con el LLM real, «no» al resumen llegaba como REM_EXIT y se salía del agente."""

    def test_no_al_resumen_pregunta_que_cambiar(self):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "17:00")
        for frase in ("no", "claro que no", "ok mejor no", "no, espera"):
            r, brain = turno(frase, llm("REM_EXIT", "regar", "20-08-2027", "17:00",
                                        msg="Hasta luego."), previo)
            self.assertEqual(estado(r), "REM_CAPTURE", frase)
            self.assertFalse(r["delete_conversation"], frase)
            self.assertIn("Qué quieres cambiar", r["reply"], frase)
            self.assertEqual(brain.creados, [], frase)
            # Los datos se conservan para poder corregir solo lo necesario.
            self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Texto"], "regar")

    def test_no_y_salir_si_sale(self):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "17:00")
        for frase in ("no, quiero salir", "no, adiós", "no gracias, terminar",
                      # Revisión de Luca: en main salían y con b40fce1 dejaron de salir.
                      "no, cancela", "no, cancélalo", "no, déjalo", "déjalo, no quiero nada",
                      "olvídalo, no hace falta", "no quiero ningún recordatorio"):
            r, _ = turno(frase, llm("REM_EXIT", "regar", "20-08-2027", "17:00"), previo)
            self.assertEqual(estado(r), "REM_EXIT", frase)
            self.assertTrue(r["delete_conversation"], frase)

    def test_no_sin_recordatorio_no_dice_hasta_luego(self):
        r, _ = turno("no", llm("REM_EXIT", msg="Hasta luego."))
        self.assertEqual(estado(r), "REM_WAITING_REQUEST")
        self.assertFalse(r["delete_conversation"])
        self.assertNotIn("Hasta luego", r["reply"])


class TestListar(unittest.TestCase):
    """Opcional 1: REM_INFO_LIST."""

    def listar(self, brain, previo=None, frase="qué recordatorios tengo"):
        return turno(frase, llm("REM_INFO_LIST"), previo, brain)

    def test_ninguno(self):
        r, _ = self.listar(FakeBrain())
        self.assertIn("No tienes recordatorios pendientes", r["reply"])
        self.assertFalse(r["delete_conversation"])

    def test_uno(self):
        r, brain = self.listar(FakeBrain(pendientes=[REGAR]))
        self.assertIn("1 pendiente", r["reply"])
        self.assertIn("#12 regar 29/11 09:00", r["reply"])
        self.assertEqual(r["voice_reply"], "Tienes 1: regar mañana a las 9.")
        self.assertEqual(brain.listados, [{"include_closed": False, "limit": 5}])

    def test_varios_ordenados_y_alarma_sin_texto(self):
        r, _ = self.listar(FakeBrain(pendientes=[VACUNAR, ALARMA, REGAR]))
        self.assertIn("3 pendientes", r["reply"])
        lineas = r["reply"].splitlines()
        self.assertEqual(lineas[1:4], ["#12 regar 29/11 09:00", "#13 alarma 30/11 07:30",
                                       "#14 vacunar cerdas 05/12 17:00"])
        self.assertEqual(r["voice_reply"], "Tienes 3. El próximo, regar mañana a las 9.")
        self.assertNotIn("«", r["reply"])

    def test_error_de_brain(self):
        r, _ = self.listar(FakeBrain(falla_lista=True))
        self.assertEqual(r["reply"], "[ERROR] No puedo consultar los recordatorios ahora.")
        self.assertFalse(r["delete_conversation"])

    def test_no_pierde_el_recordatorio_a_medias(self):
        previo = llm("REM_CONFIRM", "comprar pienso", "20-08-2027", "17:00")
        r, brain = turno("qué recordatorios tengo", llm("REM_INFO_LIST"), previo,
                         FakeBrain(pendientes=[REGAR]))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Texto"], rem["Fecha"], rem["Hora"]),
                         ("comprar pienso", "20-08-2027", "17:00"))
        self.assertIn("sigue a medias", r["reply"])
        self.assertEqual(brain.creados, [])
        # Y después se puede seguir: enseña el resumen otra vez (no crea sin confirmar).
        r2, brain2 = turno("sí", llm("REM_CREATE", "comprar pienso", "20-08-2027", "17:00"),
                           r["agent_state"])
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertEqual(brain2.creados, [])


class TestCancelar(unittest.TestCase):
    """Opcional 2: REM_CANCEL por ReminderId, siempre con confirmación."""

    def brain(self, **kw):
        return FakeBrain(pendientes=[REGAR, ALARMA, VACUNAR, REGAR_HUERTO], **kw)

    def pedir(self, frase, rid="", brain=None, previo=None):
        brain = brain or self.brain()
        respuesta = llm("REM_CANCEL")
        respuesta["ModelParms"]["Reminder"]["ReminderId"] = rid
        r, _ = turno(frase, respuesta, previo, brain)
        return r, brain

    def test_con_confirmacion(self):
        r1, brain = self.pedir("cancela el recordatorio 12", "12")
        self.assertEqual(estado(r1), "REM_CANCEL")
        self.assertIn("¿Cancelo el #12 regar 29/11 09:00?", r1["reply"])
        self.assertEqual(brain.cancelados, [])  # todavía no
        r2, _ = turno("sí", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])
        self.assertIn("Cancelado", r2["reply"])
        self.assertNotIn("PendienteCancelar", r2["agent_state"]["ModelParms"])
        self.assertFalse(r2["delete_conversation"])

    def test_id_dicho_solo_en_el_texto(self):
        # Aunque el LLM no rellene ReminderId, el código lee «recordatorio 14».
        r, _ = self.pedir("cancela el recordatorio 14", "")
        self.assertIn("¿Cancelo el #14 vacunar cerdas", r["reply"])

    def test_cancela_el_recordatorio_no_es_salir(self):
        respuesta = llm("REM_EXIT")
        r, _ = turno("cancela el recordatorio 12", respuesta, None, self.brain())
        self.assertEqual(estado(r), "REM_CANCEL")
        self.assertFalse(r["delete_conversation"])

    def test_id_que_no_existe(self):
        r, brain = self.pedir("cancela el recordatorio 99", "99")
        self.assertIn("No encuentro el recordatorio 99", r["reply"])
        self.assertIn("#12 regar", r["reply"])  # enseña los que hay
        self.assertNotIn("PendienteCancelar", r["agent_state"]["ModelParms"])
        self.assertEqual(brain.cancelados, [])

    def test_no_a_la_confirmacion(self):
        r1, brain = self.pedir("cancela el recordatorio 12", "12")
        r2, _ = turno("no", llm("REM_EXIT"), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, [])
        self.assertIn("no cancelo nada", r2["reply"])
        self.assertFalse(r2["delete_conversation"])
        self.assertNotIn("PendienteCancelar", r2["agent_state"]["ModelParms"])

    def test_updated_false(self):
        brain = self.brain(cancel_updated=False)
        r1, _ = self.pedir("cancela el recordatorio 12", "12", brain)
        r2, _ = turno("sí", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertEqual(r2["reply"], "[ERROR] No he podido cancelarlo. ¿Lo intento otra vez?")

    def test_excepcion_al_cancelar(self):
        brain = self.brain(falla_cancel=True)
        r1, _ = self.pedir("cancela el recordatorio 12", "12", brain)
        r2, _ = turno("sí", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertEqual(r2["reply"], "[ERROR] No he podido cancelarlo. ¿Lo intento otra vez?")

    def test_error_al_consultar(self):
        r, brain = self.pedir("cancela el recordatorio 12", "12", self.brain(falla_lista=True))
        self.assertEqual(r["reply"], "[ERROR] No puedo consultar los recordatorios ahora.")
        self.assertEqual(brain.cancelados, [])

    def test_sin_numero_un_candidato(self):
        r1, brain = self.pedir("cancela el de vacunar")
        self.assertIn("¿Cancelo el #14 vacunar cerdas 05/12 17:00?", r1["reply"])
        r2, _ = turno("vale", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["14"])

    def test_sin_numero_alarma_sin_texto(self):
        r, _ = self.pedir("borra la alarma")
        self.assertIn("¿Cancelo el #13 alarma", r["reply"])

    def test_sin_numero_varios_candidatos_pregunta(self):
        r1, brain = self.pedir("cancela el de regar")
        self.assertIn("¿Cuál cancelo?", r1["reply"])
        self.assertIn("#12 regar", r1["reply"])
        self.assertIn("#15 regar huerto", r1["reply"])
        self.assertNotIn("#14", r1["reply"])        # solo los que encajan
        self.assertNotIn("PendienteCancelar", r1["agent_state"]["ModelParms"])
        # Responde con el número -> propone ese y pide confirmación.
        r2, _ = turno("el 15", llm("REM_CAPTURE"), r1["agent_state"], brain)
        self.assertIn("¿Cancelo el #15 regar huerto", r2["reply"])
        self.assertEqual(brain.cancelados, [])
        r3, _ = turno("sí", llm("REM_CANCEL"), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["15"])

    def test_sin_numero_ninguno_encaja_ensena_todos(self):
        r, brain = self.pedir("cancela el de ordeñar")
        self.assertIn("¿Cuál cancelo?", r["reply"])
        self.assertIn("#12", r["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_sin_pendientes(self):
        r, _ = self.pedir("cancela el recordatorio 12", "12", FakeBrain())
        self.assertIn("No tienes recordatorios pendientes", r["reply"])

    def test_salir_durante_la_confirmacion(self):
        r1, brain = self.pedir("cancela el recordatorio 12", "12")
        r2, _ = turno("salir", llm("REM_EXIT"), r1["agent_state"], brain)
        self.assertEqual(estado(r2), "REM_EXIT")
        self.assertTrue(r2["delete_conversation"])
        self.assertEqual(brain.cancelados, [])

    def test_no_pierde_el_recordatorio_a_medias(self):
        previo = llm("REM_CONFIRM", "comprar pienso", "20-08-2027", "17:00")
        r1, brain = self.pedir("cancela el recordatorio 12", "12", previo=previo)
        r2, _ = turno("sí", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])
        self.assertEqual(brain.creados, [])  # el «sí» era para cancelar, no para crear
        rem = r2["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual(rem["Texto"], "comprar pienso")


class TestDuplicadosYChoques(unittest.TestCase):
    """Mejora: antes del resumen se avisa de duplicados (mismo texto ese día) y choques
    (otro recordatorio a la misma hora). Solo avisa: crear sigue necesitando el «sí»."""

    def resumen(self, texto, fecha, hora, brain):
        # La frase dice la hora: una hora que el usuario no dice no vale (F2-13).
        frase = f"a las {hora}" + (" de la mañana" if int(hora[:2]) < 12 else "")
        return turno(frase, llm(texto=texto, fecha=fecha, hora=hora), None, brain)

    def test_sin_pendientes_no_avisa(self):
        r, _ = self.resumen("regar", "29-11-2026", "09:00", FakeBrain())
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertNotIn("Ojo", r["reply"])
        self.assertTrue(r["reply"].endswith("¿Lo creo?"))

    def test_duplicado_mismo_texto_mismo_dia(self):
        # REGAR = #12 «regar» 29/11 09:00. Mismo texto, mismo día, otra hora: es duplicado.
        r, brain = self.resumen("Regar", "29-11-2026", "18:00", FakeBrain(pendientes=[REGAR]))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertIn('Ojo: ya tienes "regar" mañana a las 9 (#12)', r["reply"])
        self.assertIn("¿Creo otro igual?", r["reply"])
        self.assertEqual(r["voice_reply"], "Ojo, ya tienes regar mañana a las 9. ¿Creo otro igual?")
        self.assertIn("29/11/2026 a las 18:00", r["reply"])  # el resumen sigue ahí
        self.assertEqual(brain.creados, [])

    def test_mismo_texto_otro_dia_no_es_duplicado(self):
        r, _ = self.resumen("regar", "30-11-2026", "09:00", FakeBrain(pendientes=[REGAR]))
        self.assertNotIn("Ojo", r["reply"])

    def test_choque_misma_hora_otro_texto(self):
        r, _ = self.resumen("vacunar", "29-11-2026", "09:00", FakeBrain(pendientes=[REGAR]))
        self.assertIn('A las 09:00 ya suena "regar" (#12)', r["reply"])
        self.assertIn("¿Lo pongo igualmente?", r["reply"])
        self.assertEqual(r["voice_reply"], "A esa hora ya suena regar. ¿Lo pongo igualmente?")

    def test_alarmas_sin_texto_el_mismo_dia_son_duplicado(self):
        # ALARMA = #13 sin texto 30/11 07:30
        r, _ = self.resumen("", "30-11-2026", "08:00", FakeBrain(pendientes=[ALARMA]))
        self.assertIn('ya tienes "alarma"', r["reply"])

    def test_si_crea_igualmente(self):
        brain = FakeBrain(pendientes=[REGAR])
        r1, _ = self.resumen("regar", "29-11-2026", "18:00", brain)
        r2, _ = turno("sí", llm("REM_CREATE", "regar", "29-11-2026", "18:00"), r1["agent_state"], brain)
        self.assertEqual(len(brain.creados), 1)
        self.assertIn("creado", r2["reply"])

    def test_no_tras_el_aviso_no_crea(self):
        brain = FakeBrain(pendientes=[REGAR])
        r1, _ = self.resumen("regar", "29-11-2026", "18:00", brain)
        r2, _ = turno("no", llm("REM_CAPTURE", "regar", "29-11-2026", "18:00"), r1["agent_state"], brain)
        self.assertEqual(brain.creados, [])
        self.assertEqual(estado(r2), "REM_CAPTURE")

    def test_error_de_brain_al_listar_no_bloquea(self):
        r, _ = self.resumen("regar", "29-11-2026", "09:00", FakeBrain(falla_lista=True))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertTrue(r["reply"].endswith("¿Lo creo?"))

    def test_coincidencias_puras(self):
        from Recordatorios import consultas
        cuando = datetime(2026, 11, 29, 9, 0)
        dup, choq = consultas.coincidencias([REGAR, ALARMA, VACUNAR], cuando, "¡Regar!")
        self.assertEqual([r["reminder_id"] for r in dup], ["12"])
        self.assertEqual(choq, [])
        dup, choq = consultas.coincidencias([REGAR], cuando, "vacunar")
        self.assertEqual((dup, [r["reminder_id"] for r in choq]), ([], ["12"]))


class TestTiempoRelativo(unittest.TestCase):
    """Opcional «matching más natural»: «en 10 minutos», «dentro de 2 horas»… los calcula el
    código desde ahora (AHORA = 28/11/2026 12:00), aunque el LLM calcule otra cosa."""

    def test_deteccion(self):
        n = lambda t: fechas.quitar_acentos(t)  # noqa: E731
        casos = {
            "recuérdame regar en 10 minutos": 10,
            "avísame dentro de 2 horas": 120,
            "en media hora": 30,
            "en un cuarto de hora": 15,
            "en una hora": 60,
            "en hora y media": 90,
            "en una hora y media": 90,
            "dentro de 2 horas y media": 150,
            "en 1 hora y 15 minutos": 75,
            "en cinco minutos": 5,
            "dentro de cuarenta y cinco minutos": 45,
            "en 90 minutos": 90,
        }
        for frase, minutos in casos.items():
            self.assertEqual(fechas.minutos_relativos(n(frase)), minutos, frase)
        for frase in ("mañana a las 9", "a las 10 y media", "el 5 de diciembre", "en la nave 2",
                      "dentro de 3 días", "en el silo 10"):
            self.assertIsNone(fechas.minutos_relativos(n(frase)), frase)

    def test_sumar_minutos_siempre_futuro(self):
        ahora = datetime(2026, 11, 28, 15, 48, 30)
        self.assertEqual(fechas.sumar_minutos(ahora, 10), datetime(2026, 11, 28, 15, 58))
        self.assertEqual(fechas.sumar_minutos(ahora, 1), datetime(2026, 11, 28, 15, 49))
        self.assertEqual(fechas.sumar_minutos(datetime(2026, 11, 28, 23, 50), 30),
                         datetime(2026, 11, 29, 0, 20))  # cambia de día

    def test_el_codigo_manda_sobre_el_llm(self):
        # El LLM calcula mal (13:00): el código pone 12:10.
        r, _ = turno("recuérdame regar en 10 minutos",
                     llm(texto="regar", fecha="28-11-2026", hora="13:00"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("28-11-2026", "12:10"))
        self.assertEqual(estado(r), "REM_CONFIRM")

    def test_aunque_el_llm_no_rellene_nada(self):
        r, _ = turno("avísame dentro de 2 horas", llm())
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("28-11-2026", "14:00"))
        self.assertIn("Alarma sin texto", r["reply"])

    def test_no_pregunta_manana_o_tarde(self):
        # «en 2 horas» no es «a las 2»: no hay ambigüedad.
        r, _ = turno("recuérdame regar en 2 horas", llm(texto="regar", fecha="28-11-2026", hora="02:00"))
        self.assertNotIn("de la mañana o de la tarde", r["reply"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], "14:00")

    def test_corregir_con_relativo_cuando_preguntaba_la_franja(self):
        r1, _ = turno("recuérdame regar a las 2", llm(texto="regar", hora="02:00"))
        self.assertIn("de la mañana o de la tarde", r1["reply"])
        r2, _ = turno("mejor en media hora", llm(texto="regar"), r1["agent_state"])
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertEqual(r2["agent_state"]["ModelParms"]["Reminder"]["Hora"], "12:30")

    def test_relativo_dentro_del_mensaje_no_cambia_la_hora(self):
        # Casos reales de Eric con el LLM real (AHORA = 28/11 12:00).
        # 1) «mañana a las 8»: la hora la dice el usuario -> pregunta mañana/tarde, no 13:00.
        r, _ = turno("recuérdame mañana a las 8 que el camión llega en una hora",
                     llm(texto="que el camión llega en una hora", fecha="29-11-2026", hora="08:00"))
        self.assertIn("¿A las 8 de la mañana o de la tarde?", r["reply"])
        r2, _ = turno("de la mañana", llm(texto="que el camión llega en una hora", fecha="29-11-2026"),
                      r["agent_state"])
        rem = r2["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("29-11-2026", "08:00"))
        self.assertEqual(rem["Texto"], "que el camión llega en una hora")
        # 2) «a las 7 de la tarde … en 10 minutos» -> 19:00, no 12:10.
        r, _ = turno("avísame a las 7 de la tarde que saque el pan en 10 minutos",
                     llm(texto="saque el pan en 10 minutos", fecha="28-11-2026", hora="19:00"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("28-11-2026", "19:00"))
        # 3) «el viernes a las 9 de la mañana … en media hora» -> 04/12 09:00, no 12:30.
        r, _ = turno("recuérdame el viernes a las 9 de la mañana que tengo que estar en el "
                     "veterinario en media hora",
                     llm(texto="tengo que estar en el veterinario en media hora",
                         fecha="04-12-2026", hora="09:00"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("04-12-2026", "09:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")

    def test_relativo_en_el_texto_aunque_no_diga_hora(self):
        # Sin hora explícita, pero «en una hora» es parte del mensaje: manda lo del LLM.
        r, _ = turno("recuérdame mañana que el camión llega en una hora",
                     llm(texto="que el camión llega en una hora", fecha="29-11-2026"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("29-11-2026", ""))
        self.assertIn("¿A qué hora?", r["reply"])

    def test_dia_explicito_manda_aunque_el_llm_quite_el_relativo_del_texto(self):
        # Con el LLM real: «mañana que el camión llega en una hora» -> el LLM dejó el texto
        # en «que el camión llega» y el código ponía hoy 13:00. Si se nombra un día, manda el día.
        r, _ = turno("recuérdame mañana que el camión llega en una hora",
                     llm(texto="que el camión llega", fecha="29-11-2026", hora="13:00"))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual(rem["Fecha"], "29-11-2026")
        n = fechas.quitar_acentos
        for frase in ("mañana", "el viernes", "el 5 de diciembre", "20/08", "el dia 12",
                      "pasado mañana"):
            self.assertTrue(fechas.dia_explicito(n(frase), n(frase)), frase)
        for frase in ("en 10 minutos", "a las 8 de la mañana", "por la mañana en una hora",
                      "regar en media hora"):
            self.assertFalse(fechas.dia_explicito(n(frase), n(frase)), frase)

    def test_relativo_de_verdad_sigue_funcionando(self):
        for frase, texto_llm, hora in (("recuérdame regar en 10 minutos", "regar", "12:10"),
                                      ("avísame dentro de 2 horas", "", "14:00"),
                                      ("recuérdame dar de comer a los cerdos en media hora",
                                       "dar de comer a los cerdos", "12:30")):
            r, _ = turno(frase, llm(texto=texto_llm, fecha="28-11-2026", hora="23:59"))
            self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], hora, frase)

    def test_confirmar_crea_esa_hora(self):
        r1, _ = turno("recuérdame regar en 10 minutos", llm(texto="regar", fecha="28-11-2026", hora="12:10"))
        r2, brain = turno("sí", llm("REM_CREATE", "regar", "28-11-2026", "12:10"), r1["agent_state"])
        self.assertEqual(brain.creados[0]["scheduled_at"], "2026-11-28 12:10")


class TestTextoParaReloj(unittest.TestCase):
    """El reloj no dibuja « » (watch_ui.cpp, asciiTextForNativeFont): nunca deben llegarle."""

    def sin_comillas_latinas(self, r):
        for campo in ("reply", "voice_reply"):
            self.assertNotIn("«", r[campo])
            self.assertNotIn("»", r[campo])

    def test_resumen_usa_comillas_rectas(self):
        r, _ = turno("recuérdame regar el 20 de agosto de 2027 a las 17:00",
                     llm(texto="regar", fecha="20-08-2027", hora="17:00"))
        self.assertIn('"regar"', r["reply"])
        self.sin_comillas_latinas(r)

    def test_creado_usa_comillas_rectas(self):
        previo = llm("REM_CONFIRM", "regar", "20-08-2027", "17:00")
        r, _ = turno("sí", llm("REM_CREATE", "regar", "20-08-2027", "17:00"), previo)
        self.assertIn('"regar"', r["reply"])
        self.sin_comillas_latinas(r)

    def test_mensaje_del_llm_se_limpia(self):
        r, _ = turno("hola", llm("REM_WAITING_REQUEST", msg="Di «salir» para terminar."))
        self.assertIn('"salir"', r["reply"])
        self.sin_comillas_latinas(r)


class TestLasDoce(unittest.TestCase):
    """«A las 12» sin más: ¿del mediodía o de la noche? (AHORA = sábado 28/11/2026 12:00)."""

    def preguntar(self, frase="recuérdame comer el 20 de diciembre a las 12", hora_llm="12:00",
                  fecha="20-12-2026"):
        r, _ = turno(frase, llm(texto="comer", fecha=fecha, hora=hora_llm))
        self.assertEqual(estado(r), "REM_CAPTURE")
        return r

    def rem(self, r):
        return r["agent_state"]["ModelParms"]["Reminder"]

    def test_helpers(self):
        self.assertEqual(fechas.hora_fin_de_dia("24:00"), "00:00")
        self.assertEqual(fechas.hora_fin_de_dia("24:30"), "00:30")
        self.assertIsNone(fechas.hora_fin_de_dia("23:30"))
        self.assertEqual(fechas.franja_12("a las 12 de la noche"), "noche")
        self.assertEqual(fechas.franja_12("a las 12 del mediodia"), "mediodia")
        self.assertEqual(fechas.franja_12("a las 12 de la manana"), "mediodia")
        self.assertIsNone(fechas.franja_12("manana a las 12"))  # «mañana» suelto es el día
        self.assertEqual(fechas.aplicar_franja("00:30", "noche"), "24:30")
        self.assertEqual(fechas.aplicar_franja("00:30", "mediodia"), "12:30")

    def test_pregunta_mediodia_o_noche(self):
        r = self.preguntar()
        self.assertEqual(r["reply"], "[SIGO] ¿A las 12 del mediodía o de la noche?")
        self.assertEqual(r["agent_state"]["ModelParms"]["PendienteHora"], "00:00")
        self.assertEqual(self.rem(r)["Hora"], "")
        self.assertEqual(r["agent_state"]["ModelParms"]["Validado"], "No")

    def test_del_mediodia(self):
        r1 = self.preguntar()
        for respuesta in ("del mediodía", "al mediodía", "de la mañana", "de día"):
            r2, _ = turno(respuesta, llm(texto="comer", fecha="20-12-2026", hora="12:00"), r1["agent_state"])
            self.assertEqual(estado(r2), "REM_CONFIRM", respuesta)
            self.assertEqual((self.rem(r2)["Fecha"], self.rem(r2)["Hora"]), ("20-12-2026", "12:00"), respuesta)

    def test_de_la_noche_es_el_final_de_ese_dia(self):
        r1 = self.preguntar()
        for respuesta in ("de la noche", "a medianoche", "por la noche"):
            r2, _ = turno(respuesta, llm(texto="comer", fecha="20-12-2026", hora="24:00"), r1["agent_state"])
            self.assertEqual(estado(r2), "REM_CONFIRM", respuesta)
            self.assertEqual((self.rem(r2)["Fecha"], self.rem(r2)["Hora"]), ("21-12-2026", "00:00"), respuesta)

    def test_la_respuesta_no_cambia_el_dia(self):
        # El LLM confunde «de la noche» con otro día: manda la fecha que ya había.
        r1 = self.preguntar()
        r2, _ = turno("de la noche", llm(texto="comer", fecha="28-11-2026", hora="24:00"), r1["agent_state"])
        self.assertEqual((self.rem(r2)["Fecha"], self.rem(r2)["Hora"]), ("21-12-2026", "00:00"))

    def test_y_media_de_la_noche(self):
        r1 = self.preguntar("recuérdame comer el 20 de diciembre a las 12 y media", "12:30")
        self.assertEqual(r1["reply"], "[SIGO] ¿A las 12:30 del mediodía o de la noche?")
        r2, _ = turno("de la noche", llm(texto="comer", fecha="20-12-2026", hora="00:30"), r1["agent_state"])
        self.assertEqual((self.rem(r2)["Fecha"], self.rem(r2)["Hora"]), ("21-12-2026", "00:30"))

    def test_franja_dicha_no_pregunta(self):
        casos = (("a las 12 de la mañana", "12:00", ("20-12-2026", "12:00")),
                 ("a las 12 del mediodía", "12:00", ("20-12-2026", "12:00")),
                 ("a las 12 de la noche", "00:00", ("21-12-2026", "00:00")),  # LLM pone 00:00
                 ("a las 12 de la noche", "24:00", ("21-12-2026", "00:00")),
                 ("a las 12 de la madrugada", "00:00", ("20-12-2026", "00:00")))
        for frase, hora_llm, esperado in casos:
            r, _ = turno(f"recuérdame comer el 20 de diciembre {frase}",
                         llm(texto="comer", fecha="20-12-2026", hora=hora_llm))
            self.assertEqual(estado(r), "REM_CONFIRM", frase)
            self.assertEqual((self.rem(r)["Fecha"], self.rem(r)["Hora"]), esperado, frase)

    def test_sin_dia_todavia(self):
        # «a las 12» -> «de la noche» -> «el viernes»: final del viernes (sábado 00:00).
        r1 = self.preguntar("recuérdame comer a las 12", fecha="")
        r2, _ = turno("de la noche", llm(texto="comer"), r1["agent_state"])
        self.assertEqual(r2["reply"], "[SIGO] ¿Para qué día?")
        self.assertEqual(self.rem(r2)["Hora"], "24:00")
        r3, _ = turno("el viernes", llm(texto="comer", fecha="04-12-2026", hora="24:00"), r2["agent_state"])
        self.assertEqual((self.rem(r3)["Fecha"], self.rem(r3)["Hora"]), ("05-12-2026", "00:00"))

    def test_confirmar_crea_la_hora_buena(self):
        r1 = self.preguntar()
        r2, _ = turno("de la noche", llm(texto="comer", fecha="20-12-2026", hora="24:00"), r1["agent_state"])
        for fecha_llm, hora_llm in (("21-12-2026", "00:00"), ("21-12-2026", "24:00"), ("20-12-2026", "24:00")):
            r3, brain = turno("sí", llm("REM_CREATE", "comer", fecha_llm, hora_llm), r2["agent_state"])
            self.assertEqual(brain.creados, [{"text": "comer", "scheduled_at": "2026-12-21 00:00",
                                              "tone": "tono1"}], (fecha_llm, hora_llm))

    def test_de_la_noche_de_madrugada(self):
        # «las 2 de la noche» = 02:00 (antes salía 14:00); «las 10 de la noche» = 22:00.
        for frase, hora_llm, hora in (("a las 2 de la noche", "02:00", "02:00"),
                                      ("a las 5 de la noche", "05:00", "05:00"),
                                      ("a las 10 de la noche", "22:00", "22:00"),
                                      ("a las 8 de la noche", "08:00", "20:00")):
            r, _ = turno(f"recuérdame comer el 20 de diciembre {frase}",
                         llm(texto="comer", fecha="20-12-2026", hora=hora_llm))
            self.assertEqual(self.rem(r)["Hora"], hora, frase)
        r1, _ = turno("recuérdame comer el 20 de diciembre a las 3",
                      llm(texto="comer", fecha="20-12-2026", hora="03:00"))
        r2, _ = turno("de la noche", llm(texto="comer", fecha="20-12-2026"), r1["agent_state"])
        self.assertEqual(self.rem(r2)["Hora"], "03:00")

    def test_las_otras_horas_siguen_igual(self):
        r, _ = turno("recuérdame comer el 20 de diciembre a las 2",
                     llm(texto="comer", fecha="20-12-2026", hora="02:00"))
        self.assertEqual(r["reply"], "[SIGO] ¿A las 2 de la mañana o de la tarde?")
        r, _ = turno("recuérdame comer el 20 de diciembre a las 0:15",
                     llm(texto="comer", fecha="20-12-2026", hora="00:15"))
        self.assertEqual(estado(r), "REM_CONFIRM")


class TestHoraFueraDelAviso(unittest.TestCase):
    """Un número dentro del texto del aviso («a las 2 vacas») no es la hora."""

    def rem(self, r):
        return r["agent_state"]["ModelParms"]["Reminder"]

    def test_numero_en_el_aviso_no_pisa_la_hora(self):
        casos = (
            ("recuérdame dar de comer a las 2 vacas mañana a las 9 de la mañana",
             "dar de comer a las 2 vacas", "29-11-2026", "09:00"),
            ("recuérdame dar de comer a las 12 vacas mañana a las 9 de la mañana",
             "dar de comer a las 12 vacas", "29-11-2026", "09:00"),
            ("recuérdame llamar a las 3 personas del equipo el lunes a las 10 de la mañana",
             "llamar a las 3 personas del equipo", "30-11-2026", "10:00"),
            ("recuérdame vacunar a las 5 cerdas mañana a las 17:00",
             "vacunar a las 5 cerdas", "29-11-2026", "17:00"),
            ("recuérdame a las 5 de la tarde dar de comer a las 2 vacas mañana",
             "dar de comer a las 2 vacas", "29-11-2026", "17:00"),
        )
        for frase, texto, fecha, hora in casos:
            r, _ = turno(frase, llm(texto=texto, fecha=fecha, hora=hora))
            self.assertEqual(estado(r), "REM_CONFIRM", frase)
            self.assertEqual((self.rem(r)["Fecha"], self.rem(r)["Hora"]), (fecha, hora), frase)

    def test_relativo_con_numero_en_el_aviso(self):
        r, _ = turno("recuérdame en 10 minutos dar de comer a las 2 vacas",
                     llm(texto="dar de comer a las 2 vacas", fecha="28-11-2026", hora="02:00"))
        self.assertEqual((self.rem(r)["Fecha"], self.rem(r)["Hora"]), ("28-11-2026", "12:10"))

    def test_si_el_llm_mete_la_hora_en_el_texto_se_sigue_preguntando(self):
        # Fuera del aviso no queda ninguna hora: se mira el mensaje entero (más vale preguntar).
        r, _ = turno("recuérdame regar a las 2 mañana",
                     llm(texto="regar a las 2", fecha="29-11-2026", hora="02:00"))
        self.assertEqual(r["reply"], "[SIGO] ¿A las 2 de la mañana o de la tarde?")

    def test_pedir_crear_no_es_consultar(self):
        for frase in ("tengo algo que hacer mañana a las 9 de la mañana, recuérdamelo",
                      "tengo algo mañana a las 9 de la mañana, avísame"):
            r, brain = turno(frase, llm(texto="algo", fecha="29-11-2026", hora="09:00"))
            self.assertEqual(estado(r), "REM_CONFIRM", frase)
            self.assertEqual(brain.creados, [], frase)

    def test_programado_y_apuntado_son_consultas(self):
        for frase in ("¿qué tengo programado mañana?", "¿qué tengo apuntado mañana?"):
            r, _ = turno(frase, llm("REM_CAPTURE", fecha="29-11-2026"), None, FakeBrain(pendientes=[REGAR]))
            self.assertEqual(estado(r), "REM_INFO_LIST", frase)
            self.assertEqual(r["reply"], "[INFO] Mañana: 1\n#12 regar 09:00", frase)


class TestOtroAgente(unittest.TestCase):
    """R1: lo de PedidoPienso dicho a Recordatorios. Brain no cambia de agente solo: se cierra
    y se pide repetir la frase. Al agente se le da el JSON equivocado que propone el LLM."""

    def resumen(self, brain=None):
        r, brain = turno("recuérdame regar mañana a las 9 de la mañana",
                         llm(texto="regar", fecha="29-11-2026", hora="09:00"), None, brain)
        self.assertEqual(estado(r), "REM_CONFIRM")
        return r, brain

    def pregunta(self):
        r1, brain = self.resumen()
        r2, brain = turno("Quiero pedir 5000 kilos de pienso",
                          llm("REM_CREATE", "regar", "29-11-2026", "09:00"), r1["agent_state"], brain)
        return r1, r2, brain

    def test_sin_nada_a_medias_cierra_y_pide_repetir(self):
        for frase in ("Quiero pedir 5000 kilos de pienso", "Pide pienso para la granja 1",
                      "Quiero 5000 kilos de CC-21 en el silo 2", "¿Qué silos tiene la granja 3?",
                      "Necesito piensos"):
            r, brain = turno(frase, llm("REM_CAPTURE", msg="¿Para qué día y a qué hora?"))
            self.assertTrue(r["delete_conversation"], frase)
            self.assertIn("Dime otra vez lo del pienso", r["reply"], frase)
            self.assertEqual(brain.creados, [], frase)

    def test_recordatorio_que_habla_de_pienso_no_cierra(self):
        for frase, texto in (("recuérdame pedir pienso mañana a las 9 de la mañana", "pedir pienso"),
                             ("avísame de revisar el silo mañana a las 9 de la mañana", "revisar el silo"),
                             ("pon una alarma para ir a la granja mañana a las 9 de la mañana", "ir a la granja"),
                             ("crea un recordatorio de pedir pienso mañana a las 9 de la mañana", "pedir pienso")):
            r, _ = turno(frase, llm(texto=texto, fecha="29-11-2026", hora="09:00"))
            self.assertFalse(r["delete_conversation"], frase)
            self.assertEqual(estado(r), "REM_CONFIRM", frase)

    def test_a_medias_pregunta_antes_de_dejarlo(self):
        _, r2, brain = self.pregunta()
        self.assertFalse(r2["delete_conversation"])
        self.assertIn("a medias", r2["reply"])
        self.assertEqual(estado(r2), "REM_CAPTURE")  # nunca REM_CONFIRM
        self.assertEqual(r2["agent_state"]["ModelParms"]["Validado"], "No")
        self.assertEqual(brain.creados, [])

    def test_si_lo_deja_y_cierra_sin_crear(self):
        for respuesta in ("Sí", "Sí, déjalo", "Déjalo", "Salir"):
            _, r2, brain = self.pregunta()
            r3, brain = turno(respuesta, llm("REM_CREATE", "regar", "29-11-2026", "09:00"),
                              r2["agent_state"], brain)
            self.assertTrue(r3["delete_conversation"], respuesta)
            self.assertEqual(brain.creados, [], respuesta)
            if respuesta.startswith("Sí"):
                self.assertIn("dejo el recordatorio", r3["reply"])

    def test_no_vuelve_al_resumen_y_el_si_crea(self):
        r1, r2, brain = self.pregunta()
        r3, brain = turno("No", llm("REM_EXIT"), r2["agent_state"], brain)
        self.assertFalse(r3["delete_conversation"])
        self.assertEqual(r3["agent_state"]["ModelParms"], r1["agent_state"]["ModelParms"])
        self.assertTrue(r3["reply"].startswith("[CONFIRMA] Vale, seguimos."), r3["reply"])
        self.assertIn(r1["reply"].replace("[CONFIRMA] ", ""), r3["reply"])
        r4, brain = turno("Sí", llm("REM_CREATE", "regar", "29-11-2026", "09:00"), r3["agent_state"], brain)
        self.assertEqual(len(brain.creados), 1)
        self.assertEqual(brain.creados[0]["scheduled_at"], "2026-11-29 09:00")

    def test_no_hace_falta_sigue(self):
        # Límite 8 del log de Eric: «no hace falta» a «¿Lo dejo?» lo dejaba.
        r1, r2, brain = self.pregunta()
        r3, brain = turno("No hace falta", llm("REM_EXIT"), r2["agent_state"], brain)
        self.assertFalse(r3["delete_conversation"])
        self.assertEqual(r3["agent_state"]["ModelParms"], r1["agent_state"]["ModelParms"])
        r4, _ = turno("No hace falta, déjalo", llm("REM_EXIT"), r2["agent_state"], brain)
        self.assertTrue(r4["delete_conversation"])

    def test_volver_no_repite_el_aviso_de_duplicados(self):
        brain = FakeBrain(pendientes=[pendiente(12, "regar", "2026-11-29T18:00:00")])
        r1, brain = self.resumen(brain)
        self.assertIn("Ojo", r1["reply"])
        r2, brain = turno("Quiero pedir pienso", llm("REM_CONFIRM", "regar", "29-11-2026", "09:00"),
                          r1["agent_state"], brain)
        r3, _ = turno("No", llm("REM_CONFIRM", "regar", "29-11-2026", "09:00"), r2["agent_state"], brain)
        self.assertEqual(r3["reply"].count("Ojo"), 1, r3["reply"])

    def test_si_contesta_lo_que_se_le_pedia_sigue_el_recordatorio(self):
        r1, _ = turno("recuérdame regar el 20 de diciembre a las 6",
                      llm(texto="regar", fecha="20-12-2026", hora="06:00"))
        self.assertIn("de la mañana o de la tarde", r1["reply"])
        r2, _ = turno("Quiero pedir pienso", llm(texto="regar", fecha="20-12-2026"), r1["agent_state"])
        self.assertIn("a medias", r2["reply"])
        r3, _ = turno("de la tarde", llm(texto="regar", fecha="20-12-2026"), r2["agent_state"])
        self.assertEqual(estado(r3), "REM_CONFIRM", r3["reply"])
        self.assertEqual(r3["agent_state"]["ModelParms"]["Reminder"]["Hora"], "18:00")
        self.assertNotIn("CambioAgente", r3["agent_state"]["ModelParms"])

    def test_cancelar_uno_de_pienso_no_cierra(self):
        brain = FakeBrain(pendientes=[pendiente(16, "pedir pienso", "2026-12-01T10:00:00")])
        r, brain = turno("cancela el de pedir pienso", llm("REM_CANCEL"), None, brain)
        self.assertFalse(r["delete_conversation"])
        self.assertIn("#16", r["reply"])


class TestResumenSinCambios(unittest.TestCase):
    """R6: en el resumen, una frase que no es sí/no ni cambia fecha, hora, tono o texto no
    toca el recordatorio validado, aunque el LLM la meta en el texto."""

    def resumen(self):
        r, _ = turno("Recuérdame regar mañana a las 9 de la mañana",
                     llm(texto="regar", fecha="29-11-2026", hora="09:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        return r

    def rem(self, r):
        return r["agent_state"]["ModelParms"]["Reminder"]

    def test_frase_suelta_no_cambia_el_texto(self):
        r1 = self.resumen()
        r2, brain = turno("Te paso el plomo por whatsapp",
                          llm("REM_CONFIRM", "pasar el plomo por whatsapp", "29-11-2026", "09:00"),
                          r1["agent_state"])
        self.assertEqual(self.rem(r2), self.rem(r1))
        self.assertEqual(estado(r2), "REM_CONFIRM")
        self.assertFalse(r2["delete_conversation"])
        self.assertTrue(r2["reply"].startswith("[CONFIRMA] No te he entendido."), r2["reply"])
        self.assertIn('"regar"', r2["reply"])
        self.assertEqual(brain.creados, [])

    def test_aunque_el_llm_proponga_crear_no_crea(self):
        r1 = self.resumen()
        r2, brain = turno("Te paso el plomo por whatsapp",
                          llm("REM_CREATE", "regar", "29-11-2026", "09:00"), r1["agent_state"])
        self.assertEqual(brain.creados, [])
        self.assertEqual(estado(r2), "REM_CONFIRM")

    def test_y_luego_el_si_crea_el_validado(self):
        r1 = self.resumen()
        r2, _ = turno("Te paso el plomo por whatsapp",
                      llm("REM_CONFIRM", "pasar el plomo por whatsapp", "29-11-2026", "09:00"),
                      r1["agent_state"])
        r3, brain = turno("Sí", llm("REM_CREATE", "pasar el plomo por whatsapp", "29-11-2026", "09:00"),
                          r2["agent_state"])
        self.assertEqual(brain.creados, [{"text": "regar", "scheduled_at": "2026-11-29 09:00",
                                          "tone": "tono1"}])

    def test_cambios_claros_si_cambian(self):
        casos = (("mejor que diga regar el huerto", llm("REM_CONFIRM", "regar el huerto", "29-11-2026", "09:00"),
                  ("regar el huerto", "29-11-2026", "09:00")),
                 ("cambia el texto a regar el huerto", llm("REM_CONFIRM", "regar el huerto", "29-11-2026", "09:00"),
                  ("regar el huerto", "29-11-2026", "09:00")),
                 ("mejor a las 10 de la mañana", llm("REM_CONFIRM", "regar", "29-11-2026", "10:00"),
                  ("regar", "29-11-2026", "10:00")),
                 ("el lunes", llm("REM_CONFIRM", "regar", "30-11-2026", "09:00"),
                  ("regar", "30-11-2026", "09:00")))
        for frase, respuesta, esperado in casos:
            r1 = self.resumen()
            r2, _ = turno(frase, respuesta, r1["agent_state"])
            self.assertEqual(estado(r2), "REM_CONFIRM", frase)
            self.assertEqual((self.rem(r2)["Texto"], self.rem(r2)["Fecha"], self.rem(r2)["Hora"]), esperado, frase)
            self.assertFalse(r2["reply"].startswith("No te he entendido."), frase)

    def test_con_tono(self):
        r1 = self.resumen()
        r2, _ = turno("con el tono 2", llm("REM_CONFIRM", "regar", "29-11-2026", "09:00", tono="tono2"),
                      r1["agent_state"])
        self.assertEqual(self.rem(r2)["Tono"], "tono2")

    def test_confirmaciones_naturales_crean(self):
        for frase in ("ponlo", "genial", "pues sí", "sí, ponlo igualmente", "me parece bien"):
            r1 = self.resumen()
            _, brain = turno(frase, llm("REM_CREATE", "regar", "29-11-2026", "09:00"), r1["agent_state"])
            self.assertEqual(len(brain.creados), 1, frase)


class BrainConOrden(FakeBrain):
    """FakeBrain que apunta el orden de las escrituras (crear antes que cancelar)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.orden = []

    def create_reminder(self, *args, **kwargs):
        self.orden.append("crear")
        return super().create_reminder(*args, **kwargs)

    def cancel_reminder(self, reminder_id):
        self.orden.append(f"cancelar {reminder_id}")
        return super().cancel_reminder(reminder_id)


class TestMover(unittest.TestCase):
    """Funcionalidad 3: mover o posponer uno que ya existe. Brain no tiene «modificar»: se crea
    el nuevo y, solo si sale bien, se cancela el viejo (AHORA = sábado 28/11/2026 12:00)."""

    def pedir(self, frase, pendientes=(REGAR, VACUNAR), brain=None, llm_resp=None):
        brain = brain or BrainConOrden(pendientes=list(pendientes))
        r, brain = turno(frase, llm_resp or llm("REM_CAPTURE", "regar", hora="10:00"), None, brain)
        return r, brain

    def seguir(self, frase, r, brain, llm_resp=None):
        return turno(frase, llm_resp or llm("REM_CREATE", "regar", "29-11-2026", "10:00"),
                     r["agent_state"], brain)

    def pendiente_mover(self, r):
        return r["agent_state"]["ModelParms"].get("PendienteMover")

    def test_pregunta_antes_y_no_toca_nada(self):
        r, brain = self.pedir("pasa el de regar a las 10")
        self.assertEqual(r["reply"], '[CONFIRMA] ¿Muevo "regar" de las 09:00 a las 10:00?\n29/11/2026')
        self.assertEqual(r["voice_reply"], "¿Muevo regar de las 9 a las 10?")
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(r["agent_state"]["ModelParms"]["Validado"], "Si")
        self.assertEqual(self.pendiente_mover(r)["id"], "12")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Texto"], "")  # todo va en PendienteMover
        self.assertEqual((brain.creados, brain.cancelados), ([], []))
        self.assertFalse(r["delete_conversation"])

    def test_si_crea_el_nuevo_y_despues_cancela_el_viejo(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        r2, brain = self.seguir("sí", r1, brain)
        self.assertEqual(brain.orden, ["crear", "cancelar 12"])  # el orden importa
        self.assertEqual(brain.creados, [{"text": "regar", "scheduled_at": "2026-11-29 10:00", "tone": "tono1"}])
        self.assertTrue(r2["reply"].startswith('[OK] Movido: "regar"'), r2["reply"])
        self.assertFalse(r2["delete_conversation"])  # sigue abierta (no-cerrar-tras-crear)
        self.assertIn("¿Algo más?", r2["reply"])

    def test_si_falla_al_crear_no_cancela_el_viejo(self):
        brain = BrainConOrden(pendientes=[REGAR], falla=True)
        r1, brain = self.pedir("pasa el de regar a las 10", brain=brain)
        r2, brain = self.seguir("sí", r1, brain)
        self.assertEqual(brain.orden, ["crear"])
        self.assertEqual(brain.cancelados, [])
        self.assertIn("sigue el 29/11 a las 09:00", r2["reply"])
        self.assertNotIn("Movido", r2["reply"])
        self.assertFalse(r2["delete_conversation"])
        # Se puede reintentar con otro «sí».
        self.assertEqual(self.pendiente_mover(r2)["Hora"], "10:00")
        brain.falla = False
        r3, brain = self.seguir("sí", r2, brain)
        self.assertEqual(brain.orden, ["crear", "crear", "cancelar 12"])

    def test_si_falla_al_cancelar_lo_dice(self):
        brain = BrainConOrden(pendientes=[REGAR], cancel_updated=False)
        r1, brain = self.pedir("pasa el de regar a las 10", brain=brain)
        r2, brain = self.seguir("sí", r1, brain)
        self.assertEqual(len(brain.creados), 1)
        self.assertIn("no he podido cancelar el de antes (#12)", r2["reply"])
        self.assertIsNone(self.pendiente_mover(r2))  # no se reintenta: crearía un tercero

    def test_retrasar_y_adelantar(self):
        casos = (("retrasa el de vacunar media hora", '¿Muevo "vacunar cerdas" de las 17:00 a las 17:30?'),
                 ("adelanta el de vacunar una hora", '¿Muevo "vacunar cerdas" de las 17:00 a las 16:00?'),
                 ("pospón el de vacunar 10 minutos", '¿Muevo "vacunar cerdas" de las 17:00 a las 17:10?'),
                 ("pasa el de vacunar media hora más tarde", '¿Muevo "vacunar cerdas" de las 17:00 a las 17:30?'))
        for frase, pregunta in casos:
            r, _ = self.pedir(frase)
            self.assertTrue(r["reply"].startswith("[CONFIRMA] " + pregunta), (frase, r["reply"]))

    def test_otro_dia_mantiene_la_hora(self):
        r, _ = self.pedir("pasa el de vacunar al lunes")
        self.assertEqual(r["reply"], '[CONFIRMA] ¿Muevo "vacunar cerdas" del 05/12 17:00 al 30/11 17:00?')
        self.assertEqual(r["voice_reply"], "¿Muevo vacunar cerdas al 30 de noviembre a las 17?")
        r, _ = self.pedir("pasa el de vacunar a mañana")
        self.assertEqual(r["voice_reply"], "¿Muevo vacunar cerdas a mañana a las 17?")

    def test_hora_sin_franja_la_mas_cercana_y_con_franja_la_dicha(self):
        casos = (("pasa el de regar a las 10", "10:00"),            # estaba a las 09:00
                 ("pasa el de vacunar a las 6", "18:00"),           # estaba a las 17:00
                 ("pasa el de regar a las 10 de la noche", "22:00"),
                 ("pasa el de vacunar a las 10 y media de la mañana", "10:30"),
                 ("pasa el de regar a las 12 de la noche", "00:00"))
        for frase, hora in casos:
            r, _ = self.pedir(frase)
            self.assertEqual(self.pendiente_mover(r)["Hora"], hora, (frase, r["reply"]))
        r, _ = self.pedir("pasa el de regar a las 12 de la noche")
        self.assertEqual(self.pendiente_mover(r)["Fecha"], "30-11-2026")  # final del día 29

    def test_por_numero(self):
        r, _ = self.pedir("pasa el 14 a las 6 de la tarde")
        self.assertEqual((self.pendiente_mover(r)["id"], self.pendiente_mover(r)["Fecha"],
                          self.pendiente_mover(r)["Hora"]), ("14", "05-12-2026", "18:00"))
        r, _ = self.pedir("mueve el recordatorio 14 al viernes")
        self.assertEqual((self.pendiente_mover(r)["Fecha"], self.pendiente_mover(r)["Hora"]),
                         ("04-12-2026", "17:00"))

    def test_varios_pregunta_cual_y_luego_mueve_ese(self):
        r1, brain = self.pedir("pasa el de regar a las 10", pendientes=(REGAR, REGAR_HUERTO))
        self.assertTrue(r1["reply"].startswith("[ELIGE] ¿Cuál muevo? Dime el número."), r1["reply"])
        self.assertIn("#12 regar", r1["reply"])
        self.assertIn("#15 regar huerto", r1["reply"])
        r2, brain = self.seguir("el 15", r1, brain, llm("REM_CAPTURE"))
        # El 15 estaba a las 18:00: «a las 10» más cercana -> 22:00.
        self.assertEqual(r2["reply"], '[CONFIRMA] ¿Muevo "regar huerto" de las 18:00 a las 22:00?\n06/12/2026')
        self.assertEqual(brain.orden, [])

    def test_no_no_mueve_nada(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        r2, brain = self.seguir("no", r1, brain)
        self.assertEqual(r2["reply"], "[SIGO] Vale, no lo muevo.")
        self.assertEqual(brain.orden, [])
        self.assertIsNone(self.pendiente_mover(r2))

    def test_corregir_la_hora_antes_de_confirmar(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        r2, brain = self.seguir("no, a las 11", r1, brain)
        self.assertTrue(r2["reply"].startswith('[CONFIRMA] ¿Muevo "regar" de las 09:00 a las 11:00?'), r2["reply"])
        self.assertEqual(brain.orden, [])
        r3, brain = self.seguir("sí", r2, brain)
        self.assertEqual(brain.creados[0]["scheduled_at"], "2026-11-29 11:00")
        self.assertEqual(brain.orden, ["crear", "cancelar 12"])

    def test_frase_suelta_repite_la_pregunta_y_no_hace_nada(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        r2, brain = self.seguir("te paso el plomo por whatsapp", r1, brain)
        self.assertTrue(r2["reply"].startswith("[CONFIRMA] No te he entendido.\n¿Muevo"), r2["reply"])
        self.assertEqual(brain.orden, [])
        r3, brain = self.seguir("sí", r2, brain)
        self.assertEqual(brain.orden, ["crear", "cancelar 12"])

    def test_salir_no_mueve(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        r2, brain = self.seguir("salir", r1, brain, llm("REM_EXIT"))
        self.assertTrue(r2["delete_conversation"])
        self.assertEqual(brain.orden, [])

    def test_en_el_pasado_no_deja(self):
        r, brain = self.pedir("pasa el de regar a hoy a las 8 de la mañana")
        self.assertIn("ya ha pasado", r["reply"])
        self.assertEqual(estado(r), "REM_CAPTURE")
        self.assertNotIn("Fecha", self.pendiente_mover(r))

    def test_sin_destino_pregunta_adonde(self):
        r1, brain = self.pedir("mueve el de vacunar")
        self.assertEqual(r1["reply"], '[SIGO] ¿A qué día u hora paso "vacunar cerdas"?')
        r2, brain = self.seguir("a las 6 de la tarde", r1, brain, llm("REM_CAPTURE"))
        self.assertEqual(self.pendiente_mover(r2)["Hora"], "18:00")

    def test_numero_que_no_existe(self):
        r, _ = self.pedir("pasa el 99 a las 10")
        self.assertIn("No encuentro el recordatorio 99", r["reply"])

    def test_el_viejo_ya_no_esta_no_crea(self):
        r1, brain = self.pedir("pasa el de regar a las 10")
        brain.pendientes = [VACUNAR]  # ha sonado o lo han cancelado mientras tanto
        r2, brain = self.seguir("sí", r1, brain)
        self.assertIn("ya no está pendiente", r2["reply"])
        self.assertEqual(brain.orden, [])

    def test_corregir_el_que_se_esta_creando_no_es_mover(self):
        r1, brain = turno("recuérdame regar mañana a las 9 de la mañana",
                          llm(texto="regar", fecha="29-11-2026", hora="09:00"), None, BrainConOrden(pendientes=[VACUNAR]))
        r2, brain = turno("cambia el de las 9 a las 10 de la mañana",
                          llm("REM_CONFIRM", "regar", "29-11-2026", "10:00"), r1["agent_state"], brain)
        self.assertIsNone(self.pendiente_mover(r2))
        self.assertEqual(r2["agent_state"]["ModelParms"]["Reminder"]["Hora"], "10:00")
        # Sin verbo de cambio, «de las 9 a las 10» es un rango: vale la primera.
        r3, _ = turno("recuérdame la reunión mañana de las 9 a las 10 de la mañana",
                      llm(texto="la reunión", fecha="29-11-2026", hora="09:00"))
        self.assertEqual(r3["agent_state"]["ModelParms"]["Reminder"]["Hora"], "09:00")

    def test_desde_cancelar_pasalo(self):
        r1, brain = turno("cancela el de regar", llm("REM_CANCEL"), None, BrainConOrden(pendientes=[REGAR]))
        self.assertIn("¿Cancelo el #12", r1["reply"])
        r2, brain = turno("no, pásalo a las 10", llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertTrue(r2["reply"].startswith('[CONFIRMA] ¿Muevo "regar" de las 09:00 a las 10:00?'), r2["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_mover_uno_de_pienso_no_cierra(self):
        pienso = pendiente(16, "pedir pienso", "2026-12-01T10:00:00")
        r, _ = self.pedir("pasa el de pedir pienso a las 11", pendientes=(pienso,))
        self.assertFalse(r["delete_conversation"])
        self.assertTrue(r["reply"].startswith('[CONFIRMA] ¿Muevo "pedir pienso" de las 10:00 a las 11:00?'), r["reply"])


class TestConsultarPorDia(unittest.TestCase):
    """Mejora: «¿qué tengo mañana?» lista solo los de ese día (AHORA = sábado 28/11/2026)."""

    HOY = date(2026, 11, 28)

    def dia(self, frase):
        from Recordatorios.ReminderAgent import normalizar_frase
        return fechas.dia_consultado(normalizar_frase(frase), self.HOY)

    def test_dias_que_entiende(self):
        casos = {
            "qué tengo hoy": date(2026, 11, 28),
            "qué tengo esta tarde": date(2026, 11, 28),
            "qué tengo mañana": date(2026, 11, 29),
            "qué tengo mañana por la mañana": date(2026, 11, 29),
            "qué tengo pasado mañana": date(2026, 11, 30),
            "qué tengo el viernes": date(2026, 12, 4),
            "qué tengo el sábado": date(2026, 11, 28),       # hoy es sábado
            "qué hay el 5 de diciembre": date(2026, 12, 5),
            "qué hay el 3 de enero": date(2027, 1, 3),
            "qué hay el 20 de noviembre": date(2027, 11, 20),  # ya pasó: el año que viene
            "qué tengo el día 1": date(2026, 12, 1),
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(self.dia(frase), esperado)

    def test_sin_dia_es_la_lista_normal(self):
        self.assertIsNone(self.dia("qué recordatorios tengo"))
        self.assertIsNone(self.dia("lista mis alarmas"))

    def test_manana_aunque_el_llm_lo_tome_por_un_recordatorio(self):
        brain = FakeBrain(pendientes=[VACUNAR, ALARMA, REGAR])
        r, brain = turno("¿Qué tengo mañana?", llm("REM_CAPTURE", fecha="29-11-2026"), None, brain)
        self.assertEqual(estado(r), "REM_INFO_LIST")
        self.assertEqual(r["reply"], "[INFO] Mañana: 1\n#12 regar 09:00")
        self.assertEqual(r["voice_reply"], "Mañana tienes regar a las 9.")
        self.assertEqual(brain.listados, [{"include_closed": False, "limit": 50}])
        self.assertEqual(brain.creados, [])
        self.assertFalse(r["delete_conversation"])

    def test_dia_de_la_semana_con_alarma_sin_texto(self):
        r, _ = turno("qué tengo el lunes", llm("REM_INFO_LIST"), None,
                     FakeBrain(pendientes=[REGAR, ALARMA]))
        # El lunes 30 es pasado mañana: se dice así.
        self.assertEqual(r["reply"], "[INFO] Pasado mañana: 1\n#13 alarma 07:30")
        self.assertEqual(r["voice_reply"], "Pasado mañana tienes alarma a las 7:30.")
        r, _ = turno("qué tengo el martes", llm("REM_INFO_LIST"), None,
                     FakeBrain(pendientes=[pendiente(16, "", "2026-12-01T07:30:00")]))
        self.assertEqual(r["reply"], "[INFO] El martes 1/12: 1\n#16 alarma 07:30")
        self.assertEqual(r["voice_reply"], "El martes 1 de diciembre tienes alarma a las 7:30.")

    def test_dia_sin_nada(self):
        r, _ = turno("¿tengo algo el viernes?", llm("REM_INFO_LIST"), None,
                     FakeBrain(pendientes=[REGAR, VACUNAR]))
        self.assertEqual(r["reply"], "[INFO] El viernes 4/12 no tienes recordatorios.")
        self.assertEqual(r["voice_reply"], "El viernes 4 de diciembre no tienes nada.")

    def test_varios_el_mismo_dia(self):
        temprano = pendiente(16, "dar pienso", "2026-12-05T08:00:00")
        r, _ = turno("qué hay el 5 de diciembre", llm("REM_INFO_LIST"), None,
                     FakeBrain(pendientes=[REGAR_HUERTO, VACUNAR, temprano]))
        self.assertEqual(r["reply"],
                         "[INFO] El sábado 5/12: 2\n#16 dar pienso 08:00\n#14 vacunar cerdas 17:00")
        self.assertEqual(r["voice_reply"],
                         "El sábado 5 de diciembre tienes dar pienso a las 8 y vacunar cerdas a las 17.")

    def test_semana_y_fin_de_semana(self):
        # Límite 6 del log de Eric: antes salía la lista normal (AHORA = sábado 28/11).
        lunes = pendiente(17, "vacunar", "2026-11-30T10:00:00")
        brain = FakeBrain(pendientes=[lunes, REGAR, VACUNAR])
        r, _ = turno("¿qué tengo el fin de semana?", llm("REM_INFO_LIST"), None, brain)
        self.assertEqual(r["reply"], "[INFO] El fin de semana: 1\n#12 regar 29/11 09:00")
        self.assertEqual(r["voice_reply"], "El fin de semana tienes 1: regar mañana a las 9.")
        r, _ = turno("¿y la semana que viene?", llm("REM_INFO_LIST"), None, brain)
        self.assertTrue(r["reply"].startswith("[INFO] La semana que viene: "), r["reply"])
        self.assertIn("#17 vacunar 30/11 10:00", r["reply"])
        self.assertNotIn("#12", r["reply"])
        r, _ = turno("¿qué tengo esta semana?", llm("REM_INFO_LIST"), None, brain)
        self.assertEqual(r["reply"], "[INFO] Esta semana: 1\n#12 regar 29/11 09:00")

    def test_misma_hora_por_numero(self):
        # Límite 7 del log de Eric: dos a la misma hora salían en el orden de Brain.
        from Recordatorios import consultas
        a, b = pendiente(21, "b", "2026-11-29T09:00:00"), pendiente(3, "a", "2026-11-29T09:00:00")
        self.assertEqual([r["reminder_id"] for r in consultas.ordenar([a, b])], ["3", "21"])

    def test_crear_con_que_tengo_no_es_consultar(self):
        r, brain = turno("recuérdame que tengo que regar mañana a las 9 de la mañana",
                         llm("REM_CAPTURE", "tengo que regar", "29-11-2026", "09:00"))
        self.assertEqual(estado(r), "REM_CONFIRM")
        self.assertEqual(brain.listados[-1:], [{"include_closed": False, "limit": 50}])  # aviso de duplicados

    def test_no_pierde_el_recordatorio_a_medias(self):
        previo = llm("REM_CONFIRM", "comprar pienso", "20-08-2027", "17:00")
        r, brain = turno("qué tengo mañana", llm("REM_CAPTURE", "comprar pienso", "29-11-2026", "17:00"),
                         previo, FakeBrain(pendientes=[REGAR]))
        rem = r["agent_state"]["ModelParms"]["Reminder"]
        self.assertEqual((rem["Fecha"], rem["Hora"]), ("20-08-2027", "17:00"))
        self.assertIn("sigue a medias", r["reply"])
        self.assertEqual(brain.creados, [])


class TestMoverNoEsCrear(unittest.TestCase):
    """Fallo 1 del log de Eric: «avísame cuando pasa el del gas…» lleva «pasa» y «el del»,
    pero pide crear un recordatorio, no mover otro."""

    def test_avisame_cuando_pasa_el_del_gas_crea(self):
        r, brain = turno("avísame cuando pasa el del gas mañana a las 10",
                         llm("REM_CAPTURE", "cuando pasa el del gas", "29-11-2026", "10:00"),
                         None, BrainConOrden(pendientes=[REGAR, VACUNAR]))
        self.assertIsNone(r["agent_state"]["ModelParms"].get("PendienteMover"))
        # «a las 10» sin franja: pregunta mañana o tarde (antes: «¿Cuál muevo?»).
        self.assertEqual(r["reply"], "[SIGO] ¿A las 10 de la mañana o de la tarde?")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Texto"], "cuando pasa el del gas")

    def test_recuerdame_que_pasa_el_de_la_luz_crea(self):
        r, brain = turno("recuérdame que mañana a las 10 pasa el de la luz",
                         llm("REM_CAPTURE", "pasa el de la luz", "29-11-2026", "10:00"),
                         None, BrainConOrden(pendientes=[REGAR, VACUNAR]))
        self.assertIsNone(r["agent_state"]["ModelParms"].get("PendienteMover"))
        self.assertEqual(r["agent_state"]["ModelParms"].get("PendienteHora"), "10:00")

    def test_ayer_dice_que_ya_ha_pasado(self):
        # Antes preguntaba «¿A las 9 de la mañana o de la tarde?» para un día que ya pasó.
        r, _ = turno("recuérdame regar ayer a las 9", llm("REM_CAPTURE", "regar", "27-11-2026", "09:00"))
        self.assertIn("El 27/11/2026 ya ha pasado.", r["reply"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "REM_CAPTURE")
        # Y después se puede dar un día bueno.
        r, _ = turno("mañana a las 9 de la mañana", llm("REM_CAPTURE", "regar", "29-11-2026", "09:00"),
                     r["agent_state"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "REM_CONFIRM", r["reply"])

    def test_ayer_y_despues_manana_es_el_dia(self):
        # Con el LLM real: «Mañana» se tomaba por «de la mañana» y volvía a pedir el día.
        r, _ = turno("recuérdame regar ayer a las 9", llm("REM_CAPTURE", "regar", "27-11-2026", "09:00"))
        r, _ = turno("Mañana", llm("REM_CAPTURE", "regar", "29-11-2026", "09:00"), r["agent_state"])
        self.assertEqual(r["reply"], "[SIGO] ¿A las 9 de la mañana o de la tarde?")
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Fecha"], "29-11-2026")
        r, _ = turno("de la mañana", llm("REM_CAPTURE", "regar", "29-11-2026", "09:00"), r["agent_state"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Estado"], "REM_CONFIRM", r["reply"])
        self.assertEqual(r["agent_state"]["ModelParms"]["Reminder"]["Hora"], "09:00")

    def test_con_numero_sigue_siendo_mover(self):
        r, brain = turno("pasa el 14 a las 6 de la tarde y avísame",
                         llm("REM_CAPTURE", "", hora="18:00"),
                         None, BrainConOrden(pendientes=[REGAR, VACUNAR]))
        self.assertEqual(r["agent_state"]["ModelParms"]["PendienteMover"]["id"], "14")


class TestMoverPorHora(unittest.TestCase):
    """Límite 3 del log de Eric: «pasa el de las 9 a las 10» pedía el número."""

    def test_uno_a_esa_hora(self):
        brain = FakeBrain(pendientes=[REGAR, VACUNAR, ALARMA])
        r, _ = turno("pasa el de las 9 a las 10 de la mañana", llm("REM_CAPTURE", hora="10:00"), None, brain)
        self.assertEqual(estado(r), "REM_CONFIRM", r["reply"])
        self.assertIn('¿Muevo "regar" de las 09:00 a las 10:00?', r["reply"])
        r, _ = turno("cambia el de las siete y media a las 8 de la mañana", llm("REM_CAPTURE", hora="08:00"),
                     None, brain)
        self.assertIn("¿Muevo la alarma de las 07:30 a las 08:00?", r["reply"])

    def test_dos_a_esa_hora_pregunta_y_el_destino_es_la_otra(self):
        noche = pendiente(18, "cerrar", "2026-11-29T21:00:00")
        brain = FakeBrain(pendientes=[REGAR, noche, ALARMA])
        r, _ = turno("pasa el de las 9 a las 10 de la mañana", llm("REM_CAPTURE", hora="10:00"), None, brain)
        self.assertTrue(r["reply"].startswith("[ELIGE] ¿Cuál muevo?"), r["reply"])
        self.assertIn("#12", r["reply"])
        self.assertIn("#18", r["reply"])
        self.assertNotIn("#13", r["reply"])
        r, _ = turno("el 12", llm("REM_CAPTURE", hora="10:00"), r["agent_state"], brain)
        self.assertIn('¿Muevo "regar" de las 09:00 a las 10:00?', r["reply"])


class TestCambiarTonoOTexto(unittest.TestCase):
    """Límite 2 del log de Eric. Brain no tiene «modificar»: como al mover, PRIMERO se crea
    el nuevo (misma hora, con el cambio) y SOLO si sale bien se cancela el viejo."""

    def brain(self):
        return FakeBrain(pendientes=[REGAR, VACUNAR, ALARMA])

    def test_tono(self):
        brain = self.brain()
        r, _ = turno("cambia el tono del de regar a tono 2", llm("REM_CAPTURE", "regar", tono="tono2"), None, brain)
        self.assertEqual(estado(r), "REM_CONFIRM", r["reply"])
        self.assertEqual(r["reply"], '[CONFIRMA] ¿Cambio "regar" a tono2?\n29/11/2026 09:00')
        self.assertEqual(r["voice_reply"], "¿Cambio regar al tono 2?")
        self.assertEqual(brain.creados, [])  # hasta el «sí», nada
        r, brain = turno("sí", llm("REM_CREATE"), r["agent_state"], brain)
        self.assertEqual(brain.creados, [{"text": "regar", "scheduled_at": "2026-11-29 09:00", "tone": "tono2"}])
        self.assertEqual(brain.cancelados, ["12"])
        self.assertTrue(r["reply"].startswith('[OK] Cambiado: "regar"'), r["reply"])

    def test_texto(self):
        brain = self.brain()
        r, _ = turno("cambia el texto del 12 por regar el huerto", llm("REM_CAPTURE", "regar el huerto"),
                     None, brain)
        self.assertEqual(r["reply"], '[CONFIRMA] ¿Cambio "regar" por "regar el huerto"?\n29/11/2026 09:00')
        r, brain = turno("sí", llm("REM_CREATE"), r["agent_state"], brain)
        self.assertEqual(brain.creados[0]["text"], "regar el huerto")
        self.assertEqual(brain.cancelados, ["12"])

    def test_no_no_toca_nada(self):
        brain = self.brain()
        r, _ = turno("cambia el de regar al tono 3", llm("REM_CAPTURE", "regar", tono="tono3"), None, brain)
        r, brain = turno("no", llm("REM_CAPTURE"), r["agent_state"], brain)
        self.assertEqual((brain.creados, brain.cancelados), ([], []))

    def test_crear_con_tono_no_es_cambiar(self):
        r, brain = turno("recuérdame regar mañana a las 9 de la mañana con el tono 2",
                         llm("REM_CAPTURE", "regar", "29-11-2026", "09:00", "tono2"), None, self.brain())
        self.assertIsNone(r["agent_state"]["ModelParms"].get("PendienteMover"))
        self.assertEqual(estado(r), "REM_CONFIRM", r["reply"])


if __name__ == "__main__":
    unittest.main()
