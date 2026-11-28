"""Opcional 4: piensos secundarios por etapa, con los datos reales de docs/datos/.

Etapa actual y pendiente (Prevista - Real) de las granjas que se usan:
- 0001 ENGORDE, etapa 2: pendiente 12000 - 9100 = 2900 kg. Secundarios de etapa 2: CC-22, CL-01.
- 0005 ENGORDE, etapa 2: pendiente 11500 - 4800 = 6700 kg.
- 0004 ENGORDE, etapa 4 (la ultima): pendiente 34000 - 17600 = 16400 kg.
- 0009 ENGORDE, etapa 3: Real 33000 > Prevista 25000, pendiente 0.
- 0003 MADRES.
"""

import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PedidoPienso.validaciones import validar_pedido, validar_programa_engorde  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]


def granja(cod):
    return json.loads((DATOS / "granjas" / f"{cod}.json").read_text(encoding="utf-8"))


def brain(cod):
    """Brain falso, sin red, con los datos guardados de la granja."""
    d = granja(cod)
    return {
        "get_farm": lambda g: {"farm": d["farm"]},
        "get_farm_lots": lambda g: d["lotes"],
        "get_farm_silos": lambda g: d["silos"],
        "get_farm_program": lambda g: d["programa"],
        "get_piensos": lambda: {"piensos": PIENSOS},
    }


def pedido(cod, *lineas):
    """pedido("0001", ("CC-21", [(3000, "1")]), ("CC-22", [(2500, "2")]))"""
    return {
        "Granja": cod,
        "FechaPedido": "",
        "LoteGranja": "",
        "Lineas": [
            {"Pienso": p, "LineasPienso": [{"Kilos": str(k), "Silo": s} for k, s in reparto]}
            for p, reparto in lineas
        ],
        "Observaciones": "",
    }


def validar(cod, *lineas):
    return validar_pedido(pedido(cod, *lineas), brain(cod))


def rows(cod):
    return granja(cod)["programa"]["program"]["rows"]


class SecundariosTest(unittest.TestCase):
    def test_en_su_etapa_y_dentro_del_pendiente_vale(self):
        r = validar("0001", ("CC-21", [(3000, "1")]), ("CC-22", [(2500, "2")]))
        self.assertEqual(r["errores"], [])
        self.assertTrue(r["ok"])

    def test_justo_el_pendiente_vale(self):
        r = validar("0001", ("CC-21", [(3000, "1")]), ("CC-22", [(2900, "2")]))
        self.assertTrue(r["ok"], r["errores"])

    def test_medicado_secundario_fuera_de_la_ultima_etapa_vale(self):
        r = validar("0005", ("CC-21", [(3000, "1")]), ("CL-01", [(3000, "2")]))
        self.assertTrue(r["ok"], r["errores"])

    def test_en_otra_etapa_da_error(self):
        r = validar("0001", ("CC-21", [(3000, "1")]), ("CC-32", [(2000, "2")]))
        self.assertFalse(r["ok"])
        self.assertTrue(any("CC-32" in e and "etapa actual" in e for e in r["errores"]), r["errores"])

    def test_secundario_de_una_etapa_ya_pasada_da_error(self):
        r = validar("0009", ("CC-31", [(1000, "1")]), ("CC-22", [(4000, "2")]))
        self.assertTrue(any("CC-22" in e for e in r["errores"]), r["errores"])

    def test_pasado_del_pendiente_da_error(self):
        r = validar("0001", ("CC-21", [(3000, "1")]), ("CC-22", [(3000, "2")]))
        self.assertFalse(r["ok"])
        self.assertTrue(any("CC-22" in e and "pendiente" in e for e in r["errores"]), r["errores"])

    def test_pendiente_se_compara_con_la_suma_de_todas_sus_lineas(self):
        # 1500 + 1500 = 3000 > 2900, aunque cada linea por separado cabe.
        r = validar("0001", ("CC-21", [(3000, "1")]), ("CC-22", [(1500, "2"), (1500, "3")]))
        self.assertTrue(any("CC-22" in e and "pendiente" in e for e in r["errores"]), r["errores"])

    def test_pendiente_cero_da_error(self):
        errores = validar_programa_engorde(pedido("0009", ("CC-32", [(1000, "1")])), rows("0009"), PIENSOS)
        self.assertTrue(any("CC-32" in e and "pendiente" in e for e in errores), errores)

    def test_en_granja_madres_da_error(self):
        r = validar("0003", ("CC-22", [(6000, "1")]))
        self.assertFalse(r["ok"])
        self.assertTrue(any("CC-22" in e for e in r["errores"]), r["errores"])

    def test_medicado_en_la_ultima_etapa_da_error(self):
        # CL-03 es secundario de las etapas 1 y 4; la 4 es la actual y la ultima de 0004.
        errores = validar_programa_engorde(pedido("0004", ("CL-03", [(6000, "1")])), rows("0004"), PIENSOS)
        self.assertTrue(any("CL-03" in e and "medicado" in e for e in errores), errores)

    def test_no_medicado_en_la_ultima_etapa_vale(self):
        errores = validar_programa_engorde(pedido("0004", ("CC-42", [(6000, "1")])), rows("0004"), PIENSOS)
        self.assertEqual(errores, [])


class PrincipalesIgualQueAntesTest(unittest.TestCase):
    def test_principal_de_etapa_no_permitida_sigue_rechazado(self):
        # Checklist 4: CC-21 (etapa 2) en 0009, que esta en la etapa 3.
        r = validar("0009", ("CC-21", [(6000, "1")]))
        self.assertFalse(r["ok"])
        self.assertTrue(any("no esta disponible" in e for e in r["errores"]), r["errores"])

    def test_principal_de_la_etapa_actual_sigue_valiendo(self):
        r = validar("0001", ("CC-21", [(5500, "1")]))
        self.assertTrue(r["ok"], r["errores"])

    def test_maximo_de_etapa_del_principal_no_cambia(self):
        # 0001 etapa 2: maximo 12000 * 1.25 = 15000, Real 9100 -> quedan 5900.
        r = validar("0001", ("CC-21", [(6000, "1")]))
        self.assertTrue(any("Etapa 2" in e for e in r["errores"]), r["errores"])


if __name__ == "__main__":
    unittest.main()
