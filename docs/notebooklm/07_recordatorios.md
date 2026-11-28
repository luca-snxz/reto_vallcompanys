# 07 — Agente Recordatorios

Archivos: `Recordatorios/ReminderAgent.py` (máquina de estados), `Recordatorios/ReminderPrompt.py`
(prompt) y `Recordatorios/fechas.py` (helpers puros de fecha, hora y tono). Responsable: Eric.
Tests: `tests/test_recordatorios.py`.

## 1. El JSON del agente

```json
{
  "ModelName": "Recordatorios",
  "ModelParms": {
    "Estado": "REM_CONFIRM",
    "Validado": "Si",
    "Reminder": { "ReminderId": "", "Texto": "llamar al veterinario",
                  "Fecha": "01-12-2026", "Hora": "09:00", "Tono": "tono1" },
    "PendienteHora": "02:00"
  },
  "Message_text": "\"llamar al veterinario\"\n01/12/2026 a las 09:00, tono1.\n¿Lo creo?",
  "Message_voice": "llamar al veterinario, el 1 de diciembre a las 09:00. ¿Lo creo?"
}
```

- `Fecha` se guarda como `DD-MM-YYYY` y `Hora` como `HH:MM` (24 h).
- A Brain se envía `scheduled_at` como **`YYYY-MM-DD HH:MM`** (regla 2).
- `PendienteHora` es una clave nuestra: la hora a la que falta decir «de la mañana» o «de la
  tarde» (solo existe mientras se pregunta).

## 2. Estados

