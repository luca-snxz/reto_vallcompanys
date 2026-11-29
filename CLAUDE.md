# CLAUDE.md: Reto Vall Companys (HackEPS 2026)

Este proyecto lo hacen 4 personas, cada una con su propio Claude en su ordenador.
Todos los Claudes leéis este archivo al empezar. Seguidlo siempre.

Plantilla original: https://github.com/Vallcompanys-IA/reto_vallcompanys
(copiada en este repo; no se sube nada al original).

---

## 1. El reto en 30 segundos

Un granjero habla a un **reloj**. Tenemos que programar los **dos agentes conversacionales**
que le atienden:

- **`PedidoPienso`**: crear o consultar pedidos de pienso para una granja, validando muchas reglas de negocio.
- **`Recordatorios`**: crear alarmas o recordatorios que suenan en el reloj.

El reloj, la transcripción de voz, el texto a voz, el LLM y la BBDD **ya están hechos**
(los gestiona el servidor de la organización, *Brain*). Nosotros solo escribimos la lógica
de los agentes en Python.

Flujo de cada mensaje:

```text
Reloj -> Brain -> ngrok -> nuestro app.py (Flask, /agent) -> Brain -> Reloj
```

En cada petición, `app.py` hace siempre:

1. crea el agente con `previous_state`;
2. llama al LLM con nuestro prompt y guarda su JSON en `agent.chatGPTResponse`;
3. `agent.validateResponse()`;
4. `agent.processResponse()`;
5. devuelve `agent.build_result()`.

**El LLM propone, nuestro código decide.** Nunca te fíes de `Validado = "Si"` ni del
`Estado` que diga el LLM: el código valida contra Brain antes de actuar.

## 2. Mapa de archivos

| Archivo | ¿Se toca? | Qué es |
|---|---|---|
| `PedidoPienso/PedidoPiensoAgent.py` | **SÍ** | Lógica del agente de pienso (`validateResponse`, `validatePedido`, `processResponse`, `createPedido`, `handle_info_state`). |
| `PedidoPienso/PedidoPiensoPrompt.py` | **SÍ** | Prompt del LLM para pienso. |
| `Recordatorios/ReminderAgent.py` | **SÍ** | Lógica del agente de recordatorios (`validateResponse`, `validateReminder`, `processResponse`, `createReminder`, info y cancelación). |
| `Recordatorios/ReminderPrompt.py` | **SÍ** | Prompt del LLM para recordatorios. |
| Nuevos helpers dentro de `PedidoPienso/` o `Recordatorios/` | SÍ | Se permite crear los módulos auxiliares que queramos (matching, fechas, validadores…). |
| `config.py` | Solo `DEVICE_ID` y `PUBLIC_ENDPOINT_URL` (y `LOCAL_PORT` si el 5000 está ocupado) | **No tocar** `BRAIN_BASE_URL`, `BRAIN_TOKEN` ni `AUTO_REGISTER_ON_STARTUP`. |
| `app.py`, `call_LLM.py` | **NO** | Servidor Flask y helpers de Brain, ya resueltos. |
| `watch_chatbot/` | Solo lo que permite la organización (mejora opcional) | Firmware del reloj (ESP32-S3, Arduino). Ver abajo «Firmware: qué se puede tocar». |
| `PedidoPienso/historial.py`, `PedidoPienso/historial_telegram.py` | SÍ | Registro de cada mensaje del reloj en `registros/` (fuera de git) y copia en Telegram. Ver `docs/decisiones/`. |
| `tools/`, `tests/`, `docs/` | SÍ | Nuestro: herramientas de prueba, tests y documentación. El reloj no los usa. |
| `GUIA_*.md`, `*/REGLAS_*.md`, `*/GUIA_*.md` | NO (son de la organización) | Documentación oficial. **Fuente de verdad** ante cualquier duda. |

La guía de participantes dice: «El trabajo del reto debe hacerse dentro de las carpetas de
cada agente y sus prompts». Por eso todo lo que usan los agentes al atender al reloj va
dentro de `PedidoPienso/` o `Recordatorios/` (lo común a los dos, como `tarjetas.py` o el
historial, en `PedidoPienso/`).

