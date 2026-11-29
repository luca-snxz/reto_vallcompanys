"""F2-12: lo que salió mal en el reloj el 29/11 a las 03:27-03:31 (PC de Samuel).

- «Hazme un recordatorio» → «De aquí un minuto» → resumen 03:28 → «Sí» a las 03:28:04 →
  «El 29/11 a las 03:28 ya ha pasado». Cada mensaje tarda ~30 s: una alarma «en 1 minuto» no
  se podía crear nunca. Ahora se propone la hora nueva y se vuelve a confirmar.
- «Dime cuantas grajas tengo» dentro de Recordatorios → «Dime qué recordatorio quieres crear».
  «grajas» es como escribió la voz «granjas»: ahora se ve que es de PedidoPienso.
"""

import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_recordatorios as tr  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402


class AgenteConReloj(ReminderAgent):
    AHORA = datetime(2026, 11, 29, 3, 27, 33)

    def ahora(self):
        return self.AHORA


def turno(texto, llm, previo, brain, ahora):
    AgenteConReloj.AHORA = ahora
    agente = AgenteConReloj({"user_text": texto, "previous_state": previo}, brain.api())
    agente.set_llm_response(copy.deepcopy(llm))
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


def reminder(r):
    return r["agent_state"]["ModelParms"]["Reminder"]


class AlarmaEnUnMinutoTest(unittest.TestCase):
    def resumen(self, brain):
        r = turno("De aquí un minuto.", tr.llm("REM_CAPTURE"), None, brain,
                  datetime(2026, 11, 29, 3, 27, 33))
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])
        self.assertEqual(reminder(r)["Hora"], "03:28")
        return r

    def test_si_tarde_propone_hora_nueva_y_no_crea(self):
        brain = tr.FakeBrain()
        r = self.resumen(brain)
        llm_si = tr.llm("REM_CREATE", fecha="29-11-2026", hora="03:28")
        r = turno("Sí", llm_si, r["agent_state"], brain, datetime(2026, 11, 29, 3, 28, 4))
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])
        self.assertIn("03:28 ya han pasado", r["reply"])
        self.assertIn("¿La pongo a las 03:30?", r["reply"])
        self.assertEqual(reminder(r)["Hora"], "03:30")
        self.assertEqual(brain.creados, [])  # regla 5: falta el «sí» a la hora nueva
        # Segundo «sí», 30 s después: se crea justo lo que se ha enseñado.
        r = turno("Sí", tr.llm("REM_CREATE", fecha="29-11-2026", hora="03:30"), r["agent_state"], brain,
                  datetime(2026, 11, 29, 3, 28, 35))
        self.assertEqual(len(brain.creados), 1, r["reply"])
        self.assertIn("03:30", str(brain.creados[0]))

    def test_no_tarde_no_propone_nada(self):
        brain = tr.FakeBrain()
        r = self.resumen(brain)
        r = turno("No", tr.llm("REM_CAPTURE", fecha="29-11-2026", hora="03:28"), r["agent_state"], brain,
                  datetime(2026, 11, 29, 3, 28, 4))
        self.assertNotIn("¿La pongo", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_mucho_despues_sigue_siendo_error(self):
        brain = tr.FakeBrain()
        r = self.resumen(brain)
        r = turno("Sí", tr.llm("REM_CREATE", fecha="29-11-2026", hora="03:28"), r["agent_state"], brain,
                  datetime(2026, 11, 29, 4, 0, 0))
        self.assertIn("ya ha pasado", r["reply"])
        self.assertNotIn("¿La pongo", r["reply"])
        self.assertEqual(brain.creados, [])


class GranjasDentroDeRecordatoriosTest(unittest.TestCase):
    def test_grajas_es_del_otro_agente(self):
        for frase in ("Dime cuantas grajas tengo", "Dime cuantas granjas tengo"):
            with self.subTest(frase=frase):
                r = turno(frase, tr.llm("REM_WAITING_REQUEST"), None, tr.FakeBrain(),
                          datetime(2026, 11, 29, 3, 31, 36))
                self.assertNotEqual(r["reply"], "Dime qué recordatorio quieres crear.")
                self.assertIn("pienso", r["reply"].lower())


class LineaViejaEnCanRoviraTest(unittest.TestCase):
    """Reloj 03:47-03:50: el LLM se quedó con «CM 11000 kg silo 2» mientras Samuel cambiaba de
    silo; el error no cambiaba y salía «Esa regla no me la puedo saltar» aunque no insistía.
    Turnos y JSON del LLM copiados de registros/ (lo que pasó de verdad)."""

    TURNOS = [
        ("Quiero hacer un pedido para Can Rovira, para el Silo 1 de CM20, 5.000 kilitos.", "PP_CONFIRM",
         "Can Rovira", [("CM20", "Silo 1", "5000")], ""),
        ("No, quiero para el silo 2", "PP_CAPTURE", "0003", [("CM-20", "2", "5000")], "04"),
        ("Pues entonces, CM30, 11.000 kilitos.", "PP_CAPTURE", "0003", [("CM30", "2", "11000")], "04"),
        ("Pues para el silo 3, 7.000", "PP_CAPTURE", "0003", [("CM-30", "2", "11000"), ("CM-30", "3", "7000")], "04"),
        ("Pues CM40, lo que te he dicho.", "PP_CAPTURE", "0003", [("CM-40", "2", 11000), ("CM-40", "3", 7000)], "04"),
        ("En el siglo III, 9.000 kilos de CM40.", "PP_CAPTURE", "0003", [("CM-40", "2", "11000"), ("CM-40", "3", "9000")], "04"),
    ]

    def test_dice_lo_que_lleva_y_no_que_insiste(self):
        import test_f2_10_base_de_datos as td
        brain = td.BrainDatos()
        r = None
        respuestas = []
        for texto, estado_llm, granja, lineas, lote in self.TURNOS:
            p = td.pedido(granja, lineas, lote=lote)
            p["FechaPedido"] = "20261130" if lote else ""
            r = td.turno(brain, texto, estado_llm, [p], r["agent_state"] if r else None)
            respuestas.append(r["reply"])
        # «para el silo 3, 7.000»: ya enseña las dos líneas, así se ve la de 11000 que sobra.
        self.assertIn("Llevo: CM-30 11000 kg silo 2, 7000 kg silo 3.", respuestas[3])
        # «En el siglo III, 9.000 kilos de CM40»: cambió el pedido, no insistió.
        self.assertNotIn("no me la puedo saltar", respuestas[5])
        self.assertIn("Llevo: CM-40 11000 kg silo 2, 9000 kg silo 3.", respuestas[5])
        self.assertEqual(brain.creados, [])

    def test_insistir_igual_sigue_diciendo_que_no_se_puede(self):
        import test_f2_10_base_de_datos as td
        brain = td.BrainDatos()
        p = [td.pedido("0003", [("CM-30", "1", "5000")], lote="04")]
        r = td.turno(brain, "5000 de CM-30 en el silo 1 de la granja 3", "PP_CAPTURE", p)
        r = td.turno(brain, "me da igual, ponlo", "PP_CAPTURE", p, r["agent_state"])
        self.assertIn("no me la puedo saltar", r["reply"])
        self.assertNotIn("Llevo:", r["reply"])


if __name__ == "__main__":
    unittest.main()
