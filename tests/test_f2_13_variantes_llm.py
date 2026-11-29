"""F2-13: el mismo mensaje del granjero da el mismo resultado, rellene el LLM el JSON como lo rellene.

Auditoría del 29/11 (docs/auditoria/variantes_llm_pienso.md). Cada clase es un patrón: una frase
de docs/PRUEBAS_RELOJ.md, tools/escenarios.py o registros/, y las formas PLAUSIBLES en que el LLM
devuelve el JSON para ella. El resultado tiene que ser el mismo o, si no puede, seguro: preguntar,
nunca crear sin un «sí» al mismo resumen y nunca elegir por el usuario.

Brain falso con los datos reales: tests/test_f2_10_base_de_datos.py.
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_f2_10_base_de_datos as td  # noqa: E402
from PedidoPienso.PedidoPiensoAgent import PedidoPiensoAgent  # noqa: E402

pedido, turno, estado = td.pedido, td.turno, td.estado


class BrainConObs(td.BrainDatos):
    """Como BrainDatos, pero apunta también las observaciones que se mandan a Brain."""

    def _create(self, granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
        resultado = super()._create(granja, fecha_pedido, lote_granja, lines, metadata, observaciones)
        self.creados[-1]["observaciones"] = observaciones
        return resultado


def parms(r):
    return r["agent_state"]["ModelParms"]


def granja(r):
    return parms(r)["Pedido"][0]["Granja"] if parms(r).get("Pedido") else ""


def lote(r):
    return parms(r)["Pedido"][0]["LoteGranja"] if parms(r).get("Pedido") else ""


def sin_lineas(p):
    p = copy.deepcopy(p)
    for linea in p["Lineas"]:
        linea["LineasPienso"] = []
    return p


class EleccionDeCandidatoTest(unittest.TestCase):
    """«¿Qué granja: 0002 - El Robledal?» (banco C2) o «¿Qué pienso: CC-22?» (registro 02:50).

    El estado guarda el código del candidato y el prompt dice «si ya hay un código, déjalo»: si
    el granjero contesta «No» o «¿Cómo?» y el LLM lo copia, se daba por elegido. Ahora elige la
    frase del granjero; lo que copie el LLM no cuenta.
    """

    FRASE = "5000 kilos de CC-31 para 34.300 germans jakesa colomé cb número 2"

    def pregunta_granja(self, brain):
        r = turno(brain, self.FRASE, "PP_CAPTURE", [pedido("2", [("CC-31", "1", 5000)])])
        self.assertIn("¿Qué granja", r["reply"])
        return r

    def test_no_o_cualquier_otra_cosa_no_elige_la_granja(self):
        for frase in ("No", "No es esa", "¿Cómo?", "en el silo 1"):
            for copia in ("0002", "2", "número 2"):
                with self.subTest(frase=frase, llm=copia):
                    brain = td.BrainDatos()
                    r = self.pregunta_granja(brain)
                    r = turno(brain, frase, "PP_CAPTURE", [pedido(copia, [("CC-31", "1", 5000)])],
                              r["agent_state"])
                    self.assertIn("granja", r["reply"].lower())
                    self.assertNotIn("lote", r["reply"].lower())  # no ha pasado a la pregunta siguiente
                    self.assertNotEqual(estado(r), "PP_CONFIRM")

    def test_si_o_decir_la_granja_la_elige(self):
        for frase, copia in (("Sí", "0002"), ("Sí", "2"), ("Sí, esa", "0002"), ("La 2", "la 2"),
                             ("El Robledal", "0002"), ("El Robledal", "El Robledal")):
            with self.subTest(frase=frase, llm=copia):
                brain = td.BrainDatos()
                r = self.pregunta_granja(brain)
                r = turno(brain, frase, "PP_CAPTURE", [pedido(copia, [("CC-31", "1", 5000)])],
                          r["agent_state"])
                self.assertEqual(granja(r), "0002", r["reply"])
                self.assertIn("lote", r["reply"].lower())  # la 0002 tiene dos lotes: lo pregunta

    def test_si_con_otra_granja_es_la_otra(self):
        brain = td.BrainDatos()
        r = self.pregunta_granja(brain)
        r = turno(brain, "Sí, pero para la granja 3", "PP_CAPTURE",
                  [pedido("granja 3", [("CC-31", "1", 5000)])], r["agent_state"])
        self.assertEqual(granja(r), "0003", r["reply"])

    def test_pienso_dudoso_igual(self):
        def primero(brain):
            p = sin_lineas(pedido("granja 1", [("C22", "", "")]))
            r = turno(brain, "C22 para la granja 1", "PP_CAPTURE", [p])
            self.assertIn("¿Qué pienso: CC-22", r["reply"])
            return r
        for frase, copia, elige in (("No", "CC-22", False), ("¿Cómo?", "CC-22", False),
                                    ("No", "C22", False), ("Sí", "CC-22", True), ("Sí", "C22", True),
                                    ("El starter", "CC-22", True)):
            with self.subTest(frase=frase, llm=copia):
                brain = td.BrainDatos()
                r = primero(brain)
                p = sin_lineas(pedido("0001", [(copia, "", "")]))
                r = turno(brain, frase, "PP_CAPTURE", [p], r["agent_state"])
                pienso = parms(r)["Pedido"][0]["Lineas"][0]["Pienso"]
                if elige:
                    self.assertEqual(pienso, "CC-22", r["reply"])
                    self.assertIn("kilos", r["reply"])
                else:
                    self.assertIn("pienso", r["reply"].lower(), r["reply"])
                    self.assertNotIn("kilos", r["reply"])


class EleccionDeLoteTest(unittest.TestCase):
    """«¿Qué lote? 02 o 03» (P04/P05, banco C9). Manda lo que dice el granjero, no lo que el LLM
    haya puesto en LoteGranja. Registro 03:26: «El tercero, dos.» -> el LLM puso 03; vacío, el
    código cogía el 02. Es ambiguo: ahora se pregunta otra vez."""

    def elegir(self, frase, lote_llm):
        brain = td.BrainDatos()
        r = turno(brain, "5000 kilos de CC-31 para la granja 2 en el silo 1", "PP_CAPTURE",
                  [pedido("granja 2", [("CC-31", "1", 5000)])])
        self.assertIn("¿Qué lote?", r["reply"])
        return turno(brain, frase, "PP_CONFIRM", [pedido("0002", [("CC-31", "1", 5000)], lote=lote_llm)],
                     r["agent_state"]), brain

    def test_el_mismo_lote_diga_lo_que_diga_el_llm(self):
        for frase, esperado in (("El 2", "02"), ("el 3", "03"), ("El 03", "03"), ("el segundo", "03"),
                                ("la primera", "02"), ("el tercero", "03"), ("el lote 3", "03")):
            for lote_llm in ("", "02", "03", "2", "3"):
                with self.subTest(frase=frase, llm=lote_llm):
                    r, brain = self.elegir(frase, lote_llm)
                    self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])
                    self.assertEqual(lote(r), esperado, r["reply"])
                    self.assertEqual(brain.creados, [])

    def test_frase_ambigua_vuelve_a_preguntar(self):
        for frase in ("El tercero, dos.", "el segundo, el 2", "el quinto"):
            for lote_llm in ("", "02", "03"):
                with self.subTest(frase=frase, llm=lote_llm):
                    r, _ = self.elegir(frase, lote_llm)
                    self.assertEqual(estado(r), "PP_CAPTURE", r["reply"])
                    self.assertIn("¿Qué lote?", r["reply"])

    def test_si_la_frase_no_dice_numero_vale_lo_del_llm(self):
        # «El de junio»: el código no lo entiende y el LLM lo traduce con el texto del candidato.
        r, _ = self.elegir("el de junio", "03")
        self.assertEqual(lote(r), "03", r["reply"])

    def test_numeros_de_silo_o_kilos_no_son_el_lote(self):
        r, _ = self.elegir("el 3, en el silo 2", "03")
        self.assertEqual(lote(r), "03", r["reply"])
        r, _ = self.elegir("el 2 y que sean 5000 kilos", "02")
        self.assertEqual(lote(r), "02", r["reply"])


class LoteEscritoDeOtraFormaTest(unittest.TestCase):
    """Banco C3/C4 («…de la granja 2, lote 3»): el LLM pone «03», «3», «lote 3», «Lote 03» o
    «tres». Con «03» o «3» salía el resumen; con lo demás volvía a preguntar el lote."""

    def test_mismo_resumen(self):
        respuestas = set()
        for lote_llm in ("03", "3", "lote 3", "Lote 03", "tres", "el 3", "Lote 03 (entró 18/06/2026)"):
            with self.subTest(llm=lote_llm):
                r = turno(td.BrainDatos(), "5000 kilos de CC-31 en el silo 1 de la granja 2, lote 3",
                          "PP_CONFIRM", [pedido("granja 2", [("CC-31", "1", 5000)], lote=lote_llm)])
                self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])
                respuestas.add(r["reply"])
        self.assertEqual(len(respuestas), 1, respuestas)

    def test_lote_que_no_existe_mismo_error(self):
        respuestas = set()
        for lote_llm in ("04", "4", "lote 4", "Lote 04", "cuatro"):
            r = turno(td.BrainDatos(), "5000 kilos de CC-21 en el silo 1 de la granja 1, lote 4",
                      "PP_CONFIRM", [pedido("granja 1", [("CC-21", "1", 5000)], lote=lote_llm)])
            self.assertIn("El lote 04 no está activo", r["reply"])
            respuestas.add(r["reply"])
        self.assertEqual(len(respuestas), 1, respuestas)


class ObservacionesDeRellenoTest(unittest.TestCase):
    """P01: el LLM a veces rellena Observaciones con «Ninguna», «N/A» o «-». Salía «Obs: Ninguna.»
    en el resumen y se mandaba a Brain como observación del pedido."""

    def test_relleno_es_sin_observaciones(self):
        for obs in ("Ninguna", "ninguno", "N/A", "-", "Sin observaciones", "null", "None", "Nada", "No"):
            with self.subTest(obs=obs):
                brain = BrainConObs()
                p = pedido("granja 1", [("CC-21", "1", 5000)])
                p["Observaciones"] = obs
                r = turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM", [p])
                self.assertNotIn("Obs:", r["reply"])
                turno(brain, "Sí", "PP_CREATE", parms(r)["Pedido"], r["agent_state"])
                self.assertEqual(len(brain.creados), 1)
                self.assertEqual(brain.creados[0]["observaciones"], "")

    def test_una_observacion_de_verdad_se_queda(self):
        p = pedido("granja 1", [("CC-21", "1", 5000)])
        p["Observaciones"] = "Llamar antes de venir"
        r = turno(td.BrainDatos(), "5000 kilos de CC-21 en el silo 1 de la granja 1, que llamen antes de venir",
                  "PP_CONFIRM", [p])
        self.assertIn("Obs: Llamar antes de venir.", r["reply"])


class FechaEnOtroFormatoTest(unittest.TestCase):
    """P28 («…para el sábado»): el prompt pide YYYYMMDD, pero el LLM a veces escribe 2026-12-05 o
    05/12/2026. Salía «No entiendo la fecha de entrega» en vez del resumen."""

    def test_mismo_resumen(self):
        respuestas = set()
        for fecha in ("20261201", "2026-12-01", "01/12/2026", "1/12/2026", "01-12-2026", "2026/12/01"):
            with self.subTest(fecha=fecha):
                p = pedido("granja 1", [("CC-21", "1", 5000)])
                p["FechaPedido"] = fecha
                r = turno(td.BrainDatos(), "5000 kilos de CC-21 en el silo 1 de la granja 1 para el martes",
                          "PP_CONFIRM", [p])
                self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])
                self.assertEqual(parms(r)["Pedido"][0]["FechaPedido"], "20261201")
                respuestas.add(r["reply"])
        self.assertEqual(len(respuestas), 1, respuestas)


class KilosEnOtroFormatoTest(unittest.TestCase):
    """Registro 03:47 («5.000 kilitos»): el LLM pasa los kilos como «5000», «5.000», 5000… y a
    veces «5,000» (salía «Total 5 kg»), «5.000 kilitos» o «5 toneladas» (volvía a preguntar)."""

    def test_mismos_kilos(self):
        for kilos in ("5000", "5.000", 5000, 5000.0, "5,000", "5.000 kilitos", "5 toneladas", "5000 kg"):
            with self.subTest(kilos=kilos):
                r = turno(td.BrainDatos(), "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1",
                          "PP_CONFIRM", [pedido("granja 1", [("CC-21", "1", kilos)])])
                self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])
                self.assertIn("Total 5000 kg", r["reply"])

    def test_decimales_de_tonelada(self):
        r = turno(td.BrainDatos(), "Quiero 5,5 toneladas de CC-21 en el silo 1 de la granja 1",
                  "PP_CONFIRM", [pedido("granja 1", [("CC-21", "1", "5,5 toneladas")])])
        self.assertIn("Total 5500 kg", r["reply"])


class NoAlResumenTest(unittest.TestCase):
    """P20 («No» al resumen): el LLM deja el pedido, vacía las líneas, vacía el pedido entero o
    contesta PP_WAITING_REQUEST. Salía «¿Qué quieres cambiar?», «¿Qué pienso quieres?» o «¿Para
    qué granja es?» (pedido perdido) según el caso. Ahora siempre lo primero y el pedido sigue."""

    def resumen(self, brain):
        r = turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM",
                  [pedido("granja 1", [("CC-21", "1", 5000)])])
        self.assertEqual(estado(r), "PP_CONFIRM")
        return r

    def test_no_siempre_pregunta_que_cambiar(self):
        variantes = {
            "igual": ("PP_CAPTURE", lambda v: [v]),
            "sin líneas": ("PP_CAPTURE", lambda v: [dict(v, Lineas=[])]),
            "sin granja": ("PP_CAPTURE", lambda v: [dict(v, Granja="")]),
            "sin pedido": ("PP_CAPTURE", lambda v: []),
            "salir vacío": ("PP_EXIT", lambda v: []),
            "espera vacío": ("PP_WAITING_REQUEST", lambda v: []),
        }
        for nombre, (est, hacer) in variantes.items():
            for frase in ("No", "No, espera", "mejor no"):
                with self.subTest(llm=nombre, frase=frase):
                    brain = td.BrainDatos()
                    r = self.resumen(brain)
                    pedidos = hacer(copy.deepcopy(parms(r)["PedidoValidado"]))
                    agente = PedidoPiensoAgent({"user_text": frase, "previous_state": r["agent_state"]}, brain)
                    agente.set_llm_response({
                        "ModelName": "PedidoPienso", "Message_text": "¿Para qué granja es el pedido?",
                        "Message_voice": "", "ModelParms": {"Pedido": pedidos, "Estado": est}})
                    agente.validateResponse()
                    agente.processResponse()
                    r2 = agente.build_result()
                    self.assertIn("¿Qué quieres cambiar?", r2["reply"])
                    self.assertFalse(r2["delete_conversation"])
                    self.assertEqual(granja(r2), "0001")
                    self.assertEqual(parms(r2)["Pedido"][0]["Lineas"][0]["Pienso"], "CC-21")
                    self.assertEqual(brain.creados, [])

    def test_no_con_un_cambio_sigue_valiendo(self):
        brain = td.BrainDatos()
        r = self.resumen(brain)
        r = turno(brain, "No, mejor 5500", "PP_CAPTURE",
                  [pedido("0001", [("CC-21", "1", 5500)], lote="03")], r["agent_state"])
        self.assertIn("5500 kg", r["reply"])
        self.assertEqual(estado(r), "PP_CONFIRM")


class SiConEstadoDeConsultaTest(unittest.TestCase):
    """P02 («Sí» al resumen): con PP_CREATE o PP_CAPTURE se creaba; con PP_INFO_PEDIDO («te repito
    el pedido») volvía a enseñar el resumen. Un «sí» solo es un «sí»."""

    def test_si_crea_con_cualquier_estado(self):
        for est in ("PP_CREATE", "PP_CAPTURE", "PP_CONFIRM", "PP_INFO_PEDIDO", "PP_INFO_FARMS"):
            with self.subTest(llm=est):
                brain = td.BrainDatos()
                r = turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM",
                          [pedido("granja 1", [("CC-21", "1", 5000)])])
                r = turno(brain, "Sí", est, parms(r)["Pedido"], r["agent_state"])
                self.assertEqual(len(brain.creados), 1, r["reply"])

    def test_pregunta_no_crea(self):
        brain = td.BrainDatos()
        r = turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM",
                  [pedido("granja 1", [("CC-21", "1", 5000)])])
        r = turno(brain, "¿Qué llevo?", "PP_INFO_PEDIDO", parms(r)["Pedido"], r["agent_state"])
        self.assertEqual(brain.creados, [])
        self.assertEqual(estado(r), "PP_CONFIRM")


class ConsultaConEstadoDeCapturaTest(unittest.TestCase):
    """P24 («¿Qué silos tiene la granja 9?») a mitad de un pedido de la 0001: con PP_INFO_SILOS se
    enseñan los silos; con PP_CAPTURE o PP_CONFIRM y la granja 9 en el pedido, el pedido pasaba a
    la 0009 y salía un error de etapa; con PP_CAPTURE y la 0001, otra vez el resumen."""

    def test_siempre_la_consulta_y_el_pedido_no_cambia(self):
        for est in ("PP_INFO_SILOS", "PP_CAPTURE", "PP_CONFIRM"):
            for g in ("granja 9", "0001"):
                with self.subTest(llm=est, granja=g):
                    brain = td.BrainDatos()
                    r = turno(brain, "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1", "PP_CONFIRM",
                              [pedido("granja 1", [("CC-21", "1", 5000)])])
                    p = copy.deepcopy(parms(r)["PedidoValidado"])
                    p["Granja"] = g
                    r = turno(brain, "¿Qué silos tiene la granja 9?", est, [p], r["agent_state"])
                    self.assertIn("Silos de Los Olivos", r["reply"])
                    self.assertEqual(granja(r), "0001")
                    self.assertEqual(brain.creados, [])

    def test_etapa_de_otra_granja(self):
        for est in ("PP_INFO_PROGRAM", "PP_CAPTURE"):
            with self.subTest(llm=est):
                brain = td.BrainDatos()
                r = turno(brain, "Quiero pienso para Los Olivos", "PP_CAPTURE",
                          [dict(pedido("los olivos", []), Lineas=[])])
                r = turno(brain, "¿En qué etapa está la granja 1?", est,
                          [dict(pedido("granja 1", []), Lineas=[])], r["agent_state"])
                self.assertTrue(r["reply"].startswith("[INFO] Los Almendros"), r["reply"])
                self.assertEqual(granja(r), "0009")

    def test_pedir_con_kilos_no_es_consulta(self):
        r = turno(td.BrainDatos(), "¿Me pones 5000 kilos de CC-21 en el silo 1 de la granja 1?", "PP_CONFIRM",
                  [pedido("granja 1", [("CC-21", "1", 5000)])])
        self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])


class NumeroDeGranjaComoSiloTest(unittest.TestCase):
    """Registro 03:24: «5.000 kilos de CC31 para el número 2». El LLM puso «número 2» en el silo
    (y nada en la granja); otras veces lo pone en la granja (banco C2). Con «La granja dos»
    después, el silo 2 quedaba puesto sin que el granjero dijera «silo». Ahora el número suelto no
    es el silo: se pregunta como en el otro caso."""

    FRASE = "5.000 kilos de CC31 para el número 2"

    def test_no_queda_puesto_el_silo(self):
        for g, silo in (("", "número 2"), ("", "2"), ("número 2", ""), ("número 2", "número 2")):
            with self.subTest(granja=g, silo=silo):
                brain = td.BrainDatos()
                r = turno(brain, self.FRASE, "PP_CAPTURE", [pedido(g, [("CC31", silo, "5000")])])
                self.assertNotEqual(estado(r), "PP_CONFIRM", r["reply"])
                lp = parms(r)["Pedido"][0]["Lineas"][0]["LineasPienso"][0]
                self.assertEqual(lp["Silo"], "", r["reply"])
                # «La granja dos» (el LLM copia la línea tal cual estaba en el estado).
                linea = parms(r)["Pedido"][0]["Lineas"][0]
                p = pedido("la granja dos", [(linea["Pienso"], lp["Silo"], lp["Kilos"])])
                r = turno(brain, "La granja dos", "PP_CAPTURE", [p], r["agent_state"])
                self.assertIn("¿En qué silo", r["reply"])

    def test_con_la_palabra_silo_si(self):
        r = turno(td.BrainDatos(), "5.000 kilos de CC31 para el silo 2 de la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", [("CC31", "2", "5000")])])
        self.assertEqual(parms(r)["Pedido"][0]["Lineas"][0]["LineasPienso"][0]["Silo"], "2")

    def test_respuesta_a_en_que_silo_si(self):
        brain = td.BrainDatos()
        r = turno(brain, "5000 kilos de CC-21 para la granja 1", "PP_CAPTURE",
                  [pedido("granja 1", [("CC-21", "", "5000")])])
        self.assertIn("¿En qué silo", r["reply"])
        r = turno(brain, "para el número 1", "PP_CAPTURE",
                  [pedido("0001", [("CC-21", "número 1", "5000")])], r["agent_state"])
        self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])


class DatoSueltoEnOtraLineaTest(unittest.TestCase):
    """Banco C5: «Van en el silo 1» -> «De la granja 1, 5000 kilos de CC-21». El prompt pide
    rellenar ESA línea, pero el LLM a veces crea otra y deja la suelta: salía «¿Qué pienso
    quieres?» aunque lo acababa de decir."""

    def test_mismo_resumen(self):
        suelta = {"Pienso": "", "LineasPienso": [{"Kilos": "", "Silo": "1"}]}
        variantes = {
            "rellena": [{"Pienso": "CC-21", "LineasPienso": [{"Kilos": "5000", "Silo": "1"}]}],
            "suelta + nueva": [suelta, {"Pienso": "CC-21", "LineasPienso": [{"Kilos": "5000", "Silo": ""}]}],
            "nueva + suelta": [{"Pienso": "CC-21", "LineasPienso": [{"Kilos": "5000", "Silo": ""}]}, suelta],
            "pienso aparte": [{"Pienso": "", "LineasPienso": [{"Kilos": "5000", "Silo": "1"}]},
                              {"Pienso": "CC-21", "LineasPienso": []}],
        }
        for nombre, lineas in variantes.items():
            with self.subTest(llm=nombre):
                brain = td.BrainDatos()
                p0 = dict(pedido("", []), Lineas=[copy.deepcopy(suelta)])
                r = turno(brain, "Van en el silo 1", "PP_CAPTURE", [p0])
                p = dict(pedido("granja 1", []), Lineas=copy.deepcopy(lineas))
                r = turno(brain, "De la granja 1, 5000 kilos de CC-21", "PP_CONFIRM", [p], r["agent_state"])
                self.assertEqual(estado(r), "PP_CONFIRM", r["reply"])
                self.assertIn("CC-21: 5000 kg silo 1. Total 5000 kg", r["reply"])

    def test_dos_piensos_de_verdad_no_se_juntan(self):
        p = dict(pedido("granja 1", []), Lineas=[
            {"Pienso": "CC-21", "LineasPienso": [{"Kilos": "5000", "Silo": "1"}]},
            {"Pienso": "CC-31", "LineasPienso": [{"Kilos": "3000", "Silo": "3"}]}])
        r = turno(td.BrainDatos(), "5000 de CC-21 en el silo 1 y 3000 de CC-31 en el silo 3 de la granja 1",
                  "PP_CONFIRM", [p])
        self.assertIn("Total 8000 kg", r["reply"])


if __name__ == "__main__":
    unittest.main()
