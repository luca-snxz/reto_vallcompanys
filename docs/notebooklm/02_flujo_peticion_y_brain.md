# 02 — Qué pasa en cada mensaje: el flujo reloj → Brain → app.py → agente

## 1. Del reloj a nuestro servidor

1. El granjero pulsa **BOOT**, habla y vuelve a pulsar BOOT. El reloj envía el audio a Brain.
2. **Brain** transcribe el audio a texto.
3. Si no hay conversación abierta, Brain **elige el agente** según el primer mensaje
   («quiero pedir pienso» → `PedidoPienso`; «avísame en diez minutos» → `Recordatorios`).
   Mientras la conversación siga abierta, todos los mensajes van **al mismo agente**, aunque
   el usuario hable de otra cosa.
4. Brain hace un `POST` a la URL registrada para el reloj (la de ngrok terminada en `/agent`)
   con un JSON como este:

```json
{
  "device_id": "raton8",
  "selected_agent": "PedidoPienso",
  "user_text": "quiero 6000 kilos de ce ce veintiuno en el silo uno",
  "previous_state": { "...": "agent_state que devolvimos en el mensaje anterior" }
}
```

## 2. Qué hace `app.py` (no lo tocamos)

`app.py` es un servidor **Flask** con tres rutas:

- `GET /health` — comprueba que el servidor está vivo.
- `POST /register` — vuelve a registrar nuestra URL pública en Brain.
- `POST /agent` — la ruta importante: atiende cada mensaje.

Para cada petición a `/agent`:

1. Lee `user_text` y `selected_agent`. Si es `PedidoPienso` o `Recordatorios`, crea el
   agente correspondiente pasándole el `payload` y un diccionario `brain_api` con los helpers
   de Brain. Cualquier otro agente recibe un mensaje de «no implementado».
2. Construye el prompt: pone delante **«Fecha y hora actual: AAAA-MM-DD HH:MM:SS»** (la hora
   del ordenador) y después nuestro prompt (`PedidoPiensoPrompt` o `ReminderPrompt`).
3. Llama a `call_llm_json(...)`, que hace `POST /participant_api/llm` a Brain con el prompt, el
   estado previo y el texto del usuario. Brain llama al LLM y devuelve `llm_json`, un
   diccionario con el JSON que pide nuestro prompt.
4. Guarda ese JSON en el agente (`agent.set_llm_response(...)` → `self.chatGPTResponse`).
5. Llama a `agent.validateResponse()` — **aquí decidimos el estado real**.
6. Llama a `agent.processResponse()` — **aquí se ejecutan los efectos** (crear el pedido o
   el recordatorio, consultar, cerrar la conversación).
7. Devuelve `agent.build_result()` a Brain.

Si algo lanza una excepción no controlada, `/agent` responde HTTP 500 con «Error interno del
agente». Por eso nuestros agentes capturan los fallos de Brain y responden con un mensaje
amable en lugar de romper.

## 3. Lo que devolvemos a Brain

`build_result()` devuelve:

```json
{
  "reply": "Texto corto para la pantalla del reloj",
  "voice_reply": "Texto aún más corto que Brain convierte en voz",
  "delete_conversation": false,
  "agent_state": { "ModelName": "PedidoPienso", "ModelParms": { }, "Message_text": "", "Message_voice": "" }
}
```

- `reply` y `voice_reply` salen de `Message_text` y `Message_voice`, que rellenamos con
  `self.set_message(texto_pantalla, texto_voz)`.
- `agent_state` es el JSON completo del agente. **Brain lo guarda** y nos lo devuelve como
  `previous_state` en el siguiente mensaje. Así es como el agente «recuerda» la conversación:
  no guardamos nada en memoria ni en disco.
- `delete_conversation = true` (lo pone `self.end_conversation()`) hace que Brain **borre la
  conversación**. El siguiente mensaje del usuario vuelve a elegir agente desde cero.

Las conversaciones también caducan solas tras más de dos horas sin actividad.

### Por qué podemos guardar datos extra en `ModelParms`

Como Brain guarda el `agent_state` tal cual, cualquier clave que pongamos dentro de
`ModelParms` sobrevive al siguiente mensaje. Lo usamos para datos auxiliares que el LLM no
debe tocar:

- PedidoPienso: `Pendiente` (qué campo está eligiendo el usuario y entre qué candidatos) y
  `PedidoValidado` (el pedido exacto que se le enseñó en el resumen).
- Recordatorios: `PendienteHora` (la hora a la que falta decir «mañana» o «tarde»).

Se decidió (ver `docs/DECISIONS.md`) que estos datos van en claves nuevas de `ModelParms`,
**nunca dentro de `Pedido`**, para no romper la estructura del JSON que pide la organización.