### Firmware: qué se puede tocar (regla de la organización, no se negocia)

Copiado de `watch_chatbot/GUIA_PERSONALIZACION_RELOJ.md`:

- **Sí:** `watch_ui.cpp` (colores, tipografías, tamaños, márgenes, bocadillos, pantallas,
  iconos) y las constantes visuales `CHAT_*` de `watch_app.cpp`.
- **No, archivos enteros:** `pin_config.h`, `watch_audio.cpp`, `watch_network.cpp`,
  `watch_hardware.cpp`, `watch_runtime.cpp`, `es7210.c/.h`, `es8311.c/.h`, `es8311_reg.h`.
- **No, constantes de `watch_app.cpp`:** `DEFAULT_WIFI_SSID`, `DEFAULT_WIFI_PASS`, `SERVER_URL`,
  `FIRMWARE_TAG`, `SPAIN_TZ`, `REMINDER_*`, `RECORD_BUTTON_PIN`, `TOUCH_*`, `DISPLAY_*`,
  `AUDIO_*`, `RECORDING_FILE_PATH`, `RESPONSE_AUDIO_FILE_PATH`, las rutas WAV y `/sounds/`.
  Tampoco la lectura de PWR por el AXP2101: por eso `watch_power_button.cpp` no se toca.
- En `DEVICE_ID`, `DEFAULT_WIFI_SSID` y `DEFAULT_WIFI_PASS` solo se cambia la `X` por el 8,
  y **solo en la copia que se carga en el reloj**: en el repo se quedan con la `X`.
  `python -X utf8 tools/flashear_reloj.py` lo hace solo: copia `watch_chatbot/` a una carpeta
  temporal, cambia la `X` allí, compila y carga por USB (`--solo-compilar` para probar).
- Después de cualquier cambio, el reloj tiene que seguir grabando y enviando audio, mostrando
  y reproduciendo respuestas, consultando recordatorios y cerrando alarmas con PWR.

**El táctil:** la lectura del dedo y los gestos están en `watch_hardware.cpp`, con sus
constantes `TOUCH_*`, y eso **no se puede tocar**. Sí se puede cambiar desde `watch_ui.cpp` lo
que pasa en pantalla cuando llega el gesto: así se hizo el scroll que sigue al dedo con inercia
(`scrollChatBy`). Si una mejora solo sale tocando un archivo prohibido, no se hace.

## 3. Contrato de cada agente

- Datos de entrada en el agente: `self.userMessageText`, `self.prevState`, `self.chatGPTResponse` (JSON del LLM).
- Respuesta: `self.set_message(texto_pantalla, texto_voz)`. Voz **breve** (pantalla de reloj).
- Cerrar la conversación: `self.end_conversation()` → Brain la borra. Obligatorio al salir («salir», «cancelar», «terminar»).
- Acceso a Brain **solo** con `self.brain_api["nombre"](...)`. Nunca importar de `app.py` ni hacer HTTP propio. Si un helper lanza una excepción, **no** anunciar éxito.
- Mantener siempre `ModelName` y la estructura del JSON (ver los prompts).

### Helpers de Brain disponibles

PedidoPienso: `get_farms(vigente_only=True)`, `get_farm(granja)`, `get_farm_lots(granja)`,
`get_farm_silos(granja)`, `get_farm_program(granja)`, `get_piensos()`,
`create_pedido(granja, fecha_pedido, lote_granja, lines, metadata=None, observaciones="")`.

Recordatorios: `list_reminders(include_closed=False, limit=10)`,
`create_reminder(text, scheduled_at, tone="tono1", metadata=None)`, `cancel_reminder(reminder_id)`.

Campos y tipos exactos: `PedidoPienso/GUIA_PEDIDO_PIENSO.md` y `Recordatorios/GUIA_RECORDATORIOS.md`.

### Estados

