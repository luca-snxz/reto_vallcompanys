"""Historial del reloj en Telegram. Sin red: `requests.post` se sustituye por uno falso."""

import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import historial_telegram as ht  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402

CON_TELEGRAM = {"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "42"}


class RespuestaFalsa:
    ok = True
    status_code = 200
    content = b"{}"

    def json(self):
        return {"ok": True}


class Base(unittest.TestCase):
    def setUp(self):
        ht._config = None  # que relea el entorno en cada test
        self.addCleanup(setattr, ht, "_config", None)

    def configurar(self, **valores):
        ht._config = {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "TELEGRAM_HISTORIAL": ""}
        ht._config.update(valores)


class TestActivo(Base):
    def test_sin_token_no_hace_nada(self):
        self.configurar()
        with mock.patch.object(ht.requests, "post") as post:
            self.assertFalse(ht.registrar("PedidoPienso", "hola", {"reply": "x"}))
        post.assert_not_called()

    def test_fuera_de_app_py_no_envia(self):
        # tests, tools/chat.py y escenarios no deben llenar el chat
        self.configurar(**CON_TELEGRAM)
        self.assertFalse(ht.activo())

    def test_desde_app_py_si_envia(self):
        self.configurar(**CON_TELEGRAM)
        with mock.patch.object(ht, "es_servidor_reloj", return_value=True):
            self.assertTrue(ht.activo())

    def test_interruptor_lo_fuerza_o_lo_apaga(self):
        self.configurar(TELEGRAM_HISTORIAL="1", **CON_TELEGRAM)
        self.assertTrue(ht.activo())
        self.configurar(TELEGRAM_HISTORIAL="0", **CON_TELEGRAM)
        with mock.patch.object(ht, "es_servidor_reloj", return_value=True):
            self.assertFalse(ht.activo())

    def test_lee_env_y_el_entorno_manda(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / ".env"
            ruta.write_text('# comentario\nTELEGRAM_BOT_TOKEN="1:x"\nTELEGRAM_CHAT_ID=7\n', encoding="utf-8")
            self.assertEqual(ht.leer_env(ruta), {"TELEGRAM_BOT_TOKEN": "1:x", "TELEGRAM_CHAT_ID": "7"})
            with mock.patch.object(ht, "RAIZ", Path(carpeta)), mock.patch.dict(
                os.environ, {"TELEGRAM_CHAT_ID": "99"}
            ):
                cfg = ht.config()
        self.assertEqual(cfg["TELEGRAM_BOT_TOKEN"], "1:x")
        self.assertEqual(cfg["TELEGRAM_CHAT_ID"], "99")


class TestFormato(unittest.TestCase):
    def test_mensaje(self):
        resultado = {
            "reply": "Pedido creado.",
            "delete_conversation": True,
            "agent_state": {"ModelParms": {"Estado": "PP_CREATE"}},
        }
        texto = ht.formatear("PedidoPienso", "sí", resultado, ahora=datetime(2026, 11, 28, 21, 5, 9))
        self.assertEqual(
            texto,
            "🌾 PedidoPienso · 28/11 21:05:09 · PP_CREATE\n🧑‍🌾 sí\n⌚ Pedido creado.\n— conversación cerrada —",
        )

    def test_mensaje_largo_se_corta(self):
        texto = ht.formatear("Recordatorios", "x", {"reply": "a" * 5000})
        self.assertLessEqual(len(texto), ht.MAX_CARACTERES)


class TestEnvio(Base):
    def test_agentes_copian_cada_respuesta_en_orden(self):
        self.configurar(TELEGRAM_HISTORIAL="1", **CON_TELEGRAM)
        with mock.patch.object(ht.requests, "post", return_value=RespuestaFalsa()) as post:
            pienso = PedidoPiensoAgent({"user_text": "quiero pienso"}, brain_api={})
            pienso.set_message("¿Para qué granja?")
            pienso.build_result()
            recordatorio = ReminderAgent({"user_text": "salir"}, brain_api={})
            recordatorio.set_message("Hasta luego.")
            recordatorio.end_conversation()
            recordatorio.build_result()
            ht.esperar()
        textos = [c.kwargs["json"]["text"] for c in post.call_args_list]
        self.assertEqual(len(textos), 2)
        self.assertIn("quiero pienso", textos[0])
        self.assertIn("¿Para qué granja?", textos[0])
        self.assertIn("Recordatorios", textos[1])
        self.assertIn("conversación cerrada", textos[1])
        self.assertEqual(post.call_args.kwargs["json"]["chat_id"], "42")
        self.assertEqual(post.call_args.kwargs["timeout"], ht.TIMEOUT_SEGUNDOS)

    def test_si_telegram_falla_el_agente_responde_igual(self):
        self.configurar(TELEGRAM_HISTORIAL="1", **CON_TELEGRAM)
        with mock.patch.object(ht.requests, "post", side_effect=ConnectionError("sin red")):
            agente = PedidoPiensoAgent({"user_text": "hola"}, brain_api={})
            agente.set_message("Hola.")
            with self.assertLogs("historial_telegram", level="WARNING"):
                resultado = agente.build_result()
                ht.esperar()
        self.assertEqual(resultado["reply"], "Hola.")


if __name__ == "__main__":
    unittest.main()
