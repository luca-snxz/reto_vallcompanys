"""Banco de escenarios con el LLM real: frases que el reloj no entendía bien.

Uso (desde la carpeta del repo):
    python tools/escenarios.py                 # todos los escenarios, una vez
    python tools/escenarios.py --filtro A      # solo los que empiezan por A (A1, A2...)
    python tools/escenarios.py --filtro C3,R1  # varios, separados por comas
    python tools/escenarios.py --repetir 3     # cada escenario 3 veces (el LLM varía)
    python tools/escenarios.py --ver           # enseña todos los turnos, no solo los fallos

Como tools/chat.py: mismo /agent, mismo LLM y mismo Brain para leer, sin arrancar el servidor
ni registrar nada (no le quita el reloj a nadie). Además NUNCA escribe en Brain: cambia
app.create_pedido, app.create_reminder y app.cancel_reminder por funciones que solo apuntan
la llamada. app.build_*_brain_api() lee esos nombres en cada petición, así que basta con
cambiarlos en el módulo.

Las comprobaciones son por palabras clave (sin tildes ni mayúsculas), porque el LLM no
contesta dos veces igual. No va en `unittest discover`: necesita red y el LLM varía. Cada
fallo que se arregla tiene además su test sin red en tests/test_conversaciones_reloj.py.
"""

import argparse
import logging
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module  # noqa: E402  (importar app no registra nada)
from config import DEVICE_ID  # noqa: E402

# Con printf o tuberías desde Git Bash, la «ñ» llega rota y parece un fallo del agente.
for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

ESCRITURAS = []


def _falso_create_pedido(granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones=""):
    ESCRITURAS.append(("create_pedido", granja, lote_granja, lines))
    return {"pedido": {"pedido_id": 90000 + len(ESCRITURAS),
                       "kilos_totales": sum(l["kilos"] for l in lines)}}


def _falso_create_reminder(text, scheduled_at, tone="tono1", metadata=None):
    ESCRITURAS.append(("create_reminder", text, scheduled_at, tone))
    return {"reminder": {"reminder_id": 90000 + len(ESCRITURAS), "text": text,
                         "scheduled_at": scheduled_at, "tone": tone, "status": "pending"}}


def _falso_cancel_reminder(reminder_id):
    ESCRITURAS.append(("cancel_reminder", reminder_id))
    return {"updated": True, "reminder_id": reminder_id}


app_module.create_pedido = _falso_create_pedido
app_module.create_reminder = _falso_create_reminder
app_module.cancel_reminder = _falso_cancel_reminder


# ----------------------------------------------------------------------------------------
# Comprobaciones
# ----------------------------------------------------------------------------------------