- PedidoPienso: `PP_WAITING_REQUEST`, `PP_CAPTURE`, `PP_CONFIRM`, `PP_CREATE`, `PP_INFO_FARMS|SILOS|PROGRAM|PEDIDO|PIENSOS`, `PP_EXIT`.
- Recordatorios: `REM_WAITING_REQUEST`, `REM_CAPTURE`, `REM_CONFIRM`, `REM_CREATE`, `REM_INFO_LIST`, `REM_CANCEL`, `REM_EXIT`.
- Regla común: un dato erróneo o incompleto → seguir en `*_CAPTURE` y pedir la corrección (nunca cerrar ni crear).
  Solo pasar a `*_CONFIRM` con datos válidos; solo a `*_CREATE` si el usuario confirma ese resumen.
  Si corrige algo → revalidar y volver a confirmar.

## 4. Reglas obligatorias (resumen; detalle en los `REGLAS_*.md`)

### PedidoPienso (10 reglas)
1. Una sola granja por pedido.
2. Varios piensos por pedido y un pienso repartido en varios silos.
3. La granja existe y está vigente.
4. Lote activo: ninguno → rechazar; varios → que el usuario elija.
5. Silos: existen, son de esa granja, sin superar la capacidad (sumando todas las líneas al mismo silo).
6. Programa según circuito:
   - `MADRES`: el pienso tiene que ser el que el programa asigna a ese silo. Sin etapas.
   - `ENGORDE`: etapa actual = la más alta con `Real > 0` (si todas son 0 → etapa 1).
     Mínimo para pasar de etapa = `Prevista * (1 - DesvioInf/100)`; máximo = `Prevista * (1 + Desvio/100)`.
     Se aplica a `Real + kilos del pedido en esa etapa`. En la última etapa no se permite pienso `Medicado`.
   - Catálogo: `Etapa` con valor → pienso de ENGORDE; `null` → de MADRES. No se mezclan.
7. Matching por voz → códigos oficiales (`"granja 9"` → `0009`, `"silo dos"` → `2`). Si hay varios candidatos o ninguno fiable → preguntar. Nunca elegir por el usuario.
8. Total del pedido entre 5000 y 27000 kg (ambos incluidos); cada línea > 0.
9. Confirmación del resumen antes de crear.
10. Salir en cualquier momento → `end_conversation()`.

Opcionales (desempate): consultas informativas, dividir pedidos > 27000 kg, mensajes naturales,
piensos secundarios por etapa, mensaje informativo de la granja, cálculo de la fecha de entrega
(corte a las 13:00, días laborables, formato `YYYYMMDD`).

### Recordatorios (6 reglas)
1. Crear con fecha y hora; el texto es opcional (alarma sin texto).
2. Fecha y hora reales y válidas; enviar `scheduled_at` como `YYYY-MM-DD HH:MM`.
3. Siempre en el futuro.
4. Tono `tono1|tono2|tono3`; si falta o no es válido → `tono1`.
5. Resumen y confirmación antes de crear.
6. Salir en cualquier momento → `end_conversation()`.

Opcionales: listar, cancelar por `ReminderId`, lenguaje natural («mañana a las 9», «en 10 minutos»).

### Prioridad de puntuación
Primero **todas** las reglas obligatorias de los dos agentes. Después, mejoras de agentes
y/o interfaz del reloj (solo cuentan como desempate). En la demo hay que **saber explicar**
qué hace el código y por qué.

## 5. Cómo arrancarlo

Requisitos: Python 3.11 o 3.12. Las instrucciones oficiales (Windows) están en `GUIA_PARTICIPANTES.md`, sección «Ngrok».

```bash
python -m pip install -r requirements.txt
.\ngrok.exe config add-authtoken TU_TOKEN   # solo la primera vez en cada PC
python -X utf8 tools/servidor.py            # comprueba el PC, abre ngrok, pone la URL en config.py y arranca app.py
```

