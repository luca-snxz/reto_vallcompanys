"""F2-11: tools/servidor.py arranca el servidor del reloj en cualquier PC.

Solo las piezas sin red: poner la URL en config.py sin tocar nada más, leer la URL de ngrok
(API y log) y la versión de Python. El config.py de prueba es el de la plantilla.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import servidor  # noqa: E402

CONFIG_PLANTILLA = '''BRAIN_BASE_URL = "https://informaticaia.vallcompanys.es"
BRAIN_TOKEN = "hackeps-brain-token-2026"
DEVICE_ID = "raton8"
LOCAL_PORT = 5000
# IMPORTANTE!!! no os olvidéis de poner el /agent despues de la url publica, ejemplo: https://5bc6-147-161-191-26.ngrok-free.app/agent
PUBLIC_ENDPOINT_URL = "<<URL PUBLICA GENERADA POR NGROK>>/agent"
AUTO_REGISTER_ON_STARTUP = True
HTTP_TIMEOUT_SECONDS = 30
'''


class ConfigTest(unittest.TestCase):
    def test_solo_cambia_la_url(self):
        nuevo = servidor.poner_url(CONFIG_PLANTILLA, "https://abc.ngrok-free.dev/agent")
        self.assertIn('PUBLIC_ENDPOINT_URL = "https://abc.ngrok-free.dev/agent"', nuevo)
        antes = [l for l in CONFIG_PLANTILLA.splitlines() if not l.startswith("PUBLIC_ENDPOINT_URL")]
        despues = [l for l in nuevo.splitlines() if not l.startswith("PUBLIC_ENDPOINT_URL")]
        self.assertEqual(antes, despues)  # BRAIN_*, DEVICE_ID, AUTO_REGISTER… intactos

    def test_cambiar_otra_vez(self):
        una = servidor.poner_url(CONFIG_PLANTILLA, "https://abc.ngrok-free.dev/agent")
        dos = servidor.poner_url(una, "https://xyz.ngrok-free.dev/agent")
        self.assertIn('"https://xyz.ngrok-free.dev/agent"', dos)
        self.assertNotIn("abc", dos)

    def test_sin_la_linea_no_escribe(self):
        with self.assertRaises(ValueError):
            servidor.poner_url("DEVICE_ID = 'raton8'\n", "https://abc/agent")

    def test_url_agent(self):
        self.assertEqual(servidor.url_agent("https://abc.ngrok-free.dev"), "https://abc.ngrok-free.dev/agent")
        self.assertEqual(servidor.url_agent("https://abc.ngrok-free.dev/"), "https://abc.ngrok-free.dev/agent")
        self.assertEqual(servidor.url_agent("https://abc.ngrok-free.dev/agent"), "https://abc.ngrok-free.dev/agent")


class NgrokTest(unittest.TestCase):
    # Como lo devolvió la API de ngrok en el PC de Samuel (29/11), con la URL cambiada y otro túnel.
    TUNELES = {"tunnels": [
        {"public_url": "https://otro.ngrok-free.dev", "config": {"addr": "http://localhost:8080"}},
        {"public_url": "https://xxx-yyy-zzz.ngrok-free.dev",
         "config": {"addr": "http://localhost:5000"}},
    ]}

    def test_url_del_tunel_a_nuestro_puerto(self):
        self.assertEqual(servidor.url_de_tuneles(self.TUNELES, 5000),
                         "https://xxx-yyy-zzz.ngrok-free.dev")
        self.assertIsNone(servidor.url_de_tuneles(self.TUNELES, 5001))
        self.assertIsNone(servidor.url_de_tuneles({}, 5000))

    def test_url_del_log(self):
        linea = ('t=2026-11-29T02:17:44+0100 lvl=info msg="started tunnel" obj=tunnels name=command_line '
                 'addr=http://localhost:5000 url=https://xxx-yyy-zzz.ngrok-free.dev')
        self.assertEqual(servidor.url_de_log(linea), "https://xxx-yyy-zzz.ngrok-free.dev")
        self.assertIsNone(servidor.url_de_log('t=… lvl=info msg="open config file" err=<nil>'))


class DominioFijoTest(unittest.TestCase):
    """NGROK_DOMAIN (variable de entorno o .env): la URL no cambia entre arranques ni entre PCs de
    la misma cuenta, y un .ngrok-free.dev no cae en el cortafuegos que corta *.ngrok-free.app."""

    def test_de_donde_sale(self):
        self.assertEqual(servidor.dominio_ngrok({}, {}), "")
        self.assertEqual(servidor.dominio_ngrok({}, {"NGROK_DOMAIN": "abc.ngrok-free.dev"}), "abc.ngrok-free.dev")
        # La variable de entorno manda sobre el .env.
        self.assertEqual(servidor.dominio_ngrok({"NGROK_DOMAIN": "env.ngrok-free.dev"},
                                                {"NGROK_DOMAIN": "archivo.ngrok-free.dev"}), "env.ngrok-free.dev")

    def test_se_limpia(self):
        for escrito in ("https://abc.ngrok-free.dev", "abc.ngrok-free.dev/", "https://abc.ngrok-free.dev/agent",
                        "  abc.ngrok-free.dev  "):
            with self.subTest(escrito=escrito):
                self.assertEqual(servidor.dominio_ngrok({}, {"NGROK_DOMAIN": escrito}), "abc.ngrok-free.dev")

    def test_leer_env(self):
        import tempfile
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / ".env"
            ruta.write_text('# comentario\nTELEGRAM_CHAT_ID=1\nNGROK_DOMAIN="abc.ngrok-free.dev"\n', encoding="utf-8")
            self.assertEqual(servidor.leer_env(ruta)["NGROK_DOMAIN"], "abc.ngrok-free.dev")
            self.assertEqual(servidor.leer_env(Path(carpeta) / "no-existe"), {})

    def test_orden_de_ngrok(self):
        self.assertEqual(servidor.orden_ngrok("ngrok", 5000),
                         ["ngrok", "http", "5000", "--log=stdout", "--log-format=logfmt"])
        self.assertIn("--url=https://abc.ngrok-free.dev", servidor.orden_ngrok("ngrok", 5000, "abc.ngrok-free.dev"))


class RedYBrainTest(unittest.TestCase):
    def test_pagina_del_cortafuegos(self):
        # Lo que devolvió la red de la HackEPS el 29/11 por http a la URL de ngrok.
        self.assertTrue(servidor.parece_cortafuegos("<title>\n Application Control Violation\n </title>"))
        self.assertFalse(servidor.parece_cortafuegos('{"reply": "No he recibido texto"}'))
        self.assertFalse(servidor.parece_cortafuegos(""))

    def test_brain_contesta(self):
        self.assertFalse(servidor.brain_contesta(502))  # su pasarela de Azure cuando cae
        self.assertFalse(servidor.brain_contesta(None))
        self.assertTrue(servidor.brain_contesta(200))
        self.assertTrue(servidor.brain_contesta(404))  # contesta: está vivo


class RegistroTest(unittest.TestCase):
    def test_reintenta_hasta_el_primer_exito_y_para(self):
        respuestas = iter([(False, "502 Bad Gateway"), (False, "502 Bad Gateway"), (True, "{}")])
        llamadas, avisos, esperas = [], [], []

        def registrar():
            llamadas.append(1)
            return next(respuestas)

        ok = servidor.registrar_hasta_conseguirlo(registrar, avisar=avisos.append, dormir=esperas.append)
        self.assertTrue(ok)
        self.assertEqual(len(llamadas), 3)  # y ni una más: un PC viejo no debe robar el reloj
        self.assertEqual(esperas, [servidor.ESPERA_REGISTRO] * 2)
        self.assertEqual(len(avisos), 2)  # un aviso al fallar la primera vez y otro al conseguirlo
        self.assertIn("intento 3", avisos[-1])

    def test_no_molesta_a_app_py_mientras_brain_este_caido(self):
        llamadas = []
        registrar = lambda puerto: llamadas.append(puerto) or (True, "{}")  # noqa: E731
        ok, detalle = servidor.registrar_si_brain_contesta("https://brain", 5000, codigo=lambda _: 502,
                                                           registrar=registrar)
        self.assertFalse(ok)
        self.assertIn("502", detalle)
        self.assertEqual(llamadas, [])
        ok, _ = servidor.registrar_si_brain_contesta("https://brain", 5000, codigo=lambda _: 200,
                                                     registrar=registrar)
        self.assertTrue(ok)
        self.assertEqual(llamadas, [5000])

    def test_para_si_app_py_se_cierra(self):
        ok = servidor.registrar_hasta_conseguirlo(lambda: (False, "x"), avisar=lambda _: None,
                                                  dormir=lambda _: None, parar=iter([False, True]).__next__)
        self.assertFalse(ok)


class PythonTest(unittest.TestCase):
    def test_version(self):
        self.assertTrue(servidor.problemas_python((3, 10, 9)))
        self.assertEqual(servidor.problemas_python((3, 11, 0)), [])
        self.assertEqual(servidor.problemas_python((3, 13, 14)), [])  # el del PC de Samuel funciona


if __name__ == "__main__":
    unittest.main()
