# Esquema de `ModelParms`: qué guarda cada agente entre mensajes

- Fecha: 2026-11-29
- Quién: luca-snxz (Luca, vía Claude), a partir de la propuesta de Héctor (`docs/arquitectura.md`,
  punto 1 de P1, F2-05)
- Sustituye a: nada. Recoge en un solo sitio las claves extra que estaban repartidas por
  `docs/DECISIONS.md` y `docs/decisiones/`.

## Decisión

Brain guarda el `agent_state` entero y nos lo devuelve en el mensaje siguiente como
`previous_state`. Todo lo que haya en `ModelParms` sobrevive entre mensajes. El LLM lo ve,
pero **no manda en él**:

- PedidoPienso: de lo que devuelve el LLM, `_normalizar_respuesta` solo se queda con `Pedido` y
  `Estado` (y `Validado` empieza siempre en `"No"`). El resto lo pone el código, leyendo del
  estado previo.
- Recordatorios: del LLM, `Reminder` y `Estado`; las demás claves también las escribe y las lee
  solo el código.

Una clave nueva se apunta aquí en la misma PR que la añade (CLAUDE.md § 7).

### PedidoPienso

| Clave | Tipo | La escribe | Para qué |
|---|---|---|---|
| `Pedido` | lista de pedidos (el JSON del prompt) | el LLM; el código la normaliza y la vacía tras crear | Lo que se está capturando |
| `Estado` | `PP_*` | el código | Estado decidido (nunca el del LLM tal cual) |
| `Validado` | `"Si"` / `"No"` | el código | `"Si"` solo si `validar_pedido` ha dado OK |
| `PedidoValidado` | un pedido | el código | Copia exacta del resumen enseñado: es lo único que crea un «sí» (regla 9). Se conserva mientras haya `PedidosCreados` (#43) |
| `Pendiente` | `{campo, candidatos, granja?}` | el código | Pregunta de elegir (granja, pienso, silo, lote): el usuario contesta con una de las opciones |
| `PedidosCreados` | `[{Clave, PedidoId}]` | el código | Trozos ya creados de un pedido dividido a medias; con ellos no se deja cambiar el pedido |
| `CambioAgente` | `{parms, texto, voz}` | el código | Se preguntó «¿Lo dejo?» al pedir un recordatorio: el estado de antes, por si dice que no |
| `UltimoCreado` | `{Ids, Clave}` | el código | Lo último creado en esta conversación: avisa si el resumen nuevo es igual y lo dice al salir (`2026-11-29-no-cerrar-tras-crear.md`) |

### Recordatorios

| Clave | Tipo | La escribe | Para qué |
|---|---|---|---|
| `Reminder` | `{Fecha, Hora, Texto, Tono, ReminderId}` | el LLM; el código lo normaliza (día y hora los vuelve a leer de la frase) | Lo que se está capturando |
| `Estado` | `REM_*` | el código | Estado decidido |
| `Validado` | `"Si"` / `"No"` | el código | Fecha y hora reales y en el futuro |
| `PendienteHora` | dict | el código | «A las 2»: falta saber si es de mañana o de tarde |
| `PendienteCancelar` | dict | el código | Cuál se va a cancelar; solo un «sí» a ese número lo cancela |
| `PendienteMover` | dict | el código | Cuál se mueve y a cuándo: se crea el nuevo y, si sale bien, se cancela el viejo |
| `CambioAgente` | dict | el código | Igual que en pienso, al pedir pienso desde Recordatorios |
| `UltimoCreado` | el `Reminder` creado, con `ReminderId` | el código | Igual que en pienso |

## Por qué

- Es el contrato entre un mensaje y el siguiente, y la causa de varios choques entre ramas
  (FASE2, «Puntos donde se choca»). Hasta ahora solo estaba entero en el ADR local de Héctor.
- En la demo se puede explicar con esta tabla por qué el LLM no puede saltarse una regla: lo que
  decide (`Estado`, `Validado`, `PedidoValidado`, los `Pendiente*`) no lo escribe él.

## Qué cambia para los demás

Nada en el código. `ModelName` y la estructura del JSON de los prompts no cambian.
