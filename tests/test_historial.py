"""Historial local del reloj (PedidoPienso/historial.py) y su lector (tools/conversaciones.py). Sin red."""

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PedidoPienso import historial  # noqa: E402
from PedidoPienso import historial_telegram as ht  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402
from tools import conversaciones  # noqa: E402

AHORA = datetime(2026, 11, 28, 21, 5)


def payload(texto, agente="PedidoPienso", **parms):
    previo = {"ModelName": agente, "ModelParms": parms} if parms else None
    return {"device_id": "raton8", "selected_agent": agente, "user_text": texto,
            "previous_state": previo}


class EntradaTest(unittest.TestCase):
    def test_guarda_lo_que_dijo_el_llm_y_lo_que_contestamos(self):
        llm = {"ModelParms": {"Estado": "PP_CREATE"}, "Message_text": "Pedido creado"}
        resultado = {"reply": "[CONFIRMA] Granja 0009...", "voice_reply": "¿Lo confirmo?",
                     "delete_conversation": False,
                     "agent_state": {"ModelParms": {"Estado": "PP_CONFIRM"}}}
        e = historial.construir_entrada("PedidoPienso", payload("granja 9", Estado="PP_CAPTURE"),
                                        resultado, llm, ahora=AHORA)
        self.assertEqual(e["ts"], "2026-11-28T21:05:00")
        self.assertEqual(e["user_text"], "granja 9")
        self.assertEqual(e["agente_previo"], "PedidoPienso")
        self.assertEqual(e["estado_previo"], {"Estado": "PP_CAPTURE"})
        self.assertEqual(e["llm"]["ModelParms"]["Estado"], "PP_CREATE")
        self.assertEqual(e["estado_nuevo"]["Estado"], "PP_CONFIRM")
        self.assertEqual(e["brain"], {"device_id": "raton8", "selected_agent": "PedidoPienso"})
        json.dumps(e)  # tiene que poder guardarse

    def test_un_archivo_por_dia(self):
        with tempfile.TemporaryDirectory() as carpeta:
            e = historial.construir_entrada("Recordatorios", payload("hola", "Recordatorios"), {}, ahora=AHORA)
            ruta = historial.guardar(e, carpeta)
            historial.guardar(e, carpeta)
            self.assertEqual(ruta.name, "conversaciones-2026-11-28.jsonl")
            self.assertEqual(len(ruta.read_text(encoding="utf-8").splitlines()), 2)


class ActivoTest(unittest.TestCase):
    def test_solo_desde_app_py(self):
        with mock.patch.dict("os.environ", {"REGISTRO_LOCAL": ""}):
            with mock.patch.object(ht, "es_servidor_reloj", return_value=False):
                self.assertFalse(historial.activo())
            with mock.patch.object(ht, "es_servidor_reloj", return_value=True):
                self.assertTrue(historial.activo())

    def test_interruptor(self):
        with mock.patch.object(ht, "es_servidor_reloj", return_value=True), \
                mock.patch.dict("os.environ", {"REGISTRO_LOCAL": "0"}):
            self.assertFalse(historial.activo())
        with mock.patch.object(ht, "es_servidor_reloj", return_value=False), \
                mock.patch.dict("os.environ", {"REGISTRO_LOCAL": "1"}):
            self.assertTrue(historial.activo())

    def test_un_fallo_al_escribir_no_tumba_al_agente(self):
        with mock.patch.object(historial, "activo", return_value=True), \
                mock.patch.object(historial, "guardar", side_effect=OSError("disco lleno")), \
                mock.patch.object(ht, "registrar") as telegram:
            historial.registrar("PedidoPienso", payload("hola"), {"reply": "x"})
        telegram.assert_called_once()


