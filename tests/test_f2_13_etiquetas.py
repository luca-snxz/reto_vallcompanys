"""F2-13: toda respuesta de nuestros dos agentes lleva etiqueta de tarjeta. Sin red.

El reloj pinta una respuesta SIN etiqueta como «Brain charlando» (no ha elegido agente) y
enseña cómo pedir una tarea. Por eso ninguna respuesta nuestra puede salir sin etiqueta: lo
que no tiene otra sale con [SIGO] (docs/decisiones/2026-11-29-respuestas-siempre-con-etiqueta.md).

Dos partes:
1. Rutas a mano de los dos agentes: preguntas, salir, ruido de voz, otro agente, Brain caído,
   el LLM con textos raros o vacíos, crear, confirmar, consultas.
2. «Espía»: se pasan los tests de conversaciones ya escritos (test_conversaciones_reloj,
   test_recordatorios, test_pruebas_voz_2911, test_tarjetas) guardando cada `reply` que
   sale de build_result, y todas tienen que empezar por una etiqueta conocida.
"""

import copy
import io
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_dividir as td  # noqa: E402
import test_recordatorios as tr  # noqa: E402
from PedidoPienso import tarjetas  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402

ETIQUETA = re.compile(r"^\[(" + "|".join(tarjetas.TARJETAS) + r")\] \S")

turno_pienso = td.AgenteDividirTest.turno


def pienso(brain, texto, estado_llm, pedido_llm=None, previo=None, msg="", voz=None):
    """Como test_dividir, pero con el texto que propone el LLM (Message_text)."""
    agente = PedidoPiensoAgent({"user_text": texto, "previous_state": previo}, brain)
    agente.set_llm_response({
        "ModelName": "PedidoPienso",
        "ModelParms": {"Pedido": [copy.deepcopy(pedido_llm)] if pedido_llm else [],
                       "Estado": estado_llm, "Validado": "No"},
        "Message_text": msg, "Message_voice": msg if voz is None else voz,
    })
    agente.validateResponse()
    agente.processResponse()
    return agente.build_result()


class BrainCaido(dict):
    """Todos los helpers de Brain lanzan excepción."""

    def __init__(self):
        super().__init__()

        def falla(*_args, **_kwargs):
            raise RuntimeError("Brain no responde")

        for nombre in ("get_farms", "get_farm", "get_farm_lots", "get_farm_silos",
                       "get_farm_program", "get_piensos", "create_pedido"):
            self[nombre] = falla


class ConEtiqueta:
    def comprobar(self, r, contexto=""):
        reply = r["reply"]
        self.assertRegex(reply, ETIQUETA, f"{contexto}: {reply!r}")
        # La voz nunca lleva etiqueta (el reloj la leería).
        self.assertIsNone(tarjetas.de_texto(r["voice_reply"]), f"{contexto}: {r['voice_reply']!r}")


class TarjetasTest(unittest.TestCase):
    def test_sigo_es_una_tarjeta_conocida(self):
        self.assertIn(tarjetas.SIGO, tarjetas.TARJETAS)
        self.assertEqual(tarjetas.poner("¿Para qué granja?", tarjetas.SIGO), "[SIGO] ¿Para qué granja?")
        self.assertEqual(tarjetas.quitar("[SIGO] Hola"), "Hola")
        self.assertEqual(tarjetas.de_texto("[sigo] Hola"), tarjetas.SIGO)


