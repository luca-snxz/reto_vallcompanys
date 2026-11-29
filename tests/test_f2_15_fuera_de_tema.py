"""F2-15: una pregunta fuera de tema con un día («¿Qué tiempo hará mañana?») no es un recordatorio.

Visto en el banco con el LLM real (escenario R2, 29/11): el LLM contestaba bien (recordatorio
vacío, REM_WAITING_REQUEST, «Puedo crear o consultar recordatorios.»), pero
`corregir_dia_nombrado` (F2-13) leía «mañana» en la frase y ponía la fecha, y la validación
preguntaba «¿A qué hora?». Ahora el código solo cuenta el día si hay un recordatorio en marcha:
el LLM ha sacado algún dato, o el agente acaba de preguntar algo (REM_CAPTURE / REM_CONFIRM).

    python -X utf8 -m unittest tests.test_f2_15_fuera_de_tema -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_recordatorios as tr  # noqa: E402

# tr.AHORA = sábado 28-11-2026 12:00
FUERA_DE_TEMA = "Puedo crear o consultar recordatorios."


def recordatorio(r):
    return r["agent_state"]["ModelParms"]["Reminder"]


class FueraDeTemaConDiaTest(unittest.TestCase):
    def test_pregunta_con_dia_no_pide_hora(self):
        for frase in ("¿Qué tiempo hará mañana?", "¿Qué tiempo hará pasado mañana?",
                      "¿Abren el mercado el lunes?", "¿Qué se celebra el 1 de enero?"):
            with self.subTest(frase=frase):
                r, brain = tr.turno(frase, tr.llm("REM_WAITING_REQUEST", msg=FUERA_DE_TEMA))
                self.assertEqual(tr.estado(r), "REM_WAITING_REQUEST", r["reply"])
                self.assertEqual(recordatorio(r)["Fecha"], "")
                self.assertIn("recordatorios", r["reply"].lower())
                self.assertNotIn("qué hora", r["reply"].lower())
                self.assertFalse(r["delete_conversation"])
                self.assertEqual(brain.creados, [])


class RecordatorioConDiaSigueIgualTest(unittest.TestCase):
    def test_alarma_para_manana_pide_la_hora(self):
        r, brain = tr.turno("Ponme una alarma para mañana", tr.llm("REM_CAPTURE", fecha="29-11-2026"))
        self.assertEqual(tr.estado(r), "REM_CAPTURE", r["reply"])
        self.assertEqual(recordatorio(r)["Fecha"], "29-11-2026")
        self.assertIn("hora", r["reply"].lower())
        self.assertEqual(brain.creados, [])

    def test_manana_como_respuesta_aunque_el_llm_no_ponga_fecha(self):
        """«Ponme una alarma» → «¿Para qué día y a qué hora?» → «mañana»: el código pone el día."""
        r1, _ = tr.turno("Ponme una alarma", tr.llm("REM_CAPTURE"))
        self.assertEqual(tr.estado(r1), "REM_CAPTURE", r1["reply"])
        r2, brain = tr.turno("mañana", tr.llm("REM_CAPTURE"), r1["agent_state"])
        self.assertEqual(tr.estado(r2), "REM_CAPTURE", r2["reply"])
        self.assertEqual(recordatorio(r2)["Fecha"], "29-11-2026")
        self.assertIn("hora", r2["reply"].lower())
        self.assertEqual(brain.creados, [])

    def test_pasado_manana_lo_sigue_contando_el_codigo(self):
        """El arreglo de F2-13 sigue: con texto, el día mal contado por el LLM se corrige."""
        r, _ = tr.turno("Recuérdame regar pasado mañana a las 10 de la mañana",
                        tr.llm("REM_CONFIRM", texto="regar", fecha="29-11-2026", hora="10:00"))
        self.assertEqual(recordatorio(r)["Fecha"], "30-11-2026", r["reply"])


if __name__ == "__main__":
    unittest.main()