| Estado | Significado |
|---|---|
| `REM_WAITING_REQUEST` | Saludo o petición poco clara. |
| `REM_CAPTURE` | Faltan datos o algún dato no vale. |
| `REM_CONFIRM` | Datos válidos; se enseña el resumen y se espera el «sí». |
| `REM_CREATE` | Confirmado: se crea en Brain. |
| `REM_INFO_LIST` | Listar recordatorios (opcional, PR #17 pendiente). |
| `REM_CANCEL` | Cancelar por `ReminderId` (opcional, PR #17 pendiente). |
| `REM_EXIT` | Salir: se cierra la conversación. |

## 3. Las 6 reglas obligatorias y dónde se cumplen

| Regla | Cómo se cumple |
|---|---|
| 1. Crear con fecha y hora; texto opcional | `validateReminder` solo exige fecha y hora. Sin texto se crea una «Alarma sin texto» (`text = ""`). |
| 2. Fecha y hora reales | `fechas.parse_fecha` comprueba que la fecha exista (31-02 no vale) y `parse_hora` que la hora sea 00:00–23:59. Se envía `YYYY-MM-DD HH:MM`. |
| 3. Siempre en el futuro | Si `fecha + hora <= ahora` → «El … a las … ya ha pasado. Dime una fecha y hora futuras.» Se **revalida justo antes de crear**, por si pasó la hora mientras el usuario confirmaba. |
| 4. Tono válido | `fechas.normalizar_tono` acepta «tono 2», «Tono2», «2», «dos»; cualquier otra cosa → `tono1`. |
| 5. Resumen y confirmación | Solo se pasa a `REM_CREATE` desde `REM_CONFIRM`, con los mismos datos y un «sí». |
| 6. Salir en cualquier momento | Detección por código y `REM_EXIT` → `end_conversation()`. |

## 4. El prompt: qué le pedimos al LLM

- Partir **siempre** del `Reminder` previo y cambiar solo lo que diga el usuario.
- Fecha en `DD-MM-YYYY` usando la «Fecha y hora actual» que `app.py` pone al principio del
  prompt («mañana», «el viernes», «el 20 de agosto»).
- Hora en `HH:MM` 24 h («9 de la noche» → 21:00, «8 y media» → 08:30). «En 10 minutos» o
  «dentro de 2 horas»: sumar a la hora actual.
- «12 de la noche» / «medianoche» → `Hora = "24:00"` con la fecha del día que nombra. **El
  servidor** suma el día (así «el viernes a las 12 de la noche» = sábado 00:00).
- **No inventar** fecha ni hora. Si es imposible (31 de febrero, 25:00), copiarla tal cual
  para que el servidor la rechace y la pida otra vez.
- `Texto`: solo el contenido («recuérdame llamar al veterinario mañana a las 9» → «llamar al
  veterinario»). Sin texto no falta nada: es una alarma.
- `Validado` siempre «No». El estado es solo una propuesta.

## 5. `validateResponse()` paso a paso

1. **Normalizar**: se construye un `chatGPTResponse` limpio con la estructura oficial. El
   `Reminder` se **fusiona** con el previo (lo que el LLM no traiga se conserva). Los mensajes
   pasan por `texto_para_reloj`, que cambia « » por comillas rectas (el reloj no dibuja « »).
2. **Salir (regla 6)**:
   - El código detecta frases que son solo salir (`RE_SALIR`: «salir», «terminar», «adiós»,
     «cancelar», «nada», «ya está», «volver»…).
   - Si el LLM propone `REM_EXIT` **pero** el usuario solo ha dicho «no» o una duda («claro que
     no», «mejor no»), **no se sale**: un «no» al resumen no es salir. Solo se sale con un «no»
     si además dice una palabra de salir («no, cancélalo», «déjalo, no quiero nada»,
     `RE_SALIR_PALABRA`). En ese caso también se descarta el «Hasta luego» que propuso el LLM.
3. **Listar / cancelar**: si el LLM propone `REM_INFO_LIST` o `REM_CANCEL`, se pasa a
   `processResponse`.
4. **Día sin mes** (`resolver_dia_sin_mes`): «para el 1», «el día 5» → el **código** pone la
   próxima vez que llega ese día (criterio de la organización: mes actual; si ya pasó, la
   siguiente ocurrencia). «el 31» en noviembre → 31 de diciembre. Si ya había fecha y corrige
   solo el día («el 5 de enero» → «no, el 6»), se mantiene ese mes y año (06-01). Un número
   suelto («1») solo cuenta como día si el agente estaba esperando el día. No se deja al LLM
   porque podría elegir otro mes.
5. **Hora ambigua** (`resolver_franja`): si el usuario dice «a las N» con N entre 1 y 11 **sin**
   decir mañana/tarde, el código pregunta «¿A las 2 de la mañana o de la tarde?» y guarda
   `PendienteHora`. Si dice la franja («a las 2 de la tarde»), el código la aplica aunque el
   LLM se equivoque. Cuando responde «de la tarde», se aplica a la hora pendiente; si el
   mensaje es **solo** la franja, se mantiene la fecha anterior (el LLM podría confundir «de la
   mañana» con «mañana» = día siguiente). Las 12 y de 13 a 23 no son ambiguas.
6. **Sin datos** y el LLM dice saludo → `REM_WAITING_REQUEST` («Dime qué recordatorio quieres
   crear»).
7. **Validar** (`validateReminder`): fecha real, hora real, medianoche como fin de día, falta de
   fecha («¿Para qué día?»), de hora («¿A qué hora?») o de ambas, y futuro. Si no vale →
   `REM_CAPTURE` con el motivo.
8. **Confirmación**: si el estado previo era `REM_CONFIRM` y los datos no han cambiado
   (`mismo_reminder`):
   - El usuario duda o niega (`RE_NO` o `RE_DUDA` en cualquier parte: «vale, no, espera», «ok
     mejor no») → **no se crea**: «Vale, no lo creo. ¿Qué quieres cambiar? Di salir para
     terminar.»
   - El usuario afirma (`RE_SI`: «sí», «vale», «confirmo», «adelante»…) o el LLM propone
     `REM_CREATE` → `REM_CREATE`.
9. **Datos nuevos o corregidos** → resumen y `REM_CONFIRM`: «"texto"\n01/12/2026 a las 09:00,
   tono1.\n¿Lo creo?». Si en la frase hay dos horas («a las 17 y a las 20»), se avisa «Creo uno
   cada vez; el otro pídemelo después» para que no se pierda en silencio.

## 6. `processResponse()`

- `REM_EXIT` → `end_conversation()`.
- `REM_CREATE` → `handle_create_state`: revalida (puede haber pasado la hora), llama a
  `create_reminder(text, scheduled_at, tone)`. Si Brain falla o no devuelve `reminder_id`, no
  se anuncia éxito: vuelve a `REM_CONFIRM` con «No he podido crear el recordatorio. ¿Lo intento
  otra vez?». Si va bien, «Recordatorio creado.» con el resumen, se guarda el `ReminderId` y se
  **cierra la conversación**.
- `REM_INFO_LIST` / `REM_CANCEL` → en `main` todavía responden «no implementado»; la PR #17 de
  Eric los implementa (pendiente de fusionar).
- `REM_WAITING_REQUEST`, `REM_CAPTURE`, `REM_CONFIRM` → nunca se crea nada.

## 7. `fechas.py`: helpers puros

Todas las funciones de parseo devuelven `None` si el dato no vale, y se prueban sin red:
`parse_fecha` (acepta DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD, DD-MM-YY y DD-MM sin año),
`parse_hora` (HH:MM, H:MM, HH.MM, 9h30, HH), `es_medianoche_fin_de_dia` («24:00»),
`normalizar_tono`, `horas_dichas` / `varias_horas`, `es_hora_ambigua`, `franja`,
`aplicar_franja`, `dia_sin_mes`, `dia_en_mes`, `proximo_dia`, `a_scheduled_at`.

`ReminderAgent.ahora()` está separado en un método para poder fijar la hora en los tests.

## 8. Ejemplo de conversación

```text
tú> recuérdame llamar al veterinario el día 1 a las 9
reloj> ¿A las 9 de la mañana o de la tarde?
tú> de la mañana
reloj> "llamar al veterinario"
       01/12/2026 a las 09:00, tono1.
       ¿Lo creo?
tú> vale, no, espera
reloj> Vale, no lo creo. ¿Qué quieres cambiar? Di salir para terminar.
tú> mejor con el tono dos
reloj> (resumen nuevo con tono2) ¿Lo creo?
tú> sí
reloj> Recordatorio creado. ...       (y se cierra la conversación)
```
