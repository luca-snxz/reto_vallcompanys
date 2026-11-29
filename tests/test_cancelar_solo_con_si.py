"""Recordatorios: un recordatorio YA creado solo se cancela con un «sí» del usuario.

Revisión de código del 29/11: tras «¿Cancelo el #12?», bastaba con que el LLM devolviera
REM_CANCEL con ReminderId 12 para cancelarlo, dijera lo que dijera el usuario
(«¿a qué hora era ese?» cancelaba el #12). Regla de CLAUDE.md: «nada se crea ni se cancela
sin un sí». Brain falso, sin red (FakeBrain de test_recordatorios).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_recordatorios as tr  # noqa: E402  (módulo, no clases: así sus tests no se ejecutan dos veces)

NO_SON_SI = (
    "¿a qué hora era ese?",  # la frase de la revisión
    "a que hora era ese",    # igual, sin signos (así llega a veces del reloj)
    "el 12",
    "el doce",
    "gracias",
    "y el de mañana",
)


def respuesta_cancelar(rid="12"):
    respuesta = tr.llm("REM_CANCEL")
    respuesta["ModelParms"]["Reminder"]["ReminderId"] = rid
    return respuesta


class CancelarSoloConSiTest(unittest.TestCase):
    def pregunta(self, brain):
        r, _ = tr.turno("cancela el recordatorio 12", respuesta_cancelar(), None, brain)
        self.assertIn("¿Cancelo el #12", r["reply"])
        self.assertEqual(brain.cancelados, [])
        return r

    def test_lo_que_no_es_si_no_cancela_aunque_el_llm_diga_cancelar(self):
        for frase in NO_SON_SI:
            with self.subTest(frase=frase):
                brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA])
                r = self.pregunta(brain)
                r, _ = tr.turno(frase, respuesta_cancelar(), r["agent_state"], brain)
                self.assertEqual(brain.cancelados, [])
                self.assertNotIn("Cancelado", r["reply"])
                self.assertFalse(r["delete_conversation"])

    def test_sin_si_vuelve_a_preguntar_y_luego_si_cancela(self):
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA])
        r = self.pregunta(brain)
        r, _ = tr.turno("¿a qué hora era ese?", respuesta_cancelar(), r["agent_state"], brain)
        # Nada tocado y vuelve a preguntar: la misma pregunta o la lista («¿Cuál cancelo?»).
        self.assertEqual(brain.cancelados, [])
        self.assertNotIn("Cancelado", r["reply"])
        self.assertTrue("¿Cancelo el #12" in r["reply"] or "¿Cuál cancelo?" in r["reply"], r["reply"])
        if "¿Cancelo el #12" not in r["reply"]:
            r, _ = tr.turno("cancela el 12", respuesta_cancelar(), r["agent_state"], brain)
            self.assertIn("¿Cancelo el #12", r["reply"])
            self.assertEqual(brain.cancelados, [])
        r, _ = tr.turno("sí", respuesta_cancelar(), r["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])
        self.assertIn("Cancelado", r["reply"])

    def test_si_cancela_aunque_el_llm_no_diga_cancelar(self):
        # El que decide es el código: «sí» a «¿Cancelo el #12?» cancela aunque el LLM proponga otra cosa.
        brain = tr.FakeBrain(pendientes=[tr.REGAR, tr.ALARMA])
        r = self.pregunta(brain)
        tr.turno("sí", tr.llm("REM_CAPTURE"), r["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])


if __name__ == "__main__":
    unittest.main()
