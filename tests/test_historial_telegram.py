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

from PedidoPienso import historial_telegram as ht  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402
from Recordatorios.ReminderAgent import ReminderAgent  # noqa: E402

CON_TELEGRAM = {"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_CHAT_ID": "42"}
AHORA = datetime(2026, 11, 28, 21, 5)  # sábado


class RespuestaFalsa:
    def __init__(self, status=200, cuerpo=None):
        self.status_code = status
        self.cuerpo = cuerpo if cuerpo is not None else {"ok": True, "result": {"message_id": 1}}

    def json(self):
        return self.cuerpo


class TelegramFalso:
    """Guarda lo enviado y da message_id crecientes."""

    def __init__(self):
        self.enviados = []

    def __call__(self, url, json=None, timeout=None):
        self.enviados.append(json)
        return RespuestaFalsa(cuerpo={"ok": True, "result": {"message_id": len(self.enviados)}})


def estado(agente, codigo, **parms):
    return {"ModelName": agente, "ModelParms": {"Estado": codigo, **parms}}


PEDIDO = {
    "Granja": "34300", "LoteGranja": "L1", "FechaPedido": "20261201", "Observaciones": "",
    "Lineas": [{"Pienso": "CC-21", "LineasPienso": [
        {"Kilos": "5000", "Silo": "1"}, {"Kilos": "3000", "Silo": "2"}]}],
}


class Base(unittest.TestCase):
    def setUp(self):
        ht._config = None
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


