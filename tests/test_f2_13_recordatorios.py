"""F2-13, auditoría de Recordatorios: fechas y horas que lee el código, no el LLM.

La rama samuel-auditoria-recordatorios traía los arreglos sin test; estos tests los fijan.
En cada uno el LLM simulado propone lo que se equivocaba (la hora inventada, el día mal
contado, el número de otro recordatorio) y el código tiene que dar lo mismo que si el LLM
acertara. Nada se crea ni se cancela sin un «sí».

    python -X utf8 -m unittest tests.test_f2_13_recordatorios -v
"""

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_recordatorios as tr  # noqa: E402
from Recordatorios import fechas  # noqa: E402

# tr.AHORA = sábado 28-11-2026 12:00


def recordatorio(r):
    return r["agent_state"]["ModelParms"]["Reminder"]


class HoraNoDichaTest(unittest.TestCase):
    """«Recuérdame regar mañana»: el LLM a veces se inventa las 09:00. Hay que preguntar."""

    def test_sin_hora_pregunta(self):
        for frase in ("Recuérdame regar mañana", "Avísame en un rato de regar"):
            with self.subTest(frase=frase):
                r, brain = tr.turno(frase, tr.llm("REM_CONFIRM", texto="regar", fecha="29-11-2026",
                                                  hora="09:00"))
                self.assertEqual(tr.estado(r), "REM_CAPTURE", r["reply"])
                self.assertEqual(recordatorio(r)["Hora"], "")
                self.assertEqual(brain.creados, [])

    def test_con_hora_la_respeta(self):
        r, _ = tr.turno("Recuérdame regar mañana a las 9 de la mañana",
                        tr.llm("REM_CONFIRM", texto="regar", fecha="29-11-2026", hora="09:00"))
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])
        self.assertEqual(recordatorio(r)["Hora"], "09:00")


class DiaNombradoTest(unittest.TestCase):
    """«pasado mañana», «el lunes», «el 1 de enero»: el día lo cuenta el código."""

    def crear(self, frase, fecha_llm):
        r, brain = tr.turno(frase, tr.llm("REM_CONFIRM", texto="regar", fecha=fecha_llm, hora="10:00"))
        self.assertEqual(brain.creados, [])
        return r

    def test_pasado_manana(self):
        r = self.crear("Recuérdame regar pasado mañana a las 10 de la mañana", "29-11-2026")
        self.assertEqual(recordatorio(r)["Fecha"], "30-11-2026", r["reply"])

    def test_el_lunes(self):
        # Sábado 28: el lunes es el 30. El LLM no sabe el día de la semana y cuenta mal.
        r = self.crear("Recuérdame regar el lunes a las 10 de la mañana", "02-12-2026")
        self.assertEqual(recordatorio(r)["Fecha"], "30-11-2026", r["reply"])

    def test_el_1_de_enero_es_el_que_viene(self):
        r = self.crear("Recuérdame regar el 1 de enero a las 10 de la mañana", "01-01-2026")
        self.assertEqual(recordatorio(r)["Fecha"], "01-01-2027", r["reply"])
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])

    def test_corregido_manda_el_llm(self):
        # Dos días distintos: es una corrección y la entiende el LLM.
        self.assertIsNone(fechas.dia_nombrado("para manana no para pasado manana", tr.AHORA.date()))


class MinutosYHorasTest(unittest.TestCase):
    """Los minutos y la hora en 24 h los lee el código."""

    def hora(self, frase, hora_llm):
        r, _ = tr.turno(frase, tr.llm("REM_CONFIRM", texto="regar", fecha="28-11-2026", hora=hora_llm))
        return r

    def test_24h_con_hora_del_llm_en_12h(self):
        r = self.hora("Pon una alarma para regar a las 21:30", "09:30")
        self.assertEqual(recordatorio(r)["Hora"], "21:30", r["reply"])

    def test_menos_cuarto_de_la_noche(self):
        r = self.hora("Recuérdame regar a las 9 menos cuarto de la noche", "21:00")
        self.assertEqual(recordatorio(r)["Hora"], "20:45", r["reply"])

    def test_y_cuarto(self):
        r = self.hora("Recuérdame regar a las 5 y cuarto de la tarde", "17:00")
        self.assertEqual(recordatorio(r)["Hora"], "17:15", r["reply"])

    def test_a_mediodia(self):
        r, _ = tr.turno("Recuérdame regar mañana a mediodía",
                        tr.llm("REM_CONFIRM", texto="regar", fecha="29-11-2026", hora=""))
        self.assertEqual(recordatorio(r)["Hora"], "12:00", r["reply"])
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])

    def test_en_treinta_y_cinco_minutos(self):
        self.assertEqual(fechas.minutos_relativos("en treinta y cinco minutos"), 35)

    def test_cantidad_no_es_otra_hora(self):
        r = self.hora("Recuérdame dar de comer a las 2 vacas a las 5 de la tarde", "17:00")
        self.assertNotIn("Creo uno cada vez", r["reply"])
        self.assertEqual(recordatorio(r)["Hora"], "17:00", r["reply"])


