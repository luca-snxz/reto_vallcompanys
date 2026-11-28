"""Tests de matching con los datos reales de docs/datos/ (frases como las transcribe la voz)."""

import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PedidoPienso.matching import resolver_granja, resolver_pienso, resolver_silo  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
FARMS = json.loads((DATOS / "granjas.json").read_text(encoding="utf-8"))["farms"]
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]
SILOS = json.loads((DATOS / "granjas" / "0009.json").read_text(encoding="utf-8"))["silos"]["silos"]


class GranjaTest(unittest.TestCase):
    def ok(self, texto, esperado):
        r = resolver_granja(texto, FARMS)
        self.assertEqual((r["estado"], r["valor"]), ("ok", esperado), f"{texto!r} -> {r}")

    def test_numero(self):
        for texto, cod in [("granja 9", "0009"), ("la 9", "0009"), ("granja nueve", "0009"),
                           ("granja cero nueve", "0009"), ("granja 0009", "0009"),
                           ("granja 1", "0001"), ("granja uno", "0001"), ("granja diez", "0010"),
                           ("granja 11", "0011"), ("granja doce", "0012"), ("Granja número 3", "0003")]:
            with self.subTest(texto):
                self.ok(texto, cod)

    def test_nombre(self):
        for texto, cod in [("granja los olivos", "0009"), ("los olivos", "0009"),
                           ("granja los olibos", "0009"), ("el robledal", "0002"),
                           ("Can Ferrer", "0008"), ("masia la font", "0011"),
                           ("la granja de Huesca", "0009")]:
            with self.subTest(texto):
                self.ok(texto, cod)

    def test_varios(self):
        r = resolver_granja("can", FARMS)
        self.assertEqual(r["estado"], "varios")
        self.assertEqual({c["valor"] for c in r["candidatos"]}, {"0003", "0008"})
        self.assertIsNone(r["valor"])

    def test_ninguno(self):
        for texto in ["granja 99", "granja 13", "la granja de pepe", "", "   ", "hola"]:
            with self.subTest(texto):
                r = resolver_granja(texto, FARMS)
                self.assertEqual((r["estado"], r["valor"], r["candidatos"]), ("ninguno", None, []))

    def test_ruido_y_contradicciones(self):
        self.ok("granja 9 con 6000 kilos", "0009")  # palabras que no son de ninguna granja no molestan
        for texto, esperados in [("granja 9 los almendros", {"0001", "0009"}),   # número y nombre se contradicen
                                 ("granja nueve de zaragoza", {"0002", "0009"}),
                                 ("granja 19 los olivos", {"0009"})]:            # solo nombre: pedir confirmación
            with self.subTest(texto):
                r = resolver_granja(texto, FARMS)
                self.assertEqual(r["estado"], "varios")
                self.assertEqual({c["valor"] for c in r["candidatos"]}, esperados)

    def test_texto_candidato(self):
        r = resolver_granja("granja 9", FARMS)
        self.assertEqual(r["candidatos"], [{"valor": "0009", "texto": "0009 - Los Olivos"}])


class PiensoTest(unittest.TestCase):
    def ok(self, texto, esperado):
        r = resolver_pienso(texto, PIENSOS)
        self.assertEqual((r["estado"], r["valor"]), ("ok", esperado), f"{texto!r} -> {r}")

    def test_ok(self):
        for texto, cod in [("pienso crecimiento 31", "CC-31"), ("crecimiento 31", "CC-31"),
                           ("ce ce 31", "CC-31"), ("ce ce treinta y uno", "CC-31"),
                           ("cc-31", "CC-31"), ("CC31", "CC-31"), ("crecimiento engorde", "CC-31"),
                           ("acabado engorde", "CC-41"), ("prestarter engorde", "CC-21"),
                           ("gestacion madres", "CM-30"), ("lactación", "CM-40"),
                           ("cm veinte", "CM-20"), ("ele eme cuarenta", None)]:
            if cod is None:
                continue
            with self.subTest(texto):
                self.ok(texto, cod)

    def test_varios(self):
        for texto, esperados in [("crecimiento", {"CC-31", "CC-32", "CL-02"}),
                                 ("acabado", {"CC-41", "CC-42"})]:
            with self.subTest(texto):
                r = resolver_pienso(texto, PIENSOS)
                self.assertEqual(r["estado"], "varios")
                self.assertTrue(esperados <= {c["valor"] for c in r["candidatos"]})

    def test_palabra_exacta_gana_a_parecida(self):
        r = resolver_pienso("starter", PIENSOS)  # no debe colarse 'prestarter' (CC-21)
        self.assertEqual({c["valor"] for c in r["candidatos"]}, {"CC-22", "CL-01"})
        self.assertEqual(resolver_pienso("starter engorde", PIENSOS)["valor"], "CC-22")

    def test_parecida_pide_confirmacion(self):
        r = resolver_pienso("lactancia", PIENSOS)  # 'Lactacion madres'
        self.assertEqual((r["estado"], [c["valor"] for c in r["candidatos"]]), ("varios", ["CM-40"]))

    def test_ninguno(self):
        for texto in ["pienso 77", "queso fresco", ""]:
            with self.subTest(texto):
                self.assertEqual(resolver_pienso(texto, PIENSOS)["estado"], "ninguno")

    def test_codigo_repetido_en_etapas(self):
        r = resolver_pienso("starter medicado", PIENSOS)  # CL-01 sale en etapas 1 y 2
        self.assertEqual((r["estado"], r["valor"]), ("ok", "CL-01"))
        self.assertEqual(len(r["candidatos"]), 1)


class SiloTest(unittest.TestCase):
    def test_ok(self):
        for texto, silo in [("silo dos", "2"), ("el 2", "2"), ("silo 6", "6"), ("silo seis", "6"),
                            ("el segundo", "2"), ("silo número tres", "3"), ("uno", "1")]:
            with self.subTest(texto):
                r = resolver_silo(texto, SILOS)
                self.assertEqual((r["estado"], r["valor"]), ("ok", silo), r)

    def test_kilos_en_la_frase(self):
        r = resolver_silo("6000 kilos al silo 2", SILOS)
        self.assertEqual((r["estado"], r["valor"]), ("ok", "2"))

    def test_varios_y_ninguno(self):
        r = resolver_silo("silo 2 y 3", SILOS)
        self.assertEqual(r["estado"], "varios")
        self.assertEqual({c["valor"] for c in r["candidatos"]}, {"2", "3"})
        for texto in ["silo 9", "el grande", ""]:
            with self.subTest(texto):
                self.assertEqual(resolver_silo(texto, SILOS)["estado"], "ninguno")


if __name__ == "__main__":
    unittest.main()
