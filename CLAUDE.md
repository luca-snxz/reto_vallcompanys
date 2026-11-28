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
| `watch_chatbot/` | Solo para la mejora opcional | Firmware del reloj (ESP32-S3, Arduino). Solo se toca `watch_ui.cpp` y las constantes `CHAT_*` de `watch_app.cpp`. Ver `watch_chatbot/GUIA_PERSONALIZACION_RELOJ.md`. |
| `GUIA_*.md`, `*/REGLAS_*.md`, `*/GUIA_*.md` | NO (son de la organización) | Documentación oficial. **Fuente de verdad** ante cualquier duda. |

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
.\ngrok.exe config add-authtoken TU_TOKEN   # solo la primera vez
.\ngrok.exe http 5000                       # terminal 1 → copiar la URL
# en config.py: DEVICE_ID = "ratonN" y PUBLIC_ENDPOINT_URL = "https://xxx.ngrok-free.app/agent"
python app.py                               # terminal 2 (se registra solo en Brain)
```

**Ojo con el trabajo en equipo:** hay **un solo reloj** (`raton8`), y Brain envía sus
mensajes a la **última** URL registrada. **Solo Luca** ejecuta `python app.py` con ngrok.
Los demás **nunca** ejecutan `python app.py` (al arrancar se registra y le roba el reloj):
para probar usan `python tools/chat.py PedidoPienso` (o `Recordatorios`), que llama al
mismo `/agent` y al mismo LLM sin registrar nada.

**Nunca subas** a GitHub tu URL de ngrok ni tu token de ngrok. `config.py` del repo
debe quedarse con los valores de plantilla salvo `DEVICE_ID` (cuando se acuerde).

## 6. Entrega

La organización pide entregar la **URL de un repositorio público** (un fork de la plantilla).
**Decidido:** al final se crea un fork público de la plantilla, se sube allí todo el trabajo
de `main` y se entrega esa URL. Antes de subir, comprobar que `config.py` no lleva URL ni
token de ngrok. Detalle en `docs/DECISIONS.md`.

---

## 7. Reglas de trabajo en equipo (para todos los Claudes)

### Equipo
| Persona | GitHub | Rama personal | Área asignada | Memoria |
|---|---|---|---|---|
| Luca | luca-snxz | `luca` | PedidoPienso: prompt, estados, crear pedido + servidor del reloj | `docs/log/luca-snxz.md` |
| Eric | epl1185 | `eric` | Agente Recordatorios completo | `docs/log/epl1185.md` |
| Héctor | RecklessCat55 | `hector` | Datos de Brain + matching (`matching.py`), después opcionales de pienso | `docs/log/RecklessCat55.md` |
| Samuel | Samuraky | `samuel` | PedidoPienso: reglas de negocio (`validaciones.py`) | `docs/log/Samuraky.md` |

Reparto decidido el 2026-11-28 (por agentes). La tarea detallada de cada uno está en
`docs/tareas/<usuario-github>.md` y lo común en `docs/tareas/COMUN.md`.

### Quién eres
Al empezar, la persona te dirá quién es (Luca, Eric, Héctor o Samuel). Si no lo dice,
pregúntaselo antes de tocar nada. A partir de ahí trabajas en **su rama personal**
(tabla de arriba) y escribes solo en **su** archivo de memoria.

### Al empezar cada sesión
1. `git fetch origin`, cámbiate a la rama personal (`git checkout <rama>`) y ponla al día con `main` (`git merge origin/main`).
2. Lee `docs/log/<tu-usuario>.md` (tu memoria), `docs/tareas/COMUN.md`, `docs/tareas/<tu-usuario>.md` (tu tarea) y `docs/DECISIONS.md`.
3. Trabaja solo en la tarea o issue asignada a tu persona.

### Mientras trabajas
- **Nunca** hagas commit ni push directamente a `main`.
- Trabaja en tu rama personal. Si quieres separar una tarea grande, crea una subrama desde la tuya: `<rama>-<descripcion-corta>` (ej. `samuel-matching-granja`; no uses `/`, git no permite `samuel` y `samuel/...` a la vez).
- Para llevar tu trabajo a `main`: push de tu rama y PR hacia `main`. Haz PR a menudo para que los demás tengan tus cambios.
- Toca solo los archivos de tu área. Si necesitas cambiar algo compartido (estructura del JSON,
  estados, `config.py`, `requirements.txt`, helpers comunes), anótalo en `docs/DECISIONS.md`
  en la misma PR y avísalo en la descripción.
- **No inventes reglas.** Si una regla no está clara, consulta los `REGLAS_*.md` y las guías; si sigue sin estar clara, anótalo como duda en `docs/PLAN.md` para preguntar a la organización.
- Commits pequeños y frecuentes; PR pequeña en cuanto algo funcione.
- Si añades una dependencia, añádela a `requirements.txt` y avisa (todos tienen que reinstalar).

### Al terminar cada sesión (obligatorio)
Añade una entrada al **principio** de `docs/log/<tu-usuario>.md`: fecha, qué hiciste,
qué queda pendiente y los problemas encontrados. Haz commit y push.
Solo escribes en TU archivo de log: así nunca hay conflictos entre Claudes.
