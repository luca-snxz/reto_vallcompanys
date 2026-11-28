"""F2-03 (issue #42): tras «¿Cancelo el #12?», un «sí» con OTRO número no cancela el #12.

«vale, cancela el 13» o «sí, el número 13» vuelven a preguntar «¿Cancelo el #13?». Un «sí» solo
vale para el recordatorio que se preguntó: `cancel_reminder` nunca recibe otro id.

Ejecutar desde la raíz del repo:
    python -X utf8 -m unittest tests.test_f2_03_cancelar_otro -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_recordatorios import ALARMA, REGAR, VACUNAR, FakeBrain, estado, llm, turno  # noqa: E402


def respuesta_cancel(rid=""):
    """Lo que devuelve el LLM en REM_CANCEL, con el ReminderId que haya entendido."""
    respuesta = llm("REM_CANCEL")
    respuesta["ModelParms"]["Reminder"]["ReminderId"] = rid
    return respuesta


def pendiente_cancelar(resultado):
    return (resultado["agent_state"]["ModelParms"].get("PendienteCancelar") or {}).get("id")


class CancelarOtroNumeroTest(unittest.TestCase):

    def preguntar_por_el_12(self):
        """Primer turno: «cancela el recordatorio 12» -> «¿Cancelo el #12…?» (sin cancelar)."""
        brain = FakeBrain(pendientes=[REGAR, ALARMA, VACUNAR])
        r1, brain = turno("cancela el recordatorio 12", respuesta_cancel("12"), None, brain)
        self.assertIn("¿Cancelo el #12", r1["reply"])
        self.assertEqual(pendiente_cancelar(r1), "12")
        return r1, brain

    def assert_pregunta_por_el_13(self, frase, rid_llm):
        r1, brain = self.preguntar_por_el_12()
        r2, brain = turno(frase, respuesta_cancel(rid_llm), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, [], f"{frase!r} (LLM: {rid_llm!r}) ha cancelado")
        self.assertEqual(estado(r2), "REM_CANCEL", frase)
        self.assertIn("¿Cancelo el #13", r2["reply"], frase)
        self.assertEqual(pendiente_cancelar(r2), "13", frase)
        self.assertFalse(r2["delete_conversation"], frase)
        return r2, brain

    # --- Los dos casos del issue (#42): el LLM entiende el 13 ---

    def test_vale_cancela_el_13(self):
        self.assert_pregunta_por_el_13("vale, cancela el 13", "13")

    def test_si_el_numero_13(self):
        self.assert_pregunta_por_el_13("sí, el número 13", "13")

    # --- El número lo lee el código, diga lo que diga el LLM ---

    def test_numero_solo_en_el_texto(self):
        for frase in ("vale, cancela el 13", "sí, el número 13", "sí, la 13", "vale, el #13",
                      "ok, el recordatorio 13", "sí, la alarma 13"):
            with self.subTest(frase=frase):
                self.assert_pregunta_por_el_13(frase, "")

    def test_el_llm_copia_el_12_pero_dice_el_13(self):
        # El LLM repite el número que se estaba preguntando: manda lo que ha dicho el usuario.
        for frase in ("vale, cancela el 13", "sí, el número 13"):
            with self.subTest(frase=frase):
                self.assert_pregunta_por_el_13(frase, "12")

    def test_numero_en_palabras_lo_da_el_llm(self):
        # «el trece»: el código no lee números en palabras; si el LLM entiende 13, se pregunta.
        self.assert_pregunta_por_el_13("vale, cancela el trece", "13")

    def test_no_el_13(self):
        # Corregir el número con un «no» también pregunta por el otro (no «no cancelo nada»).
        self.assert_pregunta_por_el_13("no, el 13", "13")

    # --- Después se confirma el 13 y solo se cancela el 13 ---

    def test_si_al_13_cancela_solo_el_13(self):
        r2, brain = self.assert_pregunta_por_el_13("vale, cancela el 13", "13")
        r3, brain = turno("sí", respuesta_cancel("13"), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["13"])
        self.assertIn("Cancelado", r3["reply"])

    def test_no_al_13_no_cancela_ninguno(self):
        r2, brain = self.assert_pregunta_por_el_13("sí, el número 13", "13")
        r3, brain = turno("no", llm("REM_EXIT"), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, [])
        self.assertIn("no cancelo nada", r3["reply"])

    def test_otro_que_no_existe(self):
        r1, brain = self.preguntar_por_el_12()
        r2, brain = turno("vale, cancela el 99", respuesta_cancel("99"), r1["agent_state"], brain)
        self.assertIn("No encuentro el recordatorio 99", r2["reply"])
        self.assertIsNone(pendiente_cancelar(r2))
        # Un «sí» después no cancela nada: ya no hay ninguno preguntado.
        r3, brain = turno("sí", respuesta_cancel(""), r2["agent_state"], brain)
        self.assertEqual(brain.cancelados, [])

    # --- Lo que ya funcionaba sigue igual ---

    def test_si_a_secas_cancela_el_preguntado(self):
        for frase in ("sí", "vale", "sí, cancélalo"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                turno(frase, respuesta_cancel(""), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, ["12"], frase)

    def test_si_con_el_mismo_numero_cancela(self):
        for frase in ("sí, el 12", "vale, cancela el 12", "sí, el número 12"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                turno(frase, respuesta_cancel("12"), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, ["12"], frase)

    def test_si_a_secas_aunque_el_llm_invente_otro_numero(self):
        # El usuario no ha dicho ningún número: su «sí» es al #12 que se le preguntó.
        r1, brain = self.preguntar_por_el_12()
        turno("sí", respuesta_cancel("13"), r1["agent_state"], brain)
        self.assertEqual(brain.cancelados, ["12"])

    def test_la_hora_o_el_dia_no_son_un_numero_de_recordatorio(self):
        # El #12 es «regar» del 29/11 a las 09:00.
        for frase in ("sí, el de las 9", "sí, el de las 9:00", "vale, el del 29",
                      "sí, el 29 de noviembre"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                turno(frase, respuesta_cancel(""), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, ["12"], frase)

    def test_cancel_reminder_nunca_recibe_otro_id(self):
        # Ninguna frase con otro número cancela en el mismo turno: ni el 12 ni el 13.
        for frase in ("vale, cancela el 13", "sí, el número 13", "sí, cancela el 13 y el 14",
                      "venga, el 14", "sí sí, el 13", "de acuerdo, borra el 13"):
            for rid in ("", "12", "13"):
                with self.subTest(frase=frase, llm=rid):
                    r1, brain = self.preguntar_por_el_12()
                    r2, brain = turno(frase, respuesta_cancel(rid), r1["agent_state"], brain)
                    self.assertEqual(brain.cancelados, [], f"{frase!r} (LLM: {rid!r})")
                    self.assertNotEqual(pendiente_cancelar(r2), "12", f"{frase!r} (LLM: {rid!r})")


class SoloConfirmaElUsuarioTest(unittest.TestCase):
    """Visto probando F2-03 con el LLM real: tras «¿Cancelo el #101?», «¿el 101 es el de regar?»
    canceló el #101 (2 de 2), porque el LLM devolvía REM_CANCEL con ese número y eso bastaba.
    Ahora confirma el código con las palabras del usuario: un «sí» o una orden de cancelarlo."""

    def preguntar_por_el_12(self):
        brain = FakeBrain(pendientes=[REGAR, ALARMA, VACUNAR])
        r1, brain = turno("cancela el recordatorio 12", respuesta_cancel("12"), None, brain)
        self.assertIn("¿Cancelo el #12", r1["reply"])
        return r1, brain

    def test_una_pregunta_no_cancela_aunque_el_llm_diga_rem_cancel(self):
        for frase in ("¿el 12 es el de regar?", "el 12 cuál era", "¿y el 12 a qué hora es?", "el 12"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                r2, brain = turno(frase, respuesta_cancel("12"), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, [], frase)
                # Se vuelve a preguntar por el mismo: con un «sí» después, sí se cancela.
                self.assertIn("¿Cancelo el #12", r2["reply"], frase)
                turno("sí", respuesta_cancel(""), r2["agent_state"], brain)
                self.assertEqual(brain.cancelados, ["12"], frase)

    def test_orden_de_cancelar_ese_cancela(self):
        for frase in ("bórralo", "quítalo", "elimínalo", "bórralo ya", "cancela el 12", "borra ese",
                      "venga, bórralo"):
            for rid in ("", "12"):
                with self.subTest(frase=frase, llm=rid):
                    r1, brain = self.preguntar_por_el_12()
                    turno(frase, respuesta_cancel(rid), r1["agent_state"], brain)
                    self.assertEqual(brain.cancelados, ["12"], f"{frase!r} (LLM: {rid!r})")

    def test_cancelar_a_secas_sigue_siendo_salir(self):
        # Regla 6: «cancelar» o «cancélalo» a secas es salir; no se cancela nada.
        for frase in ("cancela", "cancelar", "cancélalo"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                r2, brain = turno(frase, llm("REM_EXIT"), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, [], frase)
                self.assertTrue(r2["delete_conversation"], frase)

    def test_un_no_con_orden_no_cancela(self):
        for frase in ("no, bórralo no", "no lo borres"):
            with self.subTest(frase=frase):
                r1, brain = self.preguntar_por_el_12()
                turno(frase, respuesta_cancel("12"), r1["agent_state"], brain)
                self.assertEqual(brain.cancelados, [], frase)


if __name__ == "__main__":
    unittest.main()
