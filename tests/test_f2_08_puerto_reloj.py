"""F2-08: tools/flashear_reloj.py encuentra solo el puerto USB del reloj.

En el PC de Luca el reloj salía en COM5 (el valor fijo de antes); en el de Samuel sale en COM8,
con otros cuatro COM sin nada. El script ahora lo busca en `arduino-cli board list --format json`.
La lista de abajo es la salida real del PC de Samuel (29/11) con el reloj conectado.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import flashear_reloj  # noqa: E402

PC_SAMUEL = {
    "detected_ports": [
        {"port": {"address": "COM4", "protocol": "serial", "properties": {}}},
        {"port": {"address": "COM5", "protocol": "serial", "properties": {}}},
        {"port": {"address": "COM6", "protocol": "serial", "properties": {}}},
        {"port": {"address": "COM7", "protocol": "serial", "properties": {}}},
        {
            "matching_boards": [
                {"name": "ESP32 Family Device", "fqbn": "esp32:esp32:esp32_family", "is_hidden": True},
                {"name": "Ozobot DRVKit", "fqbn": "esp32:esp32:ozobot_drvkit"},
            ],
            "port": {
                "address": "COM8",
                "protocol": "serial",
                "protocol_label": "Serial Port (USB)",
                "properties": {"pid": "0x1001", "serialNumber": "", "vid": "0x303A"},
            },
        },
    ]
}


class PuertoRelojTest(unittest.TestCase):
    def test_pc_de_samuel_encuentra_com8(self):
        self.assertEqual(flashear_reloj.puertos_esp32(PC_SAMUEL), ["COM8"])

    def test_vid_de_espressif_sin_placa_reconocida(self):
        lista = {"detected_ports": [{"port": {"address": "COM3", "properties": {"vid": "0x303a"}}}]}
        self.assertEqual(flashear_reloj.puertos_esp32(lista), ["COM3"])

    def test_sin_reloj_no_hay_puerto(self):
        lista = {"detected_ports": PC_SAMUEL["detected_ports"][:4]}
        self.assertEqual(flashear_reloj.puertos_esp32(lista), [])

    def test_lista_vacia_o_rara(self):
        self.assertEqual(flashear_reloj.puertos_esp32({}), [])
        self.assertEqual(flashear_reloj.puertos_esp32(None), [])

    def test_dos_relojes_devuelve_los_dos(self):
        otro = {"port": {"address": "COM9", "properties": {"vid": "0x303A"}}}
        lista = {"detected_ports": PC_SAMUEL["detected_ports"] + [otro]}
        self.assertEqual(flashear_reloj.puertos_esp32(lista), ["COM8", "COM9"])


if __name__ == "__main__":
    unittest.main()