class PedidoPiensoEtiquetasTest(ConEtiqueta, unittest.TestCase):
    def test_primer_mensaje_y_preguntas(self):
        casos = [
            ("Quiero pedir pienso", "PP_WAITING_REQUEST", None),
            ("Quiero pedir pienso", "PP_CAPTURE", None),
            ("Para la granja 1", "PP_CAPTURE", td.pedido("0001")),
            ("5000 kilos de CC-31 para la granja 2", "PP_CAPTURE", td.pedido("0002", ("CC-31", [(5000, "")]))),
            ("5000 kilos de CC-31 en el silo 1 de la granja 2", "PP_CAPTURE",
             td.pedido("0002", ("CC-31", [(5000, "1")]))),
            ("5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
             td.pedido("0001", ("CC-21", [(5000, "1")]))),
            ("1000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE",
             td.pedido("0001", ("CC-21", [(1000, "1")]))),
            ("pienso para la granja 7", "PP_CAPTURE", td.pedido("0007")),
            ("pienso para la granja 999", "PP_CAPTURE", td.pedido("0999")),
            ("Sí", "PP_CREATE", None),
            ("No", "PP_CAPTURE", None),
            ("Hola", "PP_WAITING_REQUEST", None),
        ]
        for texto, estado_llm, pedido_llm in casos:
            with self.subTest(texto=texto, estado=estado_llm):
                self.comprobar(pienso(td.FakeBrain(td.granja("0002")), texto, estado_llm, pedido_llm), texto)

    def test_textos_del_llm_tal_cual(self):
        for msg in ("¡Hola! ¿En qué te ayudo?", "Vale.", "", "[INFO] copiado por el LLM",
                    "[SIGO] copiado", "[OTRA] etiqueta rara", "   "):
            for estado_llm in ("PP_WAITING_REQUEST", "PP_CAPTURE", "PP_INFO_FARMS", "PP_EXIT", "RARO", ""):
                with self.subTest(msg=msg, estado=estado_llm):
                    r = pienso(td.FakeBrain(td.granja("0001")), "hola", estado_llm, msg=msg)
                    self.comprobar(r, f"{estado_llm} {msg!r}")

    def test_consultas(self):
        casos = [
            ("¿Qué granjas hay?", "PP_INFO_FARMS", None),
            ("¿Qué piensos hay?", "PP_INFO_PIENSOS", None),
            ("Silos de la granja 1", "PP_INFO_SILOS", td.pedido("0001")),
            ("Programa de la granja 1", "PP_INFO_PROGRAM", td.pedido("0001")),
            ("¿Qué llevo?", "PP_INFO_PEDIDO", None),
            ("Silos", "PP_INFO_SILOS", None),
        ]
        for texto, estado_llm, pedido_llm in casos:
            with self.subTest(texto=texto):
                self.comprobar(pienso(td.FakeBrain(td.granja("0001")), texto, estado_llm, pedido_llm), texto)

    def test_salir_en_cada_paso(self):
        brain = td.FakeBrain(td.granja("0002"))
        a_medias = pienso(brain, "5000 kilos de CC-31 en el silo 1 de la granja 2", "PP_CAPTURE",
                          td.pedido("0002", ("CC-31", [(5000, "1")])))
        resumen = pienso(td.FakeBrain(td.granja("0001")), "5000 kilos de CC-21 en el silo 1 de la granja 1",
                         "PP_CAPTURE", td.pedido("0001", ("CC-21", [(5000, "1")])))
        for previo in (None, a_medias["agent_state"], resumen["agent_state"]):
            for frase in ("salir", "Cancelar", "terminar", "Déjalo"):
                with self.subTest(frase=frase):
                    self.comprobar(pienso(td.FakeBrain(td.granja("0002")), frase, "PP_EXIT", previo=previo), frase)

    def test_ruido_de_voz_y_gracias(self):
        brain = td.FakeBrain(td.granja("0002"))
        previo = pienso(brain, "5000 kilos de CC-31 en el silo 1 de la granja 2", "PP_CAPTURE",
                        td.pedido("0002", ("CC-31", [(5000, "1")])))["agent_state"]
        for frase in ("Subtítulos por la comunidad de Amara.org", "Muchas gracias.", "...", "Gracias por ver el vídeo"):
            for p in (None, previo):
                with self.subTest(frase=frase, a_medias=p is not None):
                    self.comprobar(pienso(brain, frase, "PP_EXIT", previo=p), frase)

    def test_cambio_de_agente(self):
        brain = td.FakeBrain(td.granja("0002"))
        previo = pienso(brain, "5000 kilos de CC-31 en el silo 1 de la granja 2", "PP_CAPTURE",
                        td.pedido("0002", ("CC-31", [(5000, "1")])))["agent_state"]
        for frase in ("Quiero poner un recordatorio", "Avísame mañana a las 7"):
            for p in (None, previo):
                with self.subTest(frase=frase, a_medias=p is not None):
                    r = pienso(brain, frase, "PP_CAPTURE", previo=p)
                    self.comprobar(r, frase)
                    r2 = pienso(brain, "No", "PP_EXIT", previo=r["agent_state"])
                    self.comprobar(r2, "No tras " + frase)

    def test_crear_y_brain_caido(self):
        p = td.pedido("0001", ("CC-21", [(5000, "1")]))
        for brain_crear in (td.FakeBrain(td.granja("0001")), td.FakeBrain(td.granja("0001"), fallos=(1,))):
            resumen = pienso(brain_crear, "5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CAPTURE", p)
            self.comprobar(resumen, "resumen")
            self.comprobar(pienso(brain_crear, "Sí", "PP_CREATE", p, resumen["agent_state"]), "sí")
        for texto, estado_llm in (("pienso para la granja 1", "PP_CAPTURE"), ("¿Qué granjas hay?", "PP_INFO_FARMS"),
                                  ("Sí", "PP_CREATE")):
            with self.subTest(texto=texto):
                self.comprobar(pienso(BrainCaido(), texto, estado_llm, td.pedido("0001", ("CC-21", [(5000, "1")]))),
                               "Brain caído: " + texto)