class TestTextos(unittest.TestCase):
    def test_sin_emojis_ni_codigos_internos(self):
        envios = ht.construir_envios(
            "PedidoPienso", "quiero pienso",
            {"reply": "¿Para qué granja?", "agent_state": estado("PedidoPienso", "PP_CAPTURE")},
            ahora=AHORA,
        )
        todo = "\n".join(t for t, _ in envios)
        self.assertNotIn("PP_", todo)
        self.assertTrue(all(ord(c) < 0x2000 for c in todo), todo)

    def test_conversacion_nueva_tu_y_asistente(self):
        envios = ht.construir_envios(
            "PedidoPienso", "quiero pienso",
            {"reply": "¿Para qué granja?", "agent_state": estado("PedidoPienso", "PP_CAPTURE")},
            ahora=AHORA,
        )
        self.assertEqual(len(envios), 3)
        self.assertEqual(envios[0][0], "<b>Nueva conversación: Pedido de pienso</b>\nSábado 28/11/2026, 21:05")
        self.assertEqual(envios[1][0], "<b>Tú</b>, 21:05\nquiero pienso")
        self.assertEqual(
            envios[2][0],
            "<b>Asistente</b>\n¿Para qué granja?\n\n<i>Ahora: Recogiendo los datos del pedido.</i>",
        )
        self.assertTrue(envios[2][1]["responde_al_anterior"])
        self.assertFalse(envios[2][1]["avisar"])

    def test_conversacion_seguida_no_repite_cabecera(self):
        previo = estado("PedidoPienso", "PP_CAPTURE", Pedido=[])
        envios = ht.construir_envios(
            "PedidoPienso", "la 34300",
            {"reply": "¿Qué pienso?", "agent_state": estado("PedidoPienso", "PP_CAPTURE")},
            estado_previo=previo, ahora=AHORA,
        )
        self.assertEqual(len(envios), 2)

    def test_ficha_del_pedido_con_nombres(self):
        previo = estado("PedidoPienso", "PP_CAPTURE", Pedido=[])
        envios = ht.construir_envios(
            "PedidoPienso", "sí, 5000 al 1 y 3000 al 2",
            {"reply": "Resumen... ¿Lo confirmo?",
             "agent_state": estado("PedidoPienso", "PP_CONFIRM", Pedido=[PEDIDO])},
            estado_previo=previo, ahora=AHORA,
            nombres={"granjas": {"34300": "Lleixa Colomé"}, "piensos": {"CC-21": "Crecimiento"}},
        )
        texto = envios[-1][0]
        self.assertIn("<b>Pedido</b>\nGranja: Lleixa Colomé (34300)\nLote: L1\nEntrega: martes 01/12/2026", texto)
        self.assertIn("- CC-21 (Crecimiento): 5.000 kg en el silo 1", texto)
        self.assertIn("- CC-21 (Crecimiento): 3.000 kg en el silo 2", texto)
        self.assertIn("Total: 8.000 kg", texto)
        self.assertIn("Esperando que confirmes el pedido", texto)

    def test_ficha_no_se_repite_si_no_cambia(self):
        previo = estado("PedidoPienso", "PP_CAPTURE", Pedido=[PEDIDO])
        envios = ht.construir_envios(
            "PedidoPienso", "¿qué silos tiene?",
            {"reply": "Silos 1 y 2.", "agent_state": estado("PedidoPienso", "PP_CAPTURE", Pedido=[PEDIDO])},
            estado_previo=previo, ahora=AHORA,
        )
        self.assertNotIn("<b>Pedido</b>", envios[-1][0])

    def test_pedido_creado_suena_y_cierra(self):
        previo = estado("PedidoPienso", "PP_CONFIRM", Pedido=[PEDIDO])
        envios = ht.construir_envios(
            "PedidoPienso", "sí",
            {"reply": "Pedido creado.", "delete_conversation": True,
             "agent_state": estado("PedidoPienso", "PP_CREATE", Pedido=[PEDIDO])},
            estado_previo=previo, ahora=AHORA,
        )
        texto, opciones = envios[-1]
        self.assertTrue(texto.endswith("<i>Pedido creado. Conversación terminada.</i>"))
        self.assertTrue(opciones["avisar"])

    def test_salir_no_suena(self):
        previo = estado("PedidoPienso", "PP_CAPTURE", Pedido=[PEDIDO])
        envios = ht.construir_envios(
            "PedidoPienso", "salir",
            {"reply": "Hasta luego.", "delete_conversation": True,
             "agent_state": estado("PedidoPienso", "PP_EXIT", Pedido=[PEDIDO])},
            estado_previo=previo, ahora=AHORA,
        )
        texto, opciones = envios[-1]
        self.assertTrue(texto.endswith("<i>Conversación terminada.</i>"))
        self.assertNotIn("<b>Pedido</b>", texto)
        self.assertFalse(opciones["avisar"])

    def test_ficha_recordatorio(self):
        reminder = {"ReminderId": "", "Texto": "vacunar", "Fecha": "2026-11-30", "Hora": "09:00", "Tono": "tono2"}
        envios = ht.construir_envios(
            "Recordatorios", "el lunes a las 9 vacunar",
            {"reply": "¿Lo creo?", "agent_state": estado("Recordatorios", "REM_CONFIRM", Reminder=reminder)},
            ahora=AHORA,
        )
        self.assertIn(
            "<b>Recordatorio</b>\nDía: lunes 30/11/2026\nHora: 09:00\nTexto: vacunar\nSonido: tono 2",
            envios[-1][0],
        )

    def test_escapa_html(self):
        envios = ht.construir_envios("Recordatorios", "a <b> & c", {"reply": "x < y"}, ahora=AHORA)
        self.assertIn("a &lt;b&gt; &amp; c", envios[1][0])
        self.assertIn("x &lt; y", envios[2][0])

    def test_estado_desconocido_se_lee(self):
        self.assertEqual(ht.paso_legible("PP_ALGO_NUEVO"), "Algo nuevo")
        self.assertEqual(ht.paso_legible(""), "")

    def test_mensaje_largo_se_corta_sin_html(self):
        envios = ht.construir_envios("Recordatorios", "x", {"reply": "a" * 5000}, ahora=AHORA)
        texto = envios[-1][0]
        self.assertLessEqual(len(texto), ht.MAX_CARACTERES)
        self.assertNotIn("<b>", texto)


