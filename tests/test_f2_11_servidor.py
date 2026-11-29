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
    # Lo que devolvió la API de ngrok en el PC de Samuel (29/11), con otro túnel añadido.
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


class PythonTest(unittest.TestCase):
    def test_version(self):
        self.assertTrue(servidor.problemas_python((3, 10, 9)))
        self.assertEqual(servidor.problemas_python((3, 11, 0)), [])
        self.assertEqual(servidor.problemas_python((3, 13, 14)), [])  # el del PC de Samuel funciona


if __name__ == "__main__":
    unittest.main()