## 4. Los helpers de Brain (`self.brain_api`)

Los agentes solo hablan con Brain a través de `self.brain_api["nombre"](...)`. Nunca importan
de `app.py` ni hacen peticiones HTTP propias: los helpers ya añaden la URL, el token y el
`device_id`. Si un helper falla, **lanza una excepción**, y entonces nunca anunciamos éxito.

PedidoPienso:

| Helper | Devuelve |
|---|---|
| `get_farms(vigente_only=True)` | `farms`: lista de granjas (`Granja`, `Nombre`, `Localidad`, `TipoGranja`, `Vigente`). |
| `get_farm(granja)` | `farm` de una granja. Si no existe, Brain responde HTTP 404. |
| `get_farm_lots(granja)` | `lots`: lotes (`Lote`, `Estado` true/false, `Cantidad`, `FechaEntrada`). |
| `get_farm_silos(granja)` | `silos`: silos (`Silo` como texto, `Capacidad` en kg). |
| `get_farm_program(granja)` | `program`: `program_type` (MADRES/ENGORDE) y `rows` (filas del programa de alimentación). |
| `get_piensos()` | `piensos`: catálogo (`Pienso`, `Descripcion`, `Etapa`, `Principal`, `Medicado`). |
| `create_pedido(granja, fecha_pedido, lote_granja, lines, metadata, observaciones)` | `pedido` con `pedido_id` y `kilos_totales`. |

Recordatorios:

| Helper | Devuelve |
|---|---|
| `list_reminders(include_closed=False, limit=10)` | `count` y `reminders`. |
| `create_reminder(text, scheduled_at, tone, metadata)` | `reminder` con `reminder_id`. |
| `cancel_reminder(reminder_id)` | `updated` y `reminder`. |

En PedidoPienso hay una **caché por petición** (`_brain(...)`): cada helper con los mismos
argumentos se llama una sola vez por mensaje, aunque varias partes del código necesiten el
mismo dato. No hay caché entre mensajes: siempre se valida con datos frescos.

## 5. Un solo reloj para cuatro personas: `tools/chat.py`

Brain envía los mensajes del reloj a la **última URL registrada** para ese `DEVICE_ID`, y
`python app.py` registra su URL al arrancar (`AUTO_REGISTER_ON_STARTUP = True`). Si dos
personas ejecutaran `app.py`, la segunda «robaría» el reloj a la primera. Por eso:

- **Solo Luca** ejecuta `python app.py` con ngrok (tiene el reloj `raton8`).
- Los demás prueban con **`python tools/chat.py PedidoPienso`** (o `Recordatorios`). Este
  script usa el `app` de Flask en modo prueba (`app.test_client()`), envía el mismo payload que
  Brain a `/agent`, usa el mismo LLM de Brain y guarda el `agent_state` entre mensajes igual
  que Brain, pero **no registra ninguna URL**. Importar `app` no registra nada; solo lo hace
  ejecutar `app.py` directamente.
- Opciones: `--estado` muestra `ModelParms` después de cada mensaje; `--log` muestra el log;
  `reset` empieza una conversación nueva y `q` sale. Si el agente cierra la conversación, el
  script borra el estado igual que haría Brain.

Ojo: `tools/chat.py` usa el Brain real. Si se confirma un pedido o un recordatorio en una
prueba, **se crea de verdad** en la BBDD de la organización.

## 6. Cómo se arranca (solo Luca)

```text
python -m pip install -r requirements.txt
ngrok http 5000                 # terminal 1: copiar la URL https://xxxx.ngrok-free.app
# config.py (solo en local): PUBLIC_ENDPOINT_URL = "https://xxxx.ngrok-free.app/agent"
python app.py                   # terminal 2: arranca Flask y se registra en Brain
```

La URL de ngrok cambia cada vez que se reinicia ngrok; entonces hay que actualizar
`PUBLIC_ENDPOINT_URL` y volver a registrar (reiniciar `app.py` o `POST /register`).
Luca mantiene su `config.py` local con `git update-index --skip-worktree config.py` para que
su URL nunca se suba al repositorio.

## 7. El reloj

Controles básicos: BOOT corto empieza y termina de grabar; PWR corto cancela la grabación,
corta la voz o cierra una alarma; BOOT/PWR largos suben/bajan el volumen. Las alarmas suenan
en bucle hasta cerrarlas. Para cambiar de agente hay que decir «salir» y pedir la nueva tarea
en el siguiente mensaje.

Detalle aprendido al probar: la fuente del reloj **no dibuja las comillas « »** (salen como
«?»). Las tildes, la ñ, ¿ y ¡ sí se ven. Por eso los mensajes usan comillas rectas `"`.