class RecordatoriosEtiquetasTest(ConEtiqueta, unittest.TestCase):
    def test_rutas(self):
        llm = tr.llm
        casos = [
            ("Quiero un recordatorio", llm("REM_WAITING_REQUEST")),
            ("Recuérdame regar", llm(texto="regar")),
            ("Recuérdame regar mañana", llm(texto="regar", fecha="29-11-2026")),
            ("Recuérdame regar mañana a las 7", llm(texto="regar", fecha="29-11-2026", hora="07:00")),
            ("Recuérdame regar mañana a las 9 de la mañana", llm(texto="regar", fecha="29-11-2026", hora="09:00")),
            ("Recuérdame regar ayer a las nueve", llm(texto="regar", fecha="27-11-2026", hora="09:00")),
            ("Recuérdame regar el 31 de febrero", llm(texto="regar", fecha="31-02-2027", hora="09:00")),
            ("¿Qué recordatorios tengo?", llm("REM_INFO_LIST")),
            ("Cancela el 12", llm("REM_CANCEL")),
            ("salir", llm("REM_EXIT")),
            ("Hola", llm("REM_WAITING_REQUEST", msg="¡Hola! ¿Qué recordatorio quieres?")),
            ("Hola", llm("REM_WAITING_REQUEST", msg="")),
            ("Hola", llm("RARO", msg="[OTRA] cosa")),
            ("Subtítulos por la comunidad de Amara.org", llm("REM_WAITING_REQUEST")),
            ("Quiero pedir pienso", llm("REM_CAPTURE")),
        ]
        for pendientes in ([], [tr.REGAR, tr.ALARMA]):
            for frase, respuesta in casos:
                with self.subTest(frase=frase, pendientes=len(pendientes)):
                    r, _ = tr.turno(frase, respuesta, brain=tr.FakeBrain(pendientes=pendientes))
                    self.comprobar(r, frase)

    def test_conversacion_entera_y_brain_caido(self):
        llm = tr.llm
        for brain in (tr.FakeBrain(pendientes=[tr.REGAR]),
                      tr.FakeBrain(falla=True, falla_lista=True, falla_cancel=True, pendientes=[tr.REGAR])):
            r, brain = tr.turno("Recuérdame regar mañana a las 10 de la mañana",
                                llm(texto="regar", fecha="29-11-2026", hora="10:00"), brain=brain)
            self.comprobar(r, "resumen")
            for frase, respuesta in (("No", llm("REM_CAPTURE", texto="regar", fecha="29-11-2026", hora="10:00")),
                                     ("Sí", llm("REM_CREATE", texto="regar", fecha="29-11-2026", hora="10:00"))):
                r2, _ = tr.turno(frase, respuesta, r["agent_state"], brain)
                self.comprobar(r2, frase)
            for frase, respuesta in (("¿Qué recordatorios tengo?", llm("REM_INFO_LIST")),
                                     ("Cancela el 12", llm("REM_CANCEL")),
                                     ("salir", llm("REM_EXIT"))):
                r3, _ = tr.turno(frase, respuesta, brain=brain)
                self.comprobar(r3, frase)
                if "¿Cancelo" in r3["reply"]:
                    r4, _ = tr.turno("Sí", llm("REM_CANCEL"), r3["agent_state"], brain)
                    self.comprobar(r4, "sí a cancelar")


class EspiaTest(unittest.TestCase):
    """Todas las respuestas de los tests de conversaciones ya escritos llevan etiqueta."""

    MODULOS = ("test_conversaciones_reloj", "test_recordatorios", "test_pruebas_voz_2911", "test_tarjetas")

    def test_todas_las_respuestas_llevan_etiqueta(self):
        vistas = []
        originales = {}
        for clase in (PedidoPiensoAgent, ReminderAgent):
            original = clase.build_result
            originales[clase] = original

            def espia(self, _original=original):
                resultado = _original(self)
                vistas.append((type(self).__name__, self.userMessageText, resultado.get("reply") or ""))
                return resultado

            clase.build_result = espia
        try:
            suite = unittest.defaultTestLoader.loadTestsFromNames(self.MODULOS)
            unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        finally:
            for clase, original in originales.items():
                clase.build_result = original

        self.assertGreater(len(vistas), 300)
        sin_etiqueta = [v for v in vistas if not ETIQUETA.match(v[2])]
        self.assertEqual(sin_etiqueta, [])


if __name__ == "__main__":
    unittest.main()
