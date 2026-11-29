"""El checklist oficial de la organización, caso por caso, y las 6 reglas de Recordatorios.

- PedidoPienso: los seis casos de «Checklist final de prueba» de
  `PedidoPienso/GUIA_PEDIDO_PIENSO.md`, con los datos reales de `docs/datos/` (la granja 7 no
  está vigente, la 2 tiene dos lotes activos, el silo 1 de la 1 admite 12000 kg y la 1 está en
  la etapa 2 de engorde).
- Recordatorios: las 6 reglas obligatorias de `Recordatorios/REGLAS_RETO_RECORDATORIOS.md`.

En los casos que tienen que rechazarse, el LLM simulado se equivoca a propósito: dice
`Validado = "Si"` y propone crear con un «sí». El código no le hace caso.

Muchos otros tests prueban lo mismo con más detalle; este sirve de índice para la demo:
cada caso tiene su nombre.

    python -X utf8 -m unittest tests.test_checklist_oficial -v
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_f2_10_base_de_datos as td  # noqa: E402
import test_recordatorios as tr  # noqa: E402


class BrainConObservaciones(td.BrainDatos):
    """El Brain falso de F2-10, que además apunta fecha y observaciones de lo creado."""

    def _create(self, granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
        r = super()._create(granja, fecha_pedido, lote_granja, lines, metadata, observaciones)
        self.creados[-1].update(fecha=fecha_pedido, observaciones=observaciones)
        return r


def parms(r):
    return r["agent_state"]["ModelParms"]


class ChecklistPedidoPiensoTest(unittest.TestCase):
    def no_crea_nunca(self, frase, pedido, brain=None):
        """Primer mensaje con el pedido; después un «sí» con el LLM empeñado en crear."""
        brain = brain or BrainConObservaciones()
        r = td.turno(brain, frase, "PP_CONFIRM", [pedido])
        self.assertNotEqual(td.estado(r), "PP_CONFIRM", r["reply"])
        self.assertFalse(r["delete_conversation"], "un dato malo no cierra")
        r2 = td.turno(brain, "Sí", "PP_CREATE", [pedido], r["agent_state"])
        self.assertEqual(brain.creados, [], r2["reply"])
        self.assertFalse(r2["delete_conversation"])
        return r

    def test_1_granja_no_vigente(self):
        r = self.no_crea_nunca("5000 kilos de CC-21 en el silo 1 de la granja 7",
                               td.pedido("granja 7", [("CC-21", "1", 5000)]))
        self.assertIn("vigente", r["reply"].lower())
        self.assertEqual(td.estado(r), "PP_CAPTURE")

    def test_2_varios_lotes_pregunta_cual(self):
        r = self.no_crea_nunca("5000 kilos de CC-31 en el silo 1 de la granja 2",
                               td.pedido("granja 2", [("CC-31", "1", 5000)]))
        self.assertIn("02", r["reply"])
        self.assertIn("03", r["reply"])
        self.assertEqual(parms(r)["Pedido"][0]["LoteGranja"], "", "no elige el lote por su cuenta")

    def test_3_mas_kilos_de_los_que_caben_en_el_silo(self):
        r = self.no_crea_nunca("13000 kilos de CC-21 en el silo 1 de la granja 1",
                               td.pedido("granja 1", [("CC-21", "1", 13000)]))
        self.assertIn("12000", r["reply"].replace(".", ""))
        self.assertEqual(td.estado(r), "PP_CAPTURE")

    def test_3b_la_capacidad_suma_las_lineas_del_mismo_silo(self):
        # 7000 + 6000 = 13000 en un silo de 12000: cada línea cabe, la suma no.
        self.no_crea_nunca("7000 de CC-21 y 6000 de CC-22 en el silo 1 de la granja 1",
                           td.pedido("granja 1", [("CC-21", "1", 7000), ("CC-22", "1", 6000)]))

    def test_4_engorde_pienso_de_otra_etapa(self):
        # Los Almendros está en la etapa 2 (CC-21): CC-41 es de la 4.
        r = self.no_crea_nunca("5000 kilos de CC-41 en el silo 1 de la granja 1",
                               td.pedido("granja 1", [("CC-41", "1", 5000)]))
        self.assertEqual(td.estado(r), "PP_CAPTURE")

    def test_5_menos_de_5000_kg(self):
        r = self.no_crea_nunca("4000 kilos de CC-21 en el silo 1 de la granja 1",
                               td.pedido("granja 1", [("CC-21", "1", 4000)]))
        self.assertIn("5000", r["reply"].replace(".", ""))

    def test_5b_mas_de_27000_no_se_crea_tal_cual(self):
        # Más de 27000 kg en un pedido no se crea entero: o se rechaza o se propone dividirlo
        # (opcional 2), y en ese caso cada trozo cumple el límite.
        brain = BrainConObservaciones()
        p = td.pedido("granja 4", [("CC-41", "3", 14000), ("CC-41", "4", 16000)], lote="")
        r = td.turno(brain, "14000 de CC-41 en el silo 3 y 16000 en el 4 de la granja 4", "PP_CONFIRM", [p])
        if td.estado(r) == "PP_CONFIRM":
            td.turno(brain, "Sí", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
        for creado in brain.creados:
            self.assertLessEqual(sum(l["kilos"] for l in creado["lines"]), 27000)

    def test_6_pedido_valido_crea_exactamente_lo_del_resumen(self):
        brain = BrainConObservaciones()
        # Etapa 2 de Los Almendros: caben 5900 kg hasta el máximo (12000 * 1,25 - 9100).
        p = td.pedido("granja 1", [("CC-21", "1", 4000), ("CC-21", "2", 1500)])
        p["Observaciones"] = "Llamar antes de llegar"
        r = td.turno(brain, "4000 de CC-21 en el silo 1 y 1500 en el 2 de la granja 1; llamar antes",
                     "PP_CONFIRM", [p])
        self.assertEqual(td.estado(r), "PP_CONFIRM", r["reply"])
        self.assertTrue(r["reply"].startswith("[CONFIRMA]"), r["reply"])
        self.assertEqual(brain.creados, [], "el resumen no crea nada")
        r = td.turno(brain, "Sí", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(len(brain.creados), 1, r["reply"])
        creado = brain.creados[0]
        self.assertEqual(creado["granja"], "0001")
        self.assertEqual(creado["lote"], "03")
        self.assertEqual(creado["observaciones"], "Llamar antes de llegar")
        self.assertEqual(len(creado["fecha"]), 8, "fecha YYYYMMDD")
        lineas = sorted((str(l["silo"]), l["kilos"]) for l in creado["lines"])
        self.assertEqual(lineas, [("1", 4000), ("2", 1500)])
        self.assertTrue(all(l["pienso"] == "CC-21" for l in creado["lines"]))
        self.assertTrue(r["reply"].startswith("[OK]"), r["reply"])

    def test_regla_10_salir_en_cualquier_momento(self):
        brain = BrainConObservaciones()
        r = td.turno(brain, FRASE_VALIDA, "PP_CONFIRM", [PEDIDO_VALIDO])
        r = td.turno(brain, "Salir", "PP_EXIT", [], r["agent_state"])
        self.assertTrue(r["delete_conversation"])
        self.assertEqual(brain.creados, [])


FRASE_VALIDA = "5000 kilos de CC-21 en el silo 1 de la granja 1"
PEDIDO_VALIDO = td.pedido("granja 1", [("CC-21", "1", 5000)])


class ReglasRecordatoriosTest(unittest.TestCase):
    def confirmar_y_si(self, texto, fecha, hora, tono="tono1"):
        brain = tr.FakeBrain()
        frase = f"recuérdame {texto} el {fecha} a las {hora}".replace("  ", " ")
        r, _ = tr.turno(frase, tr.llm("REM_CONFIRM", texto, fecha, hora, tono), None, brain)
        r2, _ = tr.turno("sí", tr.llm("REM_CREATE", texto, fecha, hora, tono), r["agent_state"], brain)
        return brain, r, r2

    def test_1_alarma_sin_texto(self):
        brain, r, _ = self.confirmar_y_si("", "20-08-2027", "15:00")
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])
        self.assertEqual(len(brain.creados), 1)
        self.assertEqual(brain.creados[0]["text"], "")

    def test_2_fecha_que_no_existe(self):
        brain, r, _ = self.confirmar_y_si("Regar", "31-02-2027", "15:00")
        self.assertEqual(tr.estado(r), "REM_CAPTURE", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_2b_formato_que_se_envia(self):
        brain, _, _ = self.confirmar_y_si("Regar", "20-08-2027", "17:05")
        self.assertEqual(brain.creados[0]["scheduled_at"], "2027-08-20 17:05")

    def test_3_en_el_pasado(self):
        brain, r, _ = self.confirmar_y_si("Regar", "20-08-2025", "15:00")
        self.assertNotEqual(tr.estado(r), "REM_CONFIRM", r["reply"])
        self.assertEqual(brain.creados, [])

    def test_4_tono_que_no_existe_es_tono1(self):
        brain, _, _ = self.confirmar_y_si("Regar", "20-08-2027", "15:00", tono="tono9")
        self.assertEqual(brain.creados[0]["tone"], "tono1")

    def test_4b_tono_valido_se_respeta(self):
        brain, _, _ = self.confirmar_y_si("Regar", "20-08-2027", "15:00", tono="tono3")
        self.assertEqual(brain.creados[0]["tone"], "tono3")

    def test_5_sin_resumen_no_crea(self):
        # El LLM salta directo a crear en el primer mensaje: primero tiene que salir el resumen.
        brain = tr.FakeBrain()
        r, _ = tr.turno("recuérdame regar el 20-08-2027 a las 15:00", tr.llm("REM_CREATE", "Regar", "20-08-2027", "15:00"),
                        None, brain)
        self.assertEqual(brain.creados, [])
        self.assertEqual(tr.estado(r), "REM_CONFIRM", r["reply"])

    def test_6_salir(self):
        brain = tr.FakeBrain()
        r, _ = tr.turno("recuérdame regar el 20-08-2027 a las 15:00",
                        tr.llm("REM_CONFIRM", "Regar", "20-08-2027", "15:00"), None, brain)
        r, _ = tr.turno("salir", tr.llm("REM_EXIT"), r["agent_state"], brain)
        self.assertTrue(r["delete_conversation"])
        self.assertEqual(brain.creados, [])


if __name__ == "__main__":
    unittest.main()