`tools/servidor.py` hace lo mismo que los pasos a mano de la guía (`.\ngrok.exe http 5000`,
copiar la URL en `PUBLIC_ENDPOINT_URL` con `/agent`, `python app.py`) sin tocar `app.py`, y
además marca `config.py` con `git update-index --skip-worktree` para que la URL no se suba.
`--comprobar` solo revisa el PC (Python, Flask, puerto, ngrok y su token). Ctrl+C para todo.
Si Brain está caído, lo dice y reintenta el registro hasta que vuelva. Dominio fijo de ngrok
(`NGROK_DOMAIN` en `.env`), qué significa cada aviso y cómo mover el servidor de PC:
**`docs/SERVIDOR.md`**.

**Ojo con el trabajo en equipo:** hay **un solo reloj** (`raton8`), y Brain envía sus
mensajes a la **última** URL registrada. **Solo el PC principal** ejecuta `python app.py` con
ngrok: es el que tiene `tools/servidor.py` abierto. Quién es ahora: «Quién está en qué» de
`docs/tareas/FASE2.md`.
Los demás **nunca** ejecutan `python app.py` (al arrancar se registra y le roba el reloj):
para probar usan `python tools/chat.py PedidoPienso` (o `Recordatorios`), que llama al
mismo `/agent` y al mismo LLM sin registrar nada.

**Nunca subas** a GitHub tu URL de ngrok ni tu token de ngrok. `config.py` del repo
se queda con los valores de plantilla salvo `DEVICE_ID = "raton8"`.

### Probar

```powershell
python -X utf8 -m unittest discover tests        # tests, sin red (Brain falso)
python -X utf8 tools/escenarios.py               # banco contra el LLM real; nunca escribe en Brain
python tools/chat.py PedidoPienso                # probar a mano (o Recordatorios), sin registrar nada
python -X utf8 tools/conversaciones.py --raras   # qué pasó en el reloj (registro local de app.py)
```

Las pruebas por voz con el reloj están en `docs/PRUEBAS_RELOJ.md`. Qué significa cada dato de
Brain (tipos, etapas, códigos de pienso, silos) y qué admite cada granja: `docs/base_de_datos.html`.
Para entender el proyecto entero (reglas con su código, opcionales, extras, preguntas del jurado):
`docs/guia_equipo.html`. Si cambias un comportamiento que sale allí, actualízala en la misma PR.

## 6. Entrega

La organización pide entregar la **URL de un repositorio público** (un fork de la plantilla).
**Decidido:** al final se crea un fork público de la plantilla, se sube allí todo el trabajo
de `main` y se entrega esa URL. Antes de subir, comprobar que `config.py` no lleva URL ni
token de ngrok. Detalle en `docs/DECISIONS.md`. El fork **no** lleva los checkpoints de
Entire: antes de subir, `entire configure --local --skip-push-sessions` (`docs/ENTIRE.md`).

---

## 7. Trabajo en equipo (para todos los Claudes)

### Equipo
| Persona | GitHub | Rama personal | Conoce mejor | Memoria |
|---|---|---|---|---|
| Luca | luca-snxz | `luca` | PedidoPienso (prompt, estados, crear pedido), servidor del reloj, firmware | `docs/log/luca-snxz.md` |
| Eric | epl1185 | `eric` | Recordatorios | `docs/log/epl1185.md` |
| Héctor | RecklessCat55 | `hector` | Matching (`matching.py`), opcionales de pienso, tarjetas del reloj | `docs/log/RecklessCat55.md` |
| Samuel | Samuraky | `samuel` | Reglas de negocio de pienso (`validaciones.py`) | `docs/log/Samuraky.md` |

«Conoce mejor» sirve para saber a quién preguntar. **No limita qué puede tocar cada uno**:
cualquiera puede cambiar cualquier archivo nuestro (los dos agentes, sus helpers, tests,
`tools/`, `docs/` y la parte permitida del firmware) si su tarea lo pide. Los límites que
quedan son los de la sección «Lo que no se puede saltar» de abajo.

Qué está haciendo cada uno ahora: `docs/tareas/FASE2.md`.