class AgentesTest(unittest.TestCase):
    """Los dos agentes guardan la propuesta del LLM tal cual llegó, antes de corregirla."""

    def guardadas(self, agente):
        entradas = []
        with mock.patch.object(historial, "activo", return_value=True), \
                mock.patch.object(historial, "guardar", side_effect=entradas.append), \
                mock.patch.object(ht, "registrar"):
            agente.build_result()
        return entradas

    def test_pedido_pienso(self):
        agente = PedidoPiensoAgent(payload("hola"), brain_api={})
        llm = {"ModelName": "PedidoPienso", "ModelParms": {"Estado": "pp_raro"}, "Message_text": "Hola"}
        agente.set_llm_response(llm)
        agente._normalizar_respuesta()  # cambia el dict del LLM en su sitio
        [entrada] = self.guardadas(agente)
        self.assertEqual(entrada["llm"]["ModelParms"]["Estado"], "pp_raro")
        self.assertEqual(entrada["estado_nuevo"]["Estado"], "PP_WAITING_REQUEST")

    def test_recordatorios(self):
        agente = ReminderAgent(payload("salir", "Recordatorios"), brain_api={})
        agente.set_llm_response({"ModelName": "Recordatorios", "ModelParms": {"Estado": "REM_EXIT"},
                                 "Message_text": "Adiós"})
        [entrada] = self.guardadas(agente)
        self.assertEqual(entrada["agente"], "Recordatorios")
        self.assertEqual(entrada["llm"]["ModelParms"]["Estado"], "REM_EXIT")


class LectorTest(unittest.TestCase):
    def entradas(self):
        base = {"version": "luca@abc", "agente": "PedidoPienso", "brain": {}}
        return [
            dict(base, ts="2026-11-28T21:05:00", user_text="quiero pienso", agente_previo=None,
                 estado_previo={}, llm={"ModelParms": {"Estado": "PP_CAPTURE"}, "Message_text": "¿Granja?"},
                 reply="¿Para qué granja es el pedido?", estado_nuevo={"Estado": "PP_CAPTURE"},
                 delete_conversation=False),
            dict(base, ts="2026-11-28T21:06:00", user_text="sí", agente_previo="PedidoPienso",
                 estado_previo={"Estado": "PP_CAPTURE"},
                 llm={"ModelParms": {"Estado": "PP_CREATE"}, "Message_text": "Pedido creado"},
                 reply="¿Para qué granja es el pedido?", estado_nuevo={"Estado": "PP_CAPTURE"},
                 delete_conversation=False, version="luca@def"),
            dict(base, ts="2026-11-28T21:07:00", user_text="salir", agente_previo="PedidoPienso",
                 estado_previo={"Estado": "PP_CAPTURE"},
                 llm={"ModelParms": {"Estado": "PP_EXIT"}, "Message_text": "Hasta luego"},
                 reply="Hasta luego", estado_nuevo={"Estado": "PP_EXIT"}, delete_conversation=True,
                 version="luca@def"),
        ]

    def test_marcas(self):
        texto = conversaciones.formatear(self.entradas())
        bloques = texto.split("\n\n")
        self.assertIn("[NUEVA]", bloques[0])
        self.assertIn("[CÓDIGO]", bloques[1])        # el LLM quería crear y el código no
        self.assertIn("[OTRA VERSIÓN]", bloques[1])
        self.assertIn("[CIERRA]", bloques[2])
        self.assertNotIn("[CÓDIGO]", bloques[2])

    def test_raras(self):
        texto = conversaciones.formatear(self.entradas(), solo_raras=True)
        self.assertIn("Voz:      sí", texto)
        self.assertNotIn("salir", texto)

    def test_lee_un_dia(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "conversaciones-2026-11-28.jsonl"
            ruta.write_text("\n".join(json.dumps(e) for e in self.entradas()) + "\nroto\n", encoding="utf-8")
            leidas = conversaciones.leer("2026-11-28", Path(carpeta))
        self.assertEqual(len(leidas), 3)


class TelegramTarjetaTest(unittest.TestCase):
    def test_la_etiqueta_sale_en_palabras(self):
        envios = ht.construir_envios(
            "PedidoPienso", "sí", {"reply": "[CONFIRMA] Granja 0009, 6.000 kg",
                                   "agent_state": {"ModelParms": {"Estado": "PP_CONFIRM"}}},
            estado_previo={"ModelName": "PedidoPienso", "ModelParms": {}}, ahora=AHORA)
        respuesta = envios[-1][0]
        self.assertIn("Asistente</b> (para confirmar)", respuesta)
        self.assertNotIn("[CONFIRMA]", respuesta)


if __name__ == "__main__":
    unittest.main()