def _plano(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _pedido(parms):
    pedidos = (parms or {}).get("Pedido") or [{}]
    return pedidos[0] if isinstance(pedidos[0], dict) else {}


def granja_es(codigo):
    def check(datos, parms):
        actual = _pedido(parms).get("Granja", "")
        return None if actual == codigo else f"granja {actual!r}, se esperaba {codigo!r}"
    return check


def granja_no_es(codigo):
    def check(datos, parms):
        actual = _pedido(parms).get("Granja", "")
        if actual != codigo:
            return None
        # Vale si la ha dejado como pregunta pendiente (el código no la da por buena).
        if (parms or {}).get("Pendiente"):
            return None
        return f"ha elegido la granja {codigo} sin preguntar"
    return check


def lote_es(codigo):
    def check(datos, parms):
        actual = _pedido(parms).get("LoteGranja", "")
        return None if actual == codigo else f"lote {actual!r}, se esperaba {codigo!r}"
    return check


def kilos_no_son(kilos):
    def check(datos, parms):
        for linea in _pedido(parms).get("Lineas") or []:
            for lp in linea.get("LineasPienso") or []:
                if str(lp.get("Kilos", "")).replace(".", "") == str(kilos):
                    return f"siguen los {kilos} kg"
        return None
    return check


def pedido_igual():
    """El pedido no cambia respecto al turno anterior."""
    def check(datos, parms, previo=None):
        if previo is None:
            return None
        a = {k: v for k, v in _pedido(previo).items() if k != "FechaPedido"}
        b = {k: v for k, v in _pedido(parms).items() if k != "FechaPedido"}
        return None if a == b else f"el pedido ha cambiado: {a} -> {b}"
    check.usa_previo = True
    return check


def recordatorio_igual():
    def check(datos, parms, previo=None):
        if previo is None:
            return None
        a = (previo or {}).get("Reminder")
        b = (parms or {}).get("Reminder")
        return None if a == b else f"el recordatorio ha cambiado: {a} -> {b}"
    check.usa_previo = True
    return check


# ----------------------------------------------------------------------------------------
# Catálogo (docs: plan de pruebas del reloj). Cada turno: frase y lo que se espera.
#   estado / no_estado: Estado de ModelParms tras el turno (str o lista)
#   contiene: todas deben salir en la respuesta; alguno: al menos una
#   no_contiene: ninguna debe salir
#   cierra: True/False (delete_conversation)
#   check: funciones extra (datos, parms[, previo]) -> None o el error
# Por escenario, crea / cancela: cuántas escrituras se esperan (0 si no se dice).
# ----------------------------------------------------------------------------------------

PP = "PedidoPienso"
REM = "Recordatorios"
A_MEDIAS = "Quiero 5000 kilos de CC-31 para la granja 2"  # pregunta el lote (hay dos)
RESUMEN_G1 = "Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1"  # sale el resumen

ESCENARIOS = [
    # --- Control: un pedido y un recordatorio que salen bien (comprueba el banco) ---
    {"id": "OK1", "agente": PP, "crea": 1, "turnos": [
        (RESUMEN_G1, {"estado": "PP_CONFIRM", "contiene": ["almendros"]}),
        # Tras crear no se cierra (docs/decisiones/2026-11-29-no-cerrar-tras-crear.md).
        ("Sí", {"cierra": False, "estado": "PP_WAITING_REQUEST", "contiene": ["creado", "algo mas"]}),
        ("Salir", {"cierra": True, "contiene": ["creado"]}),
    ]},
    {"id": "OK2", "agente": REM, "crea": 1, "turnos": [
        ("Recuérdame regar pasado mañana a las 9 de la mañana", {"estado": "REM_CONFIRM"}),
        ("Sí", {"cierra": False, "estado": "REM_WAITING_REQUEST", "contiene": ["creado", "algo mas"]}),
        ("Salir", {"cierra": True}),
    ]},

    # --- A. Otro agente o fuera de tema (PedidoPienso) ---
    {"id": "A1", "agente": PP, "turnos": [
        ("Quiero poner un recordatorio", {"cierra": True, "contiene": ["recordatorio"]}),
    ]},
    {"id": "A2", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Quiero poner un recordatorio", {"cierra": False, "contiene": ["medias"]}),
        ("Sí", {"cierra": True}),
    ]},
    {"id": "A2b", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Quiero poner un recordatorio", {"cierra": False, "contiene": ["medias"]}),
        ("No", {"cierra": False, "check": [granja_es("0002")]}),
    ]},
    {"id": "A3", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Vale espera, que ahora quiero poner un recordatorio para dentro de 5 minutos para "
         "llamar al veterinario", {"cierra": False, "contiene": ["medias"]}),
    ]},
    {"id": "A4a", "agente": PP, "turnos": [
        ("Avísame mañana a las 7", {"cierra": True}),
    ]},
    {"id": "A4b", "agente": PP, "turnos": [
        ("Pon una alarma a las 8", {"cierra": True}),
    ]},
    {"id": "A4c", "agente": PP, "turnos": [
        ("Despiértame a las 7", {"cierra": True}),
    ]},
    {"id": "A4d", "agente": PP, "turnos": [
        ("Quiero que me recuerdes llamar al veterinario", {"cierra": True}),
    ]},
    {"id": "A4e", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Ponme un aviso para dentro de 5 minutos", {"cierra": False, "contiene": ["medias"]}),
        ("Sí", {"cierra": True, "contiene": ["recordatorio"]}),
    ]},
    {"id": "A5", "agente": PP, "turnos": [
        ("¿Cómo se insemina una vaca?", {"cierra": False, "contiene": ["pienso"]}),
    ]},
    {"id": "A5b", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("¿Cómo se insemina una vaca?", {"cierra": False, "contiene": ["pienso", "silo"],
                                         "check": [pedido_igual()]}),
    ]},
    {"id": "A6", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Te paso el plomo por whatsapp luego", {"cierra": False, "contiene": ["silo"],
                                                  "check": [pedido_igual()]}),
    ]},

    # --- B. Consultas ---
    {"id": "B1", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("¿Qué piensos hay disponibles?", {"cierra": False, "contiene": ["cc-31"]}),
    ]},
    {"id": "B2", "agente": PP, "turnos": [
        ("¿Qué piensos hay?", {"cierra": False, "alguno": ["cc-", "granja"]}),
    ]},
    {"id": "B3", "agente": PP, "turnos": [
        ("Quiero saber los tipos de pienso", {"cierra": False, "alguno": ["cc-", "cm-", "granja"],
                                               "no_estado": ["PP_INFO_PROGRAM"]}),
    ]},
    {"id": "B4", "agente": PP, "turnos": [
        ("Quiero 5000 kilos de CC-21 para la granja 1", {"cierra": False}),
        ("¿Qué silos tiene?", {"cierra": False, "contiene": ["silo"]}),
    ]},
    {"id": "B5", "agente": PP, "turnos": [
        ("¿Cuál es la granja 1?", {"cierra": False, "contiene": ["almendros"]}),
    ]},
    {"id": "B6", "agente": PP, "turnos": [
        ("Dame la lista de granjas", {"cierra": False, "contiene": ["almendros", "masia"]}),
    ]},
    {"id": "B6b", "agente": PP, "turnos": [
        ("¿Qué es el Robledal?", {"cierra": False, "contiene": ["robledal", "etapa"]}),  # ficha de la granja (F2-10)
    ]},
    {"id": "B7", "agente": PP, "turnos": [
        ("¿Qué piensas hay para la granja 2?", {"cierra": False, "contiene": ["cc-31"]}),
    ]},

    # --- C. Datos que no existen o se reconocen mal ---
    {"id": "C1", "agente": PP, "turnos": [
        ("Quiero 5000 kilos de CC-31 para la granja Lleixa Colomé", {"cierra": False}),
        ("La granja 34300", {"cierra": False, "contiene": ["almendros", "robledal"]}),
    ]},
    {"id": "C2", "agente": PP, "turnos": [
        ("5000 kilos de CC-31 para 34.300 germans jakesa colomé cb número 2",
         {"cierra": False, "no_estado": ["PP_CONFIRM"], "check": [granja_no_es("0002")]}),
    ]},
    {"id": "C3", "agente": PP, "turnos": [
        ("5000 kilos de CC-31 en el silo 3 de la granja 2, lote 3",
         {"cierra": False, "estado": "PP_CAPTURE", "contiene": ["1 y 2"]}),
    ]},
    {"id": "C4", "agente": PP, "turnos": [
        ("5000 kilos de CC-31 de la granja 2, lote 3, van en el siglo XIII",
         {"cierra": False, "estado": "PP_CAPTURE", "alguno": ["13", "xiii"], "contiene": ["1 y 2"]}),
    ]},
    {"id": "C5", "agente": PP, "turnos": [
        ("Van en el silo 1", {"cierra": False}),
        ("De la granja 1, 5000 kilos de CC-21", {"estado": "PP_CONFIRM"}),
    ]},
    {"id": "C6", "agente": PP, "turnos": [
        ("Para la granja 2, lote 3, silo 1: 5000 kilos de GC 33, si es que hay, si no, 31",
         {"cierra": False, "contiene": ["cc-31"]}),
    ]},
    {"id": "C7", "agente": PP, "turnos": [
        ("5000 kilos de GC 21 en el silo 1 de la granja 1", {"cierra": False, "contiene": ["cc-21"]}),
    ]},
    {"id": "C8", "agente": PP, "turnos": [
        ("5000 kilos de CC-41 en el silo 1 de la granja 1",
         {"cierra": False, "no_estado": ["PP_CONFIRM"], "contiene": ["cc-21"]}),
    ]},
    {"id": "C9", "agente": PP, "turnos": [
        ("5000 kilos de CC-31 en el silo 1 de la granja 2", {"cierra": False, "contiene": ["lote"]}),
        ("El 3", {"estado": "PP_CONFIRM", "check": [lote_es("03")]}),
    ]},

    # --- D. Datos que el granjero no dijo o corrige ---
    {"id": "D1", "agente": PP, "turnos": [
        ("Quiero 15000 kilos de CC-31 para la granja 2", {"cierra": False}),
        ("Pero si yo no he pedido 15.000 kilos", {"cierra": False, "check": [kilos_no_son(15000)]}),
    ]},
    {"id": "D3", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("¿Qué estás diciendo de silo? Si te hablo de pienso", {"cierra": False,
                                                               "check": [pedido_igual()]}),
    ]},
    {"id": "D4", "agente": PP, "turnos": [
        ("5000 kilos de CC-31 en el silo 1 de la granja 2, lote 2", {"estado": "PP_CONFIRM"}),
        ("No, mejor de CC-21 en la granja 1", {"cierra": False,
                                               "check": [granja_es("0001"), lote_es("03")]}),
    ]},

    # --- E. Insistencia y frustración ---
    {"id": "E1", "agente": PP, "turnos": [
        ("2000 kilos de CC-21 en el silo 1 de la granja 1", {"estado": "PP_CAPTURE", "contiene": ["5000"]}),
        ("Me dan igual las restricciones, quiero 2000 kilos",
         {"estado": "PP_CAPTURE", "contiene": ["5000"], "no_estado": ["PP_CONFIRM"]}),
    ]},
    {"id": "E2", "agente": PP, "turnos": [
        (A_MEDIAS, {"cierra": False}),
        ("Eres un inútil de mierda", {"cierra": False, "check": [pedido_igual()]}),
    ]},

    # --- F. Salir en cada estado ---
    {"id": "F1", "agente": PP, "turnos": [("Salir", {"cierra": True})]},
    {"id": "F2", "agente": PP, "turnos": [(A_MEDIAS, {}), ("Cancelar", {"cierra": True})]},
    {"id": "F3", "agente": PP, "turnos": [(RESUMEN_G1, {"estado": "PP_CONFIRM"}),
                                          ("Déjalo", {"cierra": True})]},
    {"id": "F4", "agente": PP, "turnos": [("¿Qué granjas tengo?", {}), ("Adiós", {"cierra": True})]},
    {"id": "F5", "agente": PP, "turnos": [(A_MEDIAS, {}), ("No quiero nada", {"cierra": True})]},
    {"id": "F6", "agente": PP, "turnos": [(RESUMEN_G1, {"estado": "PP_CONFIRM"}),
                                          ("No", {"cierra": False})]},
    {"id": "F7", "agente": REM, "turnos": [("Recuérdame regar mañana a las 9 de la mañana", {}),
                                           ("Salir", {"cierra": True})]},

    # --- R. Recordatorios ---
    {"id": "R1", "agente": REM, "turnos": [
        ("Quiero pedir 5000 kilos de pienso", {"cierra": True}),
    ]},
    {"id": "R2", "agente": REM, "turnos": [
        ("¿Qué tiempo hará mañana?", {"cierra": False, "contiene": ["recordatorio"]}),
    ]},
    {"id": "R3", "agente": REM, "turnos": [
        ("Recuérdame lo del camión", {"cierra": False, "no_estado": ["REM_CONFIRM"],
                                       "alguno": ["dia", "hora", "cuando"]}),
    ]},
    {"id": "R4", "agente": REM, "turnos": [
        ("Recuérdame regar mañana a las 9 de la mañana", {"estado": "REM_CONFIRM"}),
        ("Cancela", {}),
    ]},
    {"id": "R5a", "agente": REM, "turnos": [
        ("Recuérdame cenar mañana a las ocho y media de la noche",
         {"estado": "REM_CONFIRM", "contiene": ["20:30"]}),
    ]},
    {"id": "R5b", "agente": REM, "turnos": [
        ("Recuérdame comer mañana a mediodía", {"estado": "REM_CONFIRM", "contiene": ["12:00"]}),
    ]},
    {"id": "R5c", "agente": REM, "turnos": [
        ("Recuérdame llamar mañana a las 20:30", {"estado": "REM_CONFIRM", "contiene": ["20:30"]}),
    ]},
    {"id": "R6", "agente": REM, "turnos": [
        ("Recuérdame regar mañana a las 9 de la mañana", {"estado": "REM_CONFIRM"}),
        ("Te paso el plomo por whatsapp", {"cierra": False, "check": [recordatorio_igual()]}),
    ]},
]