### Quién eres
Al empezar, la persona te dirá quién es (Luca, Eric, Héctor o Samuel). Si no lo dice,
pregúntaselo antes de tocar nada. A partir de ahí trabajas en **su rama personal**
(tabla de arriba) y escribes en **su** archivo de memoria.

### Al empezar cada sesión
1. `git fetch origin`, cámbiate a la rama personal (`git checkout <rama>`) y ponla al día con `main` (`git merge origin/main`).
   Si al abrir la sesión sale «Entire CLI is enabled but not installed», instala Entire en ese
   PC siguiendo `docs/ENTIRE.md` (guarda las sesiones de Claude junto a los commits).
2. Lee `docs/log/<tu-usuario>.md` (tu memoria), `docs/tareas/COMUN.md`, `docs/tareas/FASE2.md`
   y lo nuevo de `docs/decisiones/` (lo antiguo está en `docs/DECISIONS.md`).
3. Haz lo que te pida la persona. Si va a cambiar archivos que según `FASE2.md` está cambiando
   otro ahora mismo, avísale antes para no pisaros (no es una prohibición: es para no chocar).

### Mientras trabajas
- **Nunca** hagas commit ni push directamente a `main`.
- Trabaja en tu rama personal. Si quieres separar una tarea grande, crea una subrama desde la tuya: `<rama>-<descripcion-corta>` (ej. `samuel-matching-granja`; no uses `/`, git no permite `samuel` y `samuel/...` a la vez).
- Para llevar tu trabajo a `main`: push de tu rama y PR hacia `main`. Haz PR a menudo para que los demás tengan tus cambios.
- Si cambias algo que usan otros (estructura del JSON, estados, claves extra de `ModelParms`,
  tarjetas, `config.py`, `requirements.txt`, firmware), crea un archivo en `docs/decisiones/`
  en la misma PR y dilo en la descripción.
- **No inventes reglas.** Si una regla no está clara, consulta los `REGLAS_*.md` y las guías; si sigue sin estar clara, anótalo como duda en `docs/PLAN.md` para preguntar a la organización.
- Commits pequeños y frecuentes; PR pequeña en cuanto algo funcione.
- Si añades una dependencia, añádela a `requirements.txt` y avisa (todos tienen que reinstalar).
- Antes de la PR: `python -X utf8 -m unittest discover tests` en verde. Si has tocado cómo se
  entienden las frases, pasa también `python -X utf8 tools/escenarios.py`.

### Lo que no se puede saltar (aunque lo pida alguien del equipo)
Son reglas de la organización o cosas que rompen el proyecto si se saltan:
- `app.py` y `call_LLM.py` no se tocan, ni `BRAIN_BASE_URL`, `BRAIN_TOKEN` ni
  `AUTO_REGISTER_ON_STARTUP` de `config.py`. Las guías y reglas de la organización tampoco.
- El firmware, solo lo que dice «Firmware: qué se puede tocar» (sección 2).
- Acceso a Brain solo con `self.brain_api[...]`; nada de HTTP propio ni de importar de `app.py`.
- Mantener `ModelName` y la estructura del JSON de cada agente.
- **Solo el PC principal ejecuta `python app.py`** (con `tools/servidor.py`; un solo reloj: quien
  lo arranca se queda con él). Para cambiar de PC principal, el anterior para su servidor primero
  (`docs/SERVIDOR.md`).
  Los demás prueban con `tools/chat.py` y `tools/escenarios.py`.
- Nunca a GitHub: `.env`, la URL o el token de ngrok, `registros/`, claves. Entire sube la
  conversación con Claude al repo (privado): no pegues tokens ni contraseñas en el chat.
- El LLM propone y el código decide: nada se crea ni se cancela sin un «sí» al resumen.

### Al terminar cada sesión (obligatorio)
Añade una entrada al **principio** de `docs/log/<tu-usuario>.md`: fecha, qué hiciste,
qué queda pendiente y los problemas encontrados. Haz commit y push.
Escribe en tu propio archivo de log: así nunca hay conflictos entre Claudes.
