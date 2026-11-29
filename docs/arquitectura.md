# Arquitectura: lo que sigue haciendo falta (F2-05)

- Fecha: 2026-11-29
- Quién: RecklessCat55 (Héctor)
- Base: la guía local ADR-001 (rama `hector-adr001-arquitectura`, 28/11, nunca subida)
  comparada con `main` en `11bad05` más las PR #57 (F2-01, issue #41) y #59 (F2-02, issue #43).
- **Solo documento.** Nada de refactor hasta que pasen las pruebas por voz (F2-06): movería
  los archivos que se están arreglando. Cada punto P2/P3 es una PR pequeña aparte.

## Cómo está hoy

```text
Reloj -> Brain -> /agent (app.py) -> LLM propone JSON -> Agent.validateResponse decide -> processResponse actúa
  PedidoPienso:  matching.py -> validaciones.py -> opcionales.py -> createPedido   (PedidoPiensoAgent.py, 1650 líneas)
  Recordatorios: fechas.py / consultas.py -> createReminder / cancelReminder      (ReminderAgent.py, 1470 líneas)
  Comunes (en PedidoPienso/, CLAUDE.md no deja otra carpeta): tarjetas.py, historial.py, historial_telegram.py
  Estado entre mensajes: claves extra dentro de ModelParms (Brain guarda agent_state entero)
```

Se mantiene (es lo que hay que saber explicar en la demo):
- **«El LLM propone, el código decide».** Tras #41 ya no queda ningún sitio donde el `PP_CREATE`
  del LLM cree un pedido: solo `_usuario_afirma()` ante el mismo resumen (`PedidoValidado`).
- **Módulos puros con los datos inyectados** (`matching`, `validaciones`, `opcionales`,
  `fechas`, `consultas`): no llaman a Brain y la suite (439 tests) tarda menos de 1 s.
- **Sin almacenamiento propio:** todo el estado va en `agent_state`.

## Lo del ADR-001 que ya está resuelto en `main`

| Punto del ADR-001 | Cómo está hoy |
|---|---|
| Choques en `docs/DECISIONS.md` | Una decisión = un archivo en `docs/decisiones/` |
| Historial fuera de las carpetas de agentes | `PedidoPienso/historial.py` y `historial_telegram.py` (decisión `2026-11-28-historial-dentro-de-pedidopienso.md`) |
| Fusión de tarjetas + R6 de Eric (38 tests rotos) | Fusionado y en verde |
| Regla 9 se fiaba del LLM | F2-01, PR #57 |
| Pedido dividido a medias: «No se ha pedido nada» y trozos repetidos | F2-02, PR #59 |

## Lo que sigue haciendo falta, por prioridad

### P1: antes de la demo (sin riesgo para el reloj)

1. **Esquema de `ModelParms` escrito en el repo.** Hoy solo está en el ADR local. Es el
   contrato entre mensajes y la causa de varios choques (FASE2: «claves extra»).
   - Archivo nuevo: `docs/decisiones/2026-11-29-esquema-modelparms.md` (tabla de abajo).
   - Cualquiera; no toca código.
