import json
import sys
import unittest
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PedidoPienso import opcionales as op  # noqa: E402

DATOS = RAIZ / "docs" / "datos"
PIENSOS = json.loads((DATOS / "piensos.json").read_text(encoding="utf-8"))["piensos"]


def cargar(cod):
    return json.loads((DATOS / "granjas" / f"{cod}.json").read_text(encoding="utf-8"))


def granja(cod):
    d = cargar(cod)
    return d["farm"], d["programa"]["program"]


def ahora(y, m, d, h):
    # Hora local sin zona horaria, como ahora_espana() cuando no hay tzdata (Windows).
    # Asi los tests no dependen de que exista la zona "Europe/Madrid".
    return datetime(y, m, d, h, 0)


class FechaTest(unittest.TestCase):
    def test_entrega(self):
        # 2026-11-23 es lunes
        casos = [((2026, 11, 23, 10), date(2026, 11, 24)), ((2026, 11, 23, 13), date(2026, 11, 25)),
                 ((2026, 11, 27, 12), date(2026, 11, 30)), ((2026, 11, 27, 13), date(2026, 12, 1)),
                 ((2026, 11, 28, 9), date(2026, 11, 30)), ((2026, 11, 28, 15), date(2026, 11, 30)),
                 ((2026, 11, 29, 9), date(2026, 11, 30)), ((2026, 11, 29, 14), date(2026, 12, 1))]
        for args, esperado in casos:
            with self.subTest(args):
                self.assertEqual(op.fecha_entrega(ahora(*args)), esperado)

    def test_ajustar(self):
        self.assertEqual(op.ajustar_fecha(date(2026, 11, 25), ahora(2026, 11, 23, 9)), date(2026, 11, 25))
        self.assertEqual(op.ajustar_fecha(date(2026, 11, 28), ahora(2026, 11, 23, 9)), date(2026, 11, 30))
        self.assertEqual(op.ajustar_fecha(date(2026, 11, 29), ahora(2026, 11, 23, 14)), date(2026, 12, 1))

    def test_dia(self):
        self.assertEqual(op.fecha_desde_dia(25, ahora(2026, 11, 23, 9)), date(2026, 11, 25))
        self.assertEqual(op.fecha_desde_dia(10, ahora(2026, 11, 23, 9)), date(2026, 12, 10))
        self.assertEqual(op.fecha_desde_dia(31, ahora(2026, 11, 23, 9)), date(2026, 12, 31))
        self.assertEqual(op.fecha_desde_dia(30, ahora(2027, 1, 31, 9)), date(2027, 3, 30))
        self.assertEqual(op.formato_fecha(date(2026, 8, 19)), "20260819")


class DividirTest(unittest.TestCase):
    def pedido(self, *lineas):
        return {"Granja": "0009", "FechaPedido": "20260820", "LoteGranja": "04", "Observaciones": "x",
                "Lineas": [{"Pienso": p, "LineasPienso": [{"Kilos": str(k), "Silo": s} for k, s in ls]}
                           for p, ls in lineas]}

    def test_no_divide(self):
        p = self.pedido(("CC-31", [(27000, "1")]))
        self.assertEqual(op.dividir_pedido(p), [p])

    def test_divide(self):
        p = self.pedido(("CC-31", [(20000, "1"), (15000, "2")]), ("CC-32", [(10000, "3")]))
        hijos = op.dividir_pedido(p)
        self.assertEqual(len(hijos), 2)
        self.assertEqual(sum(op.total_kilos(h) for h in hijos), 45000)
        acumulado = {}
        for h in hijos:
            self.assertTrue(5000 <= op.total_kilos(h) <= 27000)
            self.assertEqual((h["Granja"], h["LoteGranja"], h["Observaciones"]), ("0009", "04", "x"))
            for g in h["Lineas"]:
                for l in g["LineasPienso"]:
                    clave = (g["Pienso"], l["Silo"])
                    acumulado[clave] = acumulado.get(clave, 0) + int(l["Kilos"])
        self.assertEqual(acumulado, {("CC-31", "1"): 20000, ("CC-31", "2"): 15000, ("CC-32", "3"): 10000})

    def test_lineas_raras_no_se_dividen(self):
        for p in [self.pedido(("CC-31", [(30000, "1"), (0, "2")])),
                  self.pedido(("CC-31", [("muchos", "1")]))]:
            with self.subTest(p):
                self.assertEqual(op.dividir_pedido(p), [p])

    def test_tres(self):
        hijos = op.dividir_pedido(self.pedido(("CC-31", [(60000, "1")])))
        self.assertEqual([op.total_kilos(h) for h in hijos], [20000] * 3)


class InfoTest(unittest.TestCase):
    def test_engorde(self):
        f, p = granja("0009")
        self.assertEqual(op.info_granja(f, p), {"tipo": "ENGORDE", "etapa": 3, "pienso": "CC-31", "pendiente": 0})
        f, p = granja("0001")
        info = op.info_granja(f, p)
        self.assertEqual((info["etapa"], info["pendiente"]), (2, 2900))

    def test_madres(self):
        f, p = granja("0003")
        self.assertIsNone(op.info_granja(f, p)["etapa"])
        self.assertIn("madres", op.mensaje_granja(f, p))

    def test_mensaje(self):
        f, p = granja("0001")
        self.assertEqual(op.mensaje_granja(f, p), "Los Almendros: etapa 2, pienso CC-21, pendiente 2900 kg "
                                                  "(caben 5900). Ya puedes pedir CC-31 (etapa 3).")


class SecundarioTest(unittest.TestCase):
    def test_secundarios(self):
        f, p = granja("0001")  # etapa 2, pendiente 2900
        self.assertIsNone(op.validar_secundario("CC-22", 2900, p, PIENSOS))
        self.assertIn("supera", op.validar_secundario("CC-22", 3000, p, PIENSOS))
        self.assertIn("etapa actual", op.validar_secundario("CC-32", 100, p, PIENSOS))
        self.assertIn("no es un pienso secundario", op.validar_secundario("CC-21", 100, p, PIENSOS))
        f, p = granja("0003")
        self.assertIn("madres", op.validar_secundario("CC-22", 100, p, PIENSOS))
        self.assertTrue(op.es_secundario("CC-22", PIENSOS))
        self.assertTrue(op.es_secundario("CL-03", PIENSOS))
        self.assertFalse(op.es_secundario("CC-21", PIENSOS))
        self.assertFalse(op.es_secundario("CM-20", PIENSOS))

    def test_medicado_ultima_etapa(self):
        f, p = granja("0004")  # etapa actual 4 (la última), pendiente 16400
        self.assertIn("medicado", op.validar_secundario("CL-03", 100, p, PIENSOS))
        self.assertIsNone(op.validar_secundario("CC-42", 100, p, PIENSOS))


class ListadosTest(unittest.TestCase):
    def test_listas(self):
        self.assertIn("CL-01 Starter medicado", op.listar_piensos(PIENSOS))
        self.assertEqual(op.listar_piensos(PIENSOS).count("CL-01"), 1)
        self.assertIn("E3 CC-31 33000/25000 kg", op.listar_programa(granja("0009")[1]))
        self.assertIn("silo 1: 10000 kg", op.listar_silos(cargar("0009")["silos"]["silos"]))


if __name__ == "__main__":
    unittest.main()
