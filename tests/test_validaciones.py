import json
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PedidoPienso.validaciones import (  # noqa: E402
    ERROR_BRAIN,
    a_kilos,
    etapa_actual,
    kilos_por_silo,
    limites_etapa,
    validar_catalogo,
    validar_kilos,
    validar_lote,
    validar_pedido,
    validar_programa_engorde,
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

    def test_punto_como_separador_de_miles(self):
        self.assertEqual(a_kilos("6.000"), 6000)
        self.assertEqual(a_kilos("12.500"), 12500)
        self.assertEqual(a_kilos("1.000.000"), 1000000)
        self.assertEqual(a_kilos("6.000,0"), 6000)
        self.assertEqual(a_kilos(" 6 000 "), 6000)

    def test_numeros_no_se_reinterpretan(self):
        self.assertEqual(a_kilos(6.0), 6)
        self.assertIsNone(a_kilos(12.345))

    def test_invalidos(self):
        for valor in ("", None, "abc", "12.5", True, "nan", "inf", "6.000,5", "6.00.0"):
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


def fila_engorde(etapa, pienso, real, prevista=25000, desvio_inf=25, desvio=40):
    return {
        "Granja": "0004", "Pienso": pienso, "Descripcion": "", "Etapa": etapa,
        "Prevista": prevista, "Real": real, "DesvioInf": desvio_inf, "Desvio": desvio,
    }


PIENSOS_ENGORDE = [
    {"Pienso": "CC-31", "Descripcion": "", "Principal": True, "Medicado": False, "Etapa": 3},
    {"Pienso": "CC-41", "Descripcion": "", "Principal": True, "Medicado": False, "Etapa": 4},
    {"Pienso": "CC-41M", "Descripcion": "", "Principal": True, "Medicado": True, "Etapa": 4},
]


class TestProgramaEngorde(unittest.TestCase):
    def rows(self, real_etapa3=12700, real_etapa4=0, pienso4="CC-41"):
        return [
            fila_engorde(1, "CC-11", 20000),
            fila_engorde(2, "CC-21", 20000),
            fila_engorde(3, "CC-31", real_etapa3),
            fila_engorde(4, pienso4, real_etapa4),
        ]

    def test_pienso_etapa_actual_ok(self):
        self.assertEqual(validar_programa_engorde(pedido(("CC-31", [("6000", "1")])), self.rows(), PIENSOS_ENGORDE), [])

    def test_pienso_etapa_anterior_rechazado(self):
        errores = validar_programa_engorde(pedido(("CC-21", [("6000", "1")])), self.rows(), PIENSOS_ENGORDE)
        self.assertEqual(len(errores), 1)
        self.assertIn("no esta disponible", errores[0])

    def test_pienso_fuera_del_programa_rechazado(self):
        self.assertEqual(len(validar_programa_engorde(pedido(("XX-99", [("6000", "1")])), self.rows(), PIENSOS_ENGORDE)), 1)

    def test_guia_5000_no_alcanza_minimo_para_etapa_4(self):
        p = pedido(("CC-31", [("5000", "1")]), ("CC-41", [("1000", "2")]))
        errores = validar_programa_engorde(p, self.rows(), PIENSOS_ENGORDE)
        self.assertEqual(errores, ["Faltan 1050 kg de etapa 3 para pedir etapa 4."])

    def test_guia_6050_alcanza_minimo_y_permite_etapa_4(self):
        p = pedido(("CC-41", [("1000", "2")]), ("CC-31", [("6050", "1")]))
        self.assertEqual(validar_programa_engorde(p, self.rows(), PIENSOS_ENGORDE), [])

    def test_guia_supera_maximo(self):
        errores = validar_programa_engorde(pedido(("CC-31", [("5000", "1")])), self.rows(real_etapa3=33000), PIENSOS_ENGORDE)
        self.assertEqual(errores, ["Etapa 3: solo quedan 2000 kg hasta el maximo."])

    def test_maximo_suma_varias_lineas_de_la_etapa(self):
        p = pedido(("CC-31", [("1500", "1"), ("1500", "2")]))
        self.assertEqual(len(validar_programa_engorde(p, self.rows(real_etapa3=33000), PIENSOS_ENGORDE)), 1)

    def test_medicado_en_ultima_etapa_rechazado(self):
        rows = self.rows(real_etapa3=20000, real_etapa4=100, pienso4="CC-41M")
        errores = validar_programa_engorde(pedido(("CC-41M", [("6000", "1")])), rows, PIENSOS_ENGORDE)
        self.assertEqual(len(errores), 1)
        self.assertIn("medicado", errores[0])

    def test_no_medicado_en_ultima_etapa_ok(self):
        rows = self.rows(real_etapa3=20000, real_etapa4=100)
        self.assertEqual(validar_programa_engorde(pedido(("CC-41", [("6000", "1")])), rows, PIENSOS_ENGORDE), [])

    def test_todo_a_cero_empieza_en_etapa_1(self):
        rows = [fila_engorde(1, "CC-11", 0), fila_engorde(2, "CC-21", 0)]
        self.assertEqual(validar_programa_engorde(pedido(("CC-11", [("6000", "1")])), rows, PIENSOS_ENGORDE), [])
        self.assertEqual(len(validar_programa_engorde(pedido(("CC-21", [("6000", "1")])), rows, PIENSOS_ENGORDE)), 1)


class TestCatalogo(unittest.TestCase):
    PIENSOS = PIENSOS_ENGORDE + [
        {"Pienso": "M-01", "Descripcion": "", "Principal": True, "Medicado": False, "Etapa": None},
    ]

    def test_pienso_de_engorde_en_granja_engorde(self):
        self.assertEqual(validar_catalogo(pedido(("CC-31", [("6000", "1")])), self.PIENSOS, "ENGORDE"), [])

    def test_pienso_de_madres_en_granja_madres(self):
        self.assertEqual(validar_catalogo(pedido(("M-01", [("6000", "1")])), self.PIENSOS, "MADRES"), [])

    def test_no_se_mezclan_circuitos(self):
        self.assertEqual(len(validar_catalogo(pedido(("M-01", [("6000", "1")])), self.PIENSOS, "ENGORDE")), 1)
        self.assertEqual(len(validar_catalogo(pedido(("CC-31", [("6000", "1")])), self.PIENSOS, "MADRES")), 1)

    def test_pienso_inexistente(self):
        self.assertEqual(len(validar_catalogo(pedido(("ZZ-00", [("6000", "1")])), self.PIENSOS, "MADRES")), 1)

    def test_un_error_por_pienso_aunque_vaya_a_varios_silos(self):
        p = pedido(("M-01", [("3000", "1"), ("3000", "2")]))
        self.assertEqual(len(validar_catalogo(p, self.PIENSOS, "ENGORDE")), 1)


class TestValidarLote(unittest.TestCase):
    def lots(self, *activos, inactivos=("01",)):
        return [{"Lote": l, "Estado": True} for l in activos] + [{"Lote": l, "Estado": False} for l in inactivos]

    def test_sin_lote_activo(self):
        lote, errores, pregunta, _ = validar_lote("", self.lots())
        self.assertEqual((lote, len(errores), pregunta), ("", 1, None))

    def test_un_lote_activo_se_rellena(self):
        self.assertEqual(validar_lote("", self.lots("03")), ("03", [], None, []))

    def test_varios_lotes_activos_pregunta(self):
        lote, errores, pregunta, candidatos = validar_lote("", self.lots("03", "04"))
        self.assertEqual((lote, errores, candidatos), ("", [], ["03", "04"]))
        self.assertIn("03", pregunta)

    def test_varios_lotes_y_el_usuario_ya_eligio(self):
        self.assertEqual(validar_lote("04", self.lots("03", "04")), ("04", [], None, []))

    def test_lote_inactivo_rechazado(self):
        lote, errores, _, _ = validar_lote("01", self.lots("03"))
        self.assertEqual((lote, len(errores)), ("", 1))


class ErrorHttp(Exception):
    """Imita requests.HTTPError: lleva response.status_code."""

    def __init__(self, status_code):
        super().__init__(status_code)
        self.response = type("Respuesta", (), {"status_code": status_code})()


def brain_falso(farm=None, lots=None, silos=None, program=None, piensos=None):
    def get_farm(granja):
        if farm is None:
            raise ErrorHttp(404)
        return {"farm": farm}

    return {
        "get_farm": get_farm,
        "get_farm_lots": lambda g: {"count": len(lots or []), "lots": lots or []},
        "get_farm_silos": lambda g: {"count": len(silos or []), "silos": silos or []},
        "get_farm_program": lambda g: {"program": program or {}},
        "get_piensos": lambda: {"count": len(piensos or []), "piensos": piensos or []},
    }


class TestValidarPedido(unittest.TestCase):
    FARM_ENGORDE = {"Granja": "0004", "Nombre": "Los Olivos", "TipoGranja": "ENGORDE", "Localidad": "", "Vigente": True}
    SILOS = [{"Granja": "0004", "Silo": 1, "Capacidad": 10000}, {"Granja": "0004", "Silo": 2, "Capacidad": 10000}]
    PROGRAMA = {"program_type": "ENGORDE", "farm": "0004", "rows": [
        fila_engorde(3, "CC-31", 12700), fila_engorde(4, "CC-41", 0),
    ]}

    def brain(self, farm=FARM_ENGORDE, lots=None):
        lots = lots if lots is not None else [{"Lote": "03", "Estado": True}]
        return brain_falso(farm, lots, self.SILOS, self.PROGRAMA, PIENSOS_ENGORDE)

    def test_pedido_valido_normalizado(self):
        r = validar_pedido(pedido(("CC-31", [("6000", "01")])), self.brain())
        self.assertTrue(r["ok"], r["errores"])
        self.assertEqual(r["pedido_normalizado"]["LoteGranja"], "03")
        self.assertEqual(r["pedido_normalizado"]["Lineas"][0]["LineasPienso"][0], {"Kilos": 6000, "Silo": "1"})

    def test_acepta_la_lista_de_modelparms(self):
        self.assertTrue(validar_pedido([pedido(("CC-31", [("6000", "1")]))], self.brain())["ok"])

    def test_varias_granjas_rechazado(self):
        r = validar_pedido([pedido(("CC-31", [("6000", "1")])), pedido(("CC-31", [("6000", "1")]))], self.brain())
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["errores"]), 1)

    def test_checklist_1_granja_no_vigente(self):
        r = validar_pedido(pedido(("CC-31", [("6000", "1")])), self.brain(farm=dict(self.FARM_ENGORDE, Vigente=False)))
        self.assertFalse(r["ok"])
        self.assertIn("no esta vigente", r["errores"][0])

    def test_granja_inexistente(self):
        r = validar_pedido(pedido(("CC-31", [("6000", "1")])), brain_falso(farm=None))
        self.assertFalse(r["ok"])
        self.assertIn("no existe", r["errores"][0])

    def test_get_farm_falla_por_red_no_dice_que_no_existe(self):
        for error in (ConnectionError("sin red"), TimeoutError("timeout"), ErrorHttp(500)):
            brain = self.brain()
            brain["get_farm"] = lambda g, e=error: (_ for _ in ()).throw(e)
            r = validar_pedido(pedido(("CC-31", [("6000", "1")])), brain)
            self.assertFalse(r["ok"])
            self.assertEqual(r["errores"], [ERROR_BRAIN], error)

    def test_checklist_2_varios_lotes_pregunta_sin_elegir(self):
        lots = [{"Lote": "03", "Estado": True}, {"Lote": "04", "Estado": True}]
        r = validar_pedido(pedido(("CC-31", [("6000", "1")])), self.brain(lots=lots))
        self.assertFalse(r["ok"])
        self.assertEqual(r["errores"], [])
        self.assertEqual(r["lotes_candidatos"], ["03", "04"])
        self.assertEqual(r["pedido_normalizado"]["LoteGranja"], "")

    def test_sin_lote_activo(self):
        r = validar_pedido(pedido(("CC-31", [("6000", "1")])), self.brain(lots=[{"Lote": "01", "Estado": False}]))
        self.assertFalse(r["ok"])

    def test_checklist_3_supera_capacidad_silo(self):
        r = validar_pedido(pedido(("CC-31", [("6000", "1"), ("4001", "1")])), self.brain())
        self.assertFalse(r["ok"])
        self.assertTrue(any("capacidad" in e for e in r["errores"]))

    def test_checklist_4_pienso_de_etapa_no_permitida(self):
        r = validar_pedido(pedido(("CC-41", [("6000", "1")])), self.brain())
        self.assertFalse(r["ok"])
        self.assertTrue(any("Faltan" in e for e in r["errores"]))

    def test_checklist_5_menos_de_5000(self):
        r = validar_pedido(pedido(("CC-31", [("4000", "1")])), self.brain())
        self.assertFalse(r["ok"])
        self.assertTrue(any("minimo" in e for e in r["errores"]))

    def test_pienso_de_madres_en_granja_engorde(self):
        piensos = PIENSOS_ENGORDE + [{"Pienso": "M-01", "Descripcion": "", "Principal": True, "Medicado": False, "Etapa": None}]
        brain = brain_falso(self.FARM_ENGORDE, [{"Lote": "03", "Estado": True}], self.SILOS, self.PROGRAMA, piensos)
        self.assertFalse(validar_pedido(pedido(("M-01", [("6000", "1")])), brain)["ok"])

    def test_error_de_brain_no_da_ok(self):
        brain = self.brain()
        brain["get_farm_silos"] = lambda g: (_ for _ in ()).throw(RuntimeError("timeout"))
        r = validar_pedido(pedido(("CC-31", [("6000", "1")])), brain)
        self.assertFalse(r["ok"])

    def test_no_modifica_el_pedido_original(self):
        original = pedido(("CC-31", [("6000", "01")]))
        validar_pedido(original, self.brain())
        self.assertEqual(original["Lineas"][0]["LineasPienso"][0], {"Kilos": "6000", "Silo": "01"})


DATOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "datos")


def cargar_json(*ruta):
    with open(os.path.join(DATOS, *ruta), encoding="utf-8") as f:
        return json.load(f)


class TestLimitesConDatosReales(unittest.TestCase):
    """Granjas reales de docs/datos/: los limites deben ser exactos, sin errores de coma flotante."""

    def test_limites_exactos_en_todas_las_granjas_engorde(self):
        for nombre in sorted(os.listdir(os.path.join(DATOS, "granjas"))):
            program = cargar_json("granjas", nombre)["programa"]["program"]
            if program.get("program_type") != "ENGORDE":
                continue
            for row in program["rows"]:
                prevista = Decimal(str(row["Prevista"]))
                esperado_min = prevista * (100 - Decimal(str(row["DesvioInf"]))) / 100
                esperado_max = prevista * (100 + Decimal(str(row["Desvio"]))) / 100
                with self.subTest(granja=nombre, etapa=row["Etapa"]):
                    minimo, maximo = limites_etapa(row)
                    self.assertEqual(Decimal(str(minimo)), esperado_min)
                    self.assertEqual(Decimal(str(maximo)), esperado_max)

    def test_granja_0001_etapa_3_admite_justo_el_maximo(self):
        rows = cargar_json("granjas", "0001.json")["programa"]["program"]["rows"]
        piensos = cargar_json("piensos.json")
        piensos = piensos.get("piensos", piensos) if isinstance(piensos, dict) else piensos
        self.assertEqual(limites_etapa(rows[2])[1], 30800)
        self.assertEqual(validar_programa_engorde(pedido(("CC-31", [("30800", "1")])), rows, piensos), [])
        self.assertEqual(
            validar_programa_engorde(pedido(("CC-31", [("30801", "1")])), rows, piensos),
            ["Etapa 3: solo quedan 30800 kg hasta el maximo."],
        )


if __name__ == "__main__":
    unittest.main()
