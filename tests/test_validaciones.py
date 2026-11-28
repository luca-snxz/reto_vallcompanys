import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PedidoPienso.validaciones import (  # noqa: E402
    a_kilos,
    etapa_actual,
    kilos_por_silo,
    limites_etapa,
    validar_kilos,
    validar_programa_madres,
    validar_silos,
)


def pedido(*lineas):
    """pedido(("CC-31", [("6000", "1"), ("4000", "2")]), ...)"""
    return {
        "Granja": "0004",
        "FechaPedido": "",
        "LoteGranja": "",
        "Lineas": [
            {"Pienso": p, "LineasPienso": [{"Kilos": k, "Silo": s} for k, s in reparto]}
            for p, reparto in lineas
        ],
        "Observaciones": "",
    }


class TestAKilos(unittest.TestCase):
    def test_convierte(self):
        self.assertEqual(a_kilos("6000"), 6000)
        self.assertEqual(a_kilos(6000), 6000)
        self.assertEqual(a_kilos("6000.0"), 6000)

    def test_invalidos(self):
        for valor in ("", None, "abc", "12.5", True, "nan", "inf"):
            self.assertIsNone(a_kilos(valor), valor)


class TestValidarKilos(unittest.TestCase):
    def test_limites_incluidos(self):
        self.assertEqual(validar_kilos(pedido(("CC-31", [("5000", "1")]))), [])
        self.assertEqual(validar_kilos(pedido(("CC-31", [("27000", "1")]))), [])

    def test_menos_de_5000(self):
        self.assertEqual(len(validar_kilos(pedido(("CC-31", [("4999", "1")])))), 1)

    def test_mas_de_27000(self):
        self.assertEqual(len(validar_kilos(pedido(("CC-31", [("27001", "1")])))), 1)

    def test_suma_varias_lineas(self):
        p = pedido(("CC-31", [("3000", "1"), ("1000", "2")]), ("CC-32", [("1000", "3")]))
        self.assertEqual(validar_kilos(p), [])

    def test_linea_cero_o_negativa(self):
        self.assertTrue(validar_kilos(pedido(("CC-31", [("6000", "1"), ("0", "2")]))))
        self.assertTrue(validar_kilos(pedido(("CC-31", [("6000", "1"), ("-100", "2")]))))

    def test_sin_lineas(self):
        self.assertTrue(validar_kilos(pedido()))


class TestSilos(unittest.TestCase):
    SILOS = [
        {"Granja": "0004", "Silo": 1, "Capacidad": 8000},
        {"Granja": "0004", "Silo": 2, "Capacidad": 5000},
    ]

    def test_kilos_por_silo_suma_lineas_al_mismo_silo(self):
        p = pedido(("CC-31", [("3000", "1")]), ("CC-32", [("4000", "01")]))
        self.assertEqual(kilos_por_silo(p), {"1": 7000})

    def test_dentro_de_capacidad(self):
        p = pedido(("CC-31", [("8000", "1"), ("5000", "2")]))
        self.assertEqual(validar_silos(p, self.SILOS), [])

    def test_supera_capacidad(self):
        self.assertEqual(len(validar_silos(pedido(("CC-31", [("8001", "1")])), self.SILOS)), 1)

    def test_supera_capacidad_sumando_varias_lineas(self):
        p = pedido(("CC-31", [("5000", "1")]), ("CC-32", [("4000", "1")]))
        self.assertEqual(len(validar_silos(p, self.SILOS)), 1)

    def test_silo_de_otra_granja(self):
        self.assertEqual(len(validar_silos(pedido(("CC-31", [("1000", "9")])), self.SILOS)), 1)


class TestProgramaMadres(unittest.TestCase):
    ROWS = [
        {"Granja": "0001", "Pienso": "M-01", "Descripcion": "Gestacion", "Silo": 1},
        {"Granja": "0001", "Pienso": "M-02", "Descripcion": "Lactacion", "Silo": 2},
    ]

    def test_pienso_correcto_en_cada_silo(self):
        p = pedido(("M-01", [("3000", "1")]), ("M-02", [("3000", "2")]))
        self.assertEqual(validar_programa_madres(p, self.ROWS), [])

    def test_pienso_en_silo_equivocado(self):
        p = pedido(("M-01", [("3000", "1"), ("3000", "2")]))
        self.assertEqual(len(validar_programa_madres(p, self.ROWS)), 1)

    def test_silo_sin_programa(self):
        self.assertEqual(len(validar_programa_madres(pedido(("M-01", [("6000", "3")])), self.ROWS)), 1)

    def test_silo_como_texto_con_ceros(self):
        self.assertEqual(validar_programa_madres(pedido(("M-02", [("6000", "02")])), self.ROWS), [])


class TestEtapas(unittest.TestCase):
    def rows(self, *reales):
        return [{"Etapa": i + 1, "Real": r} for i, r in enumerate(reales)]

    def test_etapa_mas_alta_con_real(self):
        self.assertEqual(etapa_actual(self.rows(20000, 12700, 0, 0)), 2)
        self.assertEqual(etapa_actual(self.rows(20000, 30000, 1, 0)), 3)

    def test_todo_a_cero_es_etapa_1(self):
        self.assertEqual(etapa_actual(self.rows(0, 0, 0)), 1)

    def test_limites_ejemplo_guia(self):
        minimo, maximo = limites_etapa({"Prevista": 25000, "DesvioInf": 25, "Desvio": 40})
        self.assertAlmostEqual(minimo, 18750)
        self.assertAlmostEqual(maximo, 35000)


if __name__ == "__main__":
    unittest.main()
