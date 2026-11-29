"""F2-13, auditoría de matching por voz (granja, pienso, silo y lote), con los datos reales.

La rama samuel-auditoria-matching traía los arreglos de `PedidoPienso/matching.py` sin test;
estos tests los fijan. Regla 7: voz -> código oficial; si duda, preguntar ('varios').

    python -X utf8 -m unittest tests.test_f2_13_matching -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_matching import FARMS, PIENSOS, SILOS  # noqa: E402
from PedidoPienso import matching  # noqa: E402


def r_granja(texto):
    r = matching.resolver_granja(texto, FARMS)
    return r["estado"], r["valor"]


def r_pienso(texto):
    r = matching.resolver_pienso(texto, PIENSOS)
    return r["estado"], r["valor"]


def r_silo(texto):
    r = matching.resolver_silo(texto, SILOS)
    return r["estado"], r["valor"]


class GranjaTest(unittest.TestCase):
    def test_mas_no_es_mas_del_sol(self):
        self.assertEqual(r_granja("quiero más pienso para la granja 3"), ("ok", "0003"))
        self.assertEqual(r_granja("Mas del Sol"), ("ok", "0006"))

    def test_dos_granjas_pregunta(self):
        for texto in ("granja 3 y 4", "granja 9 o 2"):
            with self.subTest(texto=texto):
                self.assertEqual(r_granja(texto)[0], "varios")

    def test_numero_de_pienso_no_es_granja(self):
        tras_granja, sueltos = matching._numeros_de_granja("5000 kilos de CL-02")
        self.assertEqual((tras_granja, sueltos), ([], []))

    def test_el_segundo_no_es_la_0002(self):
        self.assertNotEqual(r_granja("el segundo"), ("ok", "0002"))

    def test_catalan(self):
        self.assertEqual(r_granja("granja nou"), ("ok", "0009"))

    def test_nombre_y_numero_de_otra_cosa(self):
        self.assertEqual(r_granja("6000 de CC-41 para Los Olivos"), ("ok", "0009"))

    def test_localidad_en_castellano(self):
        self.assertEqual(matching.LOCALIDAD_EN_CASTELLANO["lerida"], "lleida")


class PiensoTest(unittest.TestCase):
    def test_correccion_no_x_sino_y(self):
        self.assertEqual(r_pienso("No CC-31 sino CC-32"), ("ok", "CC-32"))

    def test_deletreado_por_la_voz(self):
        for texto in ("C.E.C.E.21", "cece 41"):
            with self.subTest(texto=texto):
                estado, valor = r_pienso(texto)
                self.assertEqual(estado, "ok", texto)
                self.assertIn(valor, ("CC-21", "CC-41"))

    def test_numeros_de_otros_campos_no_cuentan(self):
        for texto, esperado in (("CC-41 lote 3", "CC-41"), ("CC-21 silo 22", "CC-21")):
            with self.subTest(texto=texto):
                self.assertEqual(r_pienso(texto), ("ok", esperado))

    def test_numero_suelto_pregunta(self):
        for texto in ("2", "el 1"):
            with self.subTest(texto=texto):
                self.assertNotEqual(r_pienso(texto)[0], "ok")

    def test_el_primero_no_es_cl_01(self):
        self.assertNotEqual(r_pienso("el primero"), ("ok", "CL-01"))


class SiloTest(unittest.TestCase):
    def test_kilos_en_letra_no_son_el_silo(self):
        self.assertEqual(r_silo("seis mil kilos en el silo 2"), ("ok", "2"))

    def test_lote_o_granja_no_son_el_silo(self):
        for texto in ("silo 2 lote 3", "silo 2 de la granja 3"):
            with self.subTest(texto=texto):
                self.assertEqual(r_silo(texto), ("ok", "2"))


class LoteTest(unittest.TestCase):
    CANDIDATOS = [{"valor": "02", "texto": "Lote 02 (entró 12/09/2025)"},
                  {"valor": "03", "texto": "Lote 03 (entró 18/06/2026)"}]

    def lote(self, texto):
        r = matching.resolver_lote(texto, self.CANDIDATOS)
        return r["estado"], r["valor"]

    def test_por_numero(self):
        for texto in ("el 3", "lote tres", "el lote 03"):
            with self.subTest(texto=texto):
                self.assertEqual(self.lote(texto), ("ok", "03"))

    def test_por_mes(self):
        self.assertEqual(self.lote("el de junio"), ("ok", "03"))
        self.assertEqual(self.lote("el de setembre"), ("ok", "02"))

    def test_kilos_silo_y_granja_no_son_el_lote(self):
        self.assertEqual(self.lote("el 3, silo 2"), ("ok", "03"))
        self.assertEqual(self.lote("el 2 y 3000 kilos"), ("ok", "02"))

    def test_dos_lotes_pregunta(self):
        self.assertNotEqual(self.lote("el tercero, dos")[0], "ok")


if __name__ == "__main__":
    unittest.main()