class TestEnvio(Base):
    def test_agentes_mandan_en_orden_y_la_respuesta_enlaza_a_tu_mensaje(self):
        self.configurar(TELEGRAM_HISTORIAL="1", **CON_TELEGRAM)
        falso = TelegramFalso()
        with mock.patch.object(ht.requests, "post", side_effect=falso):
            pienso = PedidoPiensoAgent({"user_text": "quiero pienso"}, brain_api={})
            pienso.set_message("¿Para qué granja?")
            pienso.build_result()
            recordatorio = ReminderAgent({"user_text": "salir"}, brain_api={})
            recordatorio.set_message("Hasta luego.")
            recordatorio.end_conversation()
            recordatorio.build_result()
            ht.esperar()
        textos = [e["text"] for e in falso.enviados]
        self.assertEqual(len(textos), 6)  # cabecera, Tú, Asistente (x2 conversaciones)
        self.assertIn("quiero pienso", textos[1])
        self.assertIn("¿Para qué granja?", textos[2])
        self.assertEqual(falso.enviados[2]["reply_parameters"]["message_id"], 2)
        self.assertNotIn("reply_parameters", falso.enviados[1])
        self.assertIn("Recordatorios", textos[3])
        self.assertIn("Conversación terminada", textos[5])
        self.assertTrue(all(e["parse_mode"] == "HTML" for e in falso.enviados))
        self.assertTrue(all(e["chat_id"] == "42" for e in falso.enviados))

    def test_si_telegram_falla_el_agente_responde_igual(self):
        self.configurar(TELEGRAM_HISTORIAL="1", **CON_TELEGRAM)
        with mock.patch.object(ht.requests, "post", side_effect=ht.requests.ConnectionError("sin red")), \
                mock.patch.object(ht.time, "sleep"):
            agente = PedidoPiensoAgent({"user_text": "hola"}, brain_api={})
            agente.set_message("Hola.")
            with self.assertLogs("historial_telegram", level="WARNING"):
                resultado = agente.build_result()
                ht.esperar()
        self.assertEqual(resultado["reply"], "[SIGO] Hola.")

    def test_espera_si_telegram_pide_frenar(self):
        respuestas = [
            RespuestaFalsa(429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 3}}),
            RespuestaFalsa(),
        ]
        with mock.patch.object(ht.requests, "post", side_effect=respuestas), \
                mock.patch.object(ht.time, "sleep") as dormir:
            ht.enviar("hola", token="t", chat_id="c")
        dormir.assert_called_once_with(3.0)

    def test_si_el_html_falla_se_manda_en_texto_plano(self):
        respuestas = [
            RespuestaFalsa(400, {"ok": False, "description": "Bad Request: can't parse entities"}),
            RespuestaFalsa(),
        ]
        with mock.patch.object(ht.requests, "post", side_effect=respuestas) as post:
            ht.enviar("<b>Tú</b> &amp; yo", token="t", chat_id="c")
        segundo = post.call_args_list[1].kwargs["json"]
        self.assertEqual(segundo["text"], "Tú & yo")
        self.assertNotIn("parse_mode", segundo)

    def test_error_no_muestra_el_token(self):
        with mock.patch.object(ht.requests, "post", return_value=RespuestaFalsa(401, {"ok": False, "description": "Unauthorized"})):
            with self.assertRaises(RuntimeError) as ctx:
                ht.enviar("hola", token="SECRETO:123", chat_id="c")
        self.assertNotIn("SECRETO", str(ctx.exception))

    def test_nombres_de_la_cache_del_agente(self):
        agente = PedidoPiensoAgent({"user_text": "x"}, brain_api={})
        agente._cache[("get_farms", False)] = {"farms": [{"Granja": "34300", "Nombre": "Lleixa Colomé"}]}
        agente._cache[("get_piensos",)] = {"piensos": [{"Pienso": "CC-21", "Descripcion": "Crecimiento"}]}
        self.assertEqual(
            agente._nombres_para_historial(),
            {"granjas": {"34300": "Lleixa Colomé"}, "piensos": {"CC-21": "Crecimiento"}},
        )


if __name__ == "__main__":
    unittest.main()