2. **Orden de los bloques de cada `validateResponse`, escrito como lista al principio** (#48).
   El orden de los `return` tempranos decide quién gana (cambio de agente > salir > consultas >
   «sí» al resumen > pedido a medias > captura) y solo se ve leyendo 200 líneas. Solo
   comentarios, pero en los dos archivos más tocados.
   - `PedidoPiensoAgent.py` (Héctor), `ReminderAgent.py` (Eric). Mejor justo después de F2-06.

### P2: después de las pruebas por voz (una PR cada uno, con sus tests)

3. **Quitar los stubs de `PedidoPiensoAgent.py`** (#61) (`_stub_*`, `_StubMatching`, los
   `try/except ImportError`; unas 80 líneas). `matching.py` y `validaciones.py` llevan días en
   `main`. Ojo: `_stub_resolver` **sí se usa** (elige el lote): renombrarlo, no borrarlo.
   - `PedidoPiensoAgent.py`. Hecho en la rama local del ADR-001 (`f89c54b`): se puede reaprovechar.
4. **Una sola `etapa_actual`** (#62). Hay dos: `validaciones.etapa_actual` (la que aplica la regla 6)
   y `opcionales.etapa_actual` (la de la pista y el mensaje de granja). La de `validaciones`
   lanza `TypeError` si Brain manda `Real` como texto (`"10" > 0`); la de `opcionales` no.
   Que `validaciones` use la de `opcionales`.
   - `validaciones.py` (Samuel).
5. **Una sola pareja de límites de kilos** (#63). `validaciones.KILOS_MIN_PEDIDO/KILOS_MAX_PEDIDO`
   y `opcionales.KILOS_MIN/KILOS_MAX` valen lo mismo (5000/27000) pero están dos veces.
   - `validaciones.py`, `opcionales.py`.
6. **Vocabulario común en `PedidoPienso/lexico.py`** (#64) (normalizar, catalán, palabras de
   recordatorio). Ya diverge:
   - Recordatorios no entiende «cancella» para salir; PedidoPienso sí.
   - PedidoPienso no reconoce «avísamelo» como cosa de Recordatorios; Recordatorios sí.
   - «Sí» se detecta de dos formas: PedidoPienso pide que **toda** la frase sea «sí» y relleno
     (#41); Recordatorios (`RE_SI`) solo mira el principio, así que «sí, ¿y a qué hora
     suena?» cuenta como «sí». Que lo valore Eric con la regla 5 de Recordatorios.
   - Solo se comparte lo que tiene que ser idéntico; el castellano de cada agente no se fusiona
     (hay tests que dependen de la diferencia). `tests/test_adr001.py` de la rama local lo vigila.
   - Los dos agentes: acordarlo entre Eric y Héctor.

### P3: después de la demo

7. **Partir los dos agentes grandes** (#65). Los detectores de intención (`_usuario_afirma`,
   `_usuario_niega`, `_usuario_quiere_salir`, `_pide_resumen`…) son funciones del texto y
   podrían ir a un módulo puro, como `matching.py`. Después, pasar el orden de prioridades del
   punto 2 a una tabla de reglas (la «opción C ligera» del ADR-001).
8. **`PP_EXIT` del LLM.** Se acepta salvo que el usuario diga «no» (`llm_sale`): si el LLM
   propone salir ante «gracias», se cierra. No crea nada, así que es poco grave, pero es el
   último sitio donde el estado del LLM decide solo.
9. **`Recordatorios` importa `tarjetas` e `historial` de `PedidoPienso`.** Se acepta
   (`CLAUDE.md`: helpers solo dentro de las carpetas de los agentes). Que quede escrito.

## Esquema de `ModelParms` (para el punto 1)

Todo lo que va aquí sobrevive entre mensajes. El LLM lo ve, pero `_normalizar_respuesta`
solo se queda con `Pedido` y `Estado` de lo que él devuelve; lo demás se lee del estado previo.

**PedidoPienso**

| Clave | Tipo | Escribe | Para qué |
|---|---|---|---|
| `Pedido` | `[pedido]` | LLM; el código lo normaliza | Lo que se está capturando |
| `Estado` | `PP_*` | código | Estado decidido (no el del LLM) |
| `Validado` | `"Si"/"No"` | código | `"Si"` solo tras `validar_pedido` OK |
| `PedidoValidado` | pedido | código | Copia exacta del resumen enseñado (regla 9). Se conserva mientras haya `PedidosCreados` (#43) |
| `Pendiente` | `{campo, candidatos, granja?}` | código | Pregunta de elegir (granja, pienso, silo, lote) |
| `PedidosCreados` | `[{Clave, PedidoId}]` | código | Trozos ya creados de un pedido dividido; con ellos no se deja cambiar el pedido |
| `CambioAgente` | `{parms, texto, voz}` | código | Se preguntó «¿Lo dejo?»: estado de antes por si dice que no |

**Recordatorios**

| Clave | Tipo | Escribe | Para qué |
|---|---|---|---|
| `Reminder` | `{Fecha, Hora, Texto, Tono, ReminderId}` | LLM; el código lo normaliza | Lo que se está capturando |
| `Estado` | `REM_*` | código | Estado decidido |
| `Validado` | `"Si"/"No"` | código | Datos válidos y en el futuro |
| `PendienteHora` | dict | código | «A las 2»: falta saber si es de mañana o de tarde |
| `PendienteCancelar` | dict | código | Cuál cancelar y su confirmación |
| `PendienteMover` | dict | código | Cuál mover y a cuándo |
| `CambioAgente` | dict | código | Ídem, para ir a PedidoPienso |

## Issues

| Punto | Issue | Cuándo |
|---|---|---|
| 2. Orden de `validateResponse` | #48 | Justo después de las pruebas por voz |
| 3. Quitar stubs | #61 | Tras las pruebas por voz |
| 4. Una sola `etapa_actual` | #62 | Tras las pruebas por voz |
| 5. Límites de kilos | #63 | Tras las pruebas por voz |
| 6. `lexico.py` común | #64 | Tras las pruebas por voz |
| 7. Partir los agentes | #65 | Tras la demo |

Los puntos 1 y 2 (P1) son solo documento o comentarios y no llevan issue; los 8 y 9 son notas.