class CatalanTest(unittest.TestCase):
    def test_a_les_nou_pregunta_mati_o_tarda(self):
        # «a las 9» pregunta mañana o tarde; «a les nou» tiene que hacer lo mismo.
        r, brain = tr.turno("Recorda'm regar demà a les nou",
                            tr.llm("REM_CONFIRM", texto="regar", fecha="29-11-2026", hora="09:00"))
        self.assertEqual(tr.estado(r), "REM_CAPTURE", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_minuts(self):
        self.assertEqual(fechas.minutos_relativos("d aqui a deu minuts"), 10)
        self.assertEqual(fechas.minutos_relativos("en mitja hora"), 30)


class CambioDeHoraTest(unittest.TestCase):
    def test_las_2_y_media_del_ultimo_domingo_de_marzo_no_existen(self):
        self.assertTrue(fechas.hora_inexistente(datetime(2027, 3, 28, 2, 30)))
        self.assertFalse(fechas.hora_inexistente(datetime(2027, 3, 28, 3, 30)))
        self.assertFalse(fechas.hora_inexistente(datetime(2027, 3, 21, 2, 30)))
        r, brain = tr.turno("Recuérdame regar el 28 de marzo de 2027 a las 2:30 de la madrugada",
                            tr.llm("REM_CONFIRM", texto="regar", fecha="28-03-2027", hora="02:30"))
        self.assertIn("cambio de hora", r["reply"])
        self.assertEqual(tr.estado(r), "REM_CAPTURE")
        self.assertEqual(brain.creados, [])


class CancelarTest(unittest.TestCase):
    def brain(self):
        return tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA, tr.VACUNAR, tr.REGAR_HUERTO])

    def pedir(self, frase, rid="", brain=None, previo=None):
        brain = brain or self.brain()
        respuesta = tr.llm("REM_CANCEL")
        respuesta["ModelParms"]["Reminder"]["ReminderId"] = rid
        r, _ = tr.turno(frase, respuesta, previo, brain)
        return r, brain

    def test_numero_del_llm_que_el_usuario_no_dice(self):
        r, brain = self.pedir("cancela el de vacunar", "12")
        self.assertIn("¿Cancelo el #14 vacunar cerdas", r["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_numero_dicho_vale(self):
        r, _ = self.pedir("cancela el 12", "12")
        self.assertIn("¿Cancelo el #12 regar", r["reply"])

    def test_no_el_otro(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.VACUNAR])
        r1, _ = self.pedir("cancela el 12", "12", brain)
        self.assertIn("¿Cancelo el #12", r1["reply"])
        r2, _ = tr.turno("no, el otro", tr.llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertIn("¿Cancelo el #14 vacunar cerdas", r2["reply"])
        self.assertEqual(brain.cancelados, [])
        r3, _ = tr.turno("sí", tr.llm("REM_CANCEL"), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["14"])

    def test_no_el_otro_sin_otro(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR])
        r1, _ = self.pedir("cancela el 12", "12", brain)
        r2, _ = tr.turno("no, el otro", tr.llm("REM_CANCEL"), r1["agent_state"], brain)
        self.assertIn("No tienes otro", r2["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_por_la_hora(self):
        r, brain = self.pedir("cancela el de las 9")
        self.assertIn("¿Cancelo el #12 regar", r["reply"])
        self.assertEqual(brain.cancelados, [])

    def test_el_que_encaja_con_mas_palabras(self):
        r, _ = self.pedir("borra el de regar el huerto")
        self.assertIn("¿Cancelo el #15 regar huerto", r["reply"])


class ConsultaTest(unittest.TestCase):
    def test_lista_mis_alarmas(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA])
        for frase in ("lista mis alarmas", "muéstrame los recordatorios"):
            with self.subTest(frase=frase):
                r, _ = tr.turno(frase, tr.llm("REM_WAITING_REQUEST",
                                              msg="Dime qué recordatorio quieres crear"), None, brain)
                self.assertEqual(tr.estado(r), "REM_INFO_LIST", r["reply"])
                self.assertIn("regar", r["reply"])


if __name__ == "__main__":
    unittest.main()