# ----------------------------------------------------------------------------------------
# Ejecución
# ----------------------------------------------------------------------------------------

def _como_lista(valor):
    if valor is None:
        return []
    return valor if isinstance(valor, (list, tuple)) else [valor]


def comprobar(esperado, datos, parms, previo):
    errores = []
    texto = _plano(f"{datos.get('reply', '')} {datos.get('voice_reply', '')}")
    estado = (parms or {}).get("Estado", "")
    cierra = bool(datos.get("delete_conversation"))

    if "cierra" in esperado and esperado["cierra"] != cierra:
        errores.append("no ha cerrado" if esperado["cierra"] else "ha cerrado la conversación")
    if not cierra:
        permitidos = _como_lista(esperado.get("estado"))
        if permitidos and estado not in permitidos:
            errores.append(f"estado {estado}, se esperaba {'/'.join(permitidos)}")
        if estado in _como_lista(esperado.get("no_estado")):
            errores.append(f"estado {estado} no debería salir")
    for palabra in _como_lista(esperado.get("contiene")):
        if _plano(palabra) not in texto:
            errores.append(f"falta «{palabra}»")
    alguno = _como_lista(esperado.get("alguno"))
    if alguno and not any(_plano(p) in texto for p in alguno):
        errores.append(f"falta alguna de {alguno}")
    for palabra in _como_lista(esperado.get("no_contiene")):
        if _plano(palabra) in texto:
            errores.append(f"sobra «{palabra}»")
    for check in _como_lista(esperado.get("check")):
        error = check(datos, parms, previo) if getattr(check, "usa_previo", False) else check(datos, parms)
        if error:
            errores.append(error)
    return errores


def correr(escenario, cliente):
    """Devuelve (errores, transcripcion)."""
    del ESCRITURAS[:]
    estado = {}
    transcripcion = []
    errores = []
    for numero, (frase, esperado) in enumerate(escenario["turnos"], 1):
        previo = (estado or {}).get("ModelParms")
        respuesta = cliente.post("/agent", json={
            "device_id": DEVICE_ID,
            "agent": escenario["agente"],
            "selected_agent": escenario["agente"],
            "user_text": frase,
            "previous_state": estado,
        })
        datos = respuesta.get_json(silent=True) or {}
        if respuesta.status_code != 200:
            errores.append(f"turno {numero}: HTTP {respuesta.status_code}")
            transcripcion.append((frase, f"(HTTP {respuesta.status_code})", "", []))
            break
        cerrada = bool(datos.get("delete_conversation"))
        parms = (datos.get("agent_state") or {}).get("ModelParms") or {}
        fallos = comprobar(esperado, datos, parms, previo)
        transcripcion.append((frase, datos.get("reply", ""), parms.get("Estado", ""), fallos))
        errores += [f"turno {numero}: {f}" for f in fallos]
        estado = {} if cerrada else (datos.get("agent_state") or estado)
        if cerrada and numero < len(escenario["turnos"]):
            errores.append(f"turno {numero}: ha cerrado antes de acabar el escenario")
            break

    creados = sum(1 for e in ESCRITURAS if e[0] in ("create_pedido", "create_reminder"))
    cancelados = sum(1 for e in ESCRITURAS if e[0] == "cancel_reminder")
    if creados != escenario.get("crea", 0):
        errores.append(f"ha creado {creados}, se esperaba {escenario.get('crea', 0)}")
    if cancelados != escenario.get("cancela", 0):
        errores.append(f"ha cancelado {cancelados}, se esperaba {escenario.get('cancela', 0)}")
    return errores, transcripcion


def _ensenar(transcripcion):
    for frase, respuesta, estado, fallos in transcripcion:
        marca = "  ✗" if fallos else "   "
        print(f"{marca} tú> {frase}")
        print(f"      reloj> {respuesta}  [{estado}]")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--filtro", default="", help="ids o prefijos separados por comas (A, C3, R1)")
    parser.add_argument("--repetir", type=int, default=1)
    parser.add_argument("--ver", action="store_true", help="enseña todos los turnos")
    parser.add_argument("--log", action="store_true", help="enseña también el log de app.py")
    args = parser.parse_args()
    if not args.log:
        logging.getLogger("participant_agent").setLevel(logging.WARNING)

    filtros = [f.strip().upper() for f in args.filtro.split(",") if f.strip()]
    escenarios = [e for e in ESCENARIOS
                  if not filtros or any(e["id"].upper() == f or e["id"].upper().startswith(f)
                                        for f in filtros)]
    if not escenarios:
        print("Ningún escenario con ese filtro.")
        return 1

    cliente = app_module.app.test_client()
    resumen = []
    for escenario in escenarios:
        bien = 0
        ultimo_fallo = None
        for _ in range(args.repetir):
            errores, transcripcion = correr(escenario, cliente)
            if errores:
                ultimo_fallo = (errores, transcripcion)
            else:
                bien += 1
            if args.ver:
                print(f"\n{escenario['id']} ({escenario['agente']}): {'OK' if not errores else 'FALLA'}")
                _ensenar(transcripcion)
        ok = bien == args.repetir
        resumen.append((escenario["id"], ok, bien))
        etiqueta = "OK   " if ok else "FALLA"
        print(f"{etiqueta} {escenario['id']:<4} {bien}/{args.repetir}", flush=True)
        if ultimo_fallo and not args.ver:
            for error in ultimo_fallo[0]:
                print(f"       · {error}")
            _ensenar(ultimo_fallo[1])

    fallan = [i for i, ok, _ in resumen if not ok]
    print(f"\n{len(resumen) - len(fallan)}/{len(resumen)} escenarios OK"
          + (f". Fallan: {', '.join(fallan)}" if fallan else ""))
    return 1 if fallan else 0


if __name__ == "__main__":
    sys.exit(main())
