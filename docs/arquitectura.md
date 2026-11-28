# Arquitectura de los agentes: qué hay y qué sigue haciendo falta (F2-05)

- **Estado:** propuesto. Solo documento: **no se cambia código hasta que acaben las pruebas por
  voz** (F2-06), porque movería los archivos que se están arreglando (#41, #42, #43).
- **Fecha:** 2026-11-29
- **Quién:** RecklessCat55 (Héctor)
- **Sustituye a:** `docs/adr/ADR-001-arquitectura-agentes.md` de la rama local
  `hector-adr001-arquitectura` (nunca se subió). Lo que sigue valiendo de ese ADR está aquí.
- **Deciden:** los cuatro. Las propuestas tocan `PedidoPiensoAgent.py` (Héctor ahora, Luca antes),
  `ReminderAgent.py` (Eric) y `validaciones.py` (Samuel).

## 1. Cómo está hoy (`main` en `11bad05`, 427 tests en verde en menos de 1 s)

```text
Reloj -> Brain -> app.py (/agent) -> LLM: extrae el texto tal cual, propone estado
                                   -> Agent.validateResponse: decide el estado de verdad
   PedidoPienso: matching.py -> validaciones.py -> opcionales.py -> createPedido
   Recordatorios: fechas.py / consultas.py -> createReminder / cancel_reminder
   Los dos:      tarjetas.py ([INFO] [ELIGE] [CONFIRMA] [OK] [ERROR])
                 historial.py -> registros/ y historial_telegram.py (hilo aparte)
Estado entre mensajes: claves extra dentro de ModelParms (Brain guarda agent_state entero)
```

| Archivo | Líneas | Qué hace |
|---|---|---|
| `PedidoPienso/PedidoPiensoAgent.py` | 1560 | Flujo de pienso: estados, confirmación, pedidos divididos, consultas |
| `Recordatorios/ReminderAgent.py` | 1468 | Flujo de recordatorios: crear, listar, cancelar, mover |
| `Recordatorios/fechas.py` | 665 | Lenguaje natural de fechas y horas |
| `PedidoPienso/matching.py` | 433 | Voz → código oficial (granja, pienso, silo) |
| `PedidoPienso/historial_telegram.py` | 435 | Copia del historial en Telegram |
| `PedidoPienso/validaciones.py` | 370 | Reglas 3–6 y 8 |
| `PedidoPienso/opcionales.py` | 277 | Fecha de entrega, etapas, división, listados |
| `Recordatorios/consultas.py` | 267 | Listar y buscar recordatorios |

### Lo que está bien y se mantiene

- **«El LLM propone, el código decide» es real.** `validateResponse` sobreescribe el estado que
  propone el LLM. Regla 9: se guarda `PedidoValidado` y un «sí» crea exactamente lo enseñado
  (comparado con `_canon`). La excepción que queda es el bug #41 (sección 3).
- **Módulos puros con datos inyectados** (`matching`, `validaciones`, `opcionales`, `fechas`,
  `consultas`): no llaman a Brain. Por eso los tests no necesitan red.
- **Estado solo en el `agent_state` de Brain**, sin almacenamiento nuestro. `PedidosCreados`
  evita crear dos veces los trozos de un pedido dividido.
- **Caché por petición** de los helpers de Brain (`PedidoPiensoAgent._brain`).
- **El historial nunca tumba al agente**: `historial.registrar` va en `try/except` y Telegram
  va en un hilo con cola.
- **Recordatorios importa `tarjetas` e `historial` de `PedidoPienso/`.** Se acepta: la guía
  pide que todo vaya dentro de las carpetas de los agentes y no hay una tercera carpeta común
  (decisión `docs/decisiones/2026-11-28-historial-dentro-de-pedidopienso.md`).

### Qué ha cambiado desde el ADR-001 (28/11)

- `historial.py` e `historial_telegram.py` están ahora en `PedidoPienso/`.
- Las decisiones van una por archivo en `docs/decisiones/`.
- Los dos agentes han crecido (unas 1400 líneas → 1560 y 1468).
- La rama `hector-adr001-arquitectura` **ya no se puede fusionar tal cual**: choca con `main` en
  `PedidoPiensoAgent.py` y `ReminderAgent.py`, justo los dos archivos que se están arreglando.
  Ninguno de sus cambios ha llegado a `main` (comprobado: los stubs, las dos `etapa_actual` y los
  dos vocabularios en catalán siguen ahí).

## 2. Lo que sigue haciendo falta

| Prio | Qué | Archivos | Cuándo | Issue |
|---|---|---|---|---|
| **P0** | Un «sí» solo vale si lo dice el usuario y para lo que se le preguntó | `PedidoPiensoAgent.py`, `ReminderAgent.py` | Ya (F2-01, F2-03) | #41, #42 |
| **P0** | Avisar de lo ya creado al salir de un pedido dividido a medias | `PedidoPiensoAgent.py` | Ya (F2-02) | #43 |
| P1 | Esquema de `ModelParms` escrito (sección 4) | este documento | **Ya** (solo documento) | — |
| P1 | Quitar los stubs de `PedidoPiensoAgent.py` | `PedidoPiensoAgent.py` | Tras las pruebas por voz | #46 |
| P1 | Una regla, un sitio: etapa, kilos, normalizar, catalán | `validaciones.py`, `opcionales.py`, los dos agentes, `lexico.py` nuevo | Tras las pruebas por voz | #47 |
| P1 | Orden de prioridades escrito al principio de cada `validateResponse` | los dos agentes | Tras las pruebas por voz | #48 |
| P2 | Partir los dos agentes grandes | los dos agentes, módulos nuevos | Después de la demo | #49 |

Los P0 no son arquitectura: son reglas obligatorias y ya tienen ficha. Están aquí porque comparten
causa (sección 3) y la forma de arreglarlos debería ser la misma en los dos agentes.

### ¿Es cosa nuestra o un límite de la plantilla de Vall Companys?

Comprobado contra la plantilla original (commit `903a639`, copia sin cambios de
`Vallcompanys-IA/reto_vallcompanys@0411a53`):

- La plantilla traía los dos agentes como **esqueletos** (139 y 136 líneas): `validateResponse`,
  `processResponse`, `validatePedido` y `createPedido` eran `raise NotImplementedError`. Toda la
  lógica que se critica aquí la hemos escrito nosotros.
- `app.py`, `call_LLM.py`, las guías y los `REGLAS_*.md` **no se han tocado** desde la plantilla
  (`git diff 903a639 HEAD` sobre ellos sale vacío). Ninguno de los arreglos pide tocarlos.

| Punto | ¿De quién? | Por qué |
|---|---|---|
| #41 crear sin «sí» | **Nuestro** | La línea es nuestra (`0081703`). La organización avisa de que el LLM puede equivocarse: «El backend decide si un pedido puede crearse realmente» (prompt de la plantilla) y «solo a `PP_CREATE` cuando el usuario confirme ese resumen» (`GUIA_PEDIDO_PIENSO.md`). Que el LLM diga `PP_CREATE` sin motivo es lo esperado; fiarse de él es fallo nuestro. |
| #42 cancelar otro id | **Nuestro** | Cancelar es un opcional que implementamos nosotros sobre `cancel_reminder(reminder_id)`. El helper hace lo que se le pide. |
| #43 salir de un dividido a medias | **Nuestro, sobre un límite de Brain** | Brain crea un pedido por llamada y no tiene transacción: si falla el segundo trozo, el primero ya existe y no se puede deshacer (no hay helper para anular pedidos). Eso no lo podemos cambiar. Lo que sí es nuestro es decirle la verdad al granjero (la guía: no anunciar éxito sin respuesta de éxito, y tampoco decir «no se ha pedido nada» si algo se creó). |
| #46 stubs | **Nuestro** | Los pusimos al empezar para trabajar en paralelo (`0081703`); la plantilla no los traía. |
| #47 duplicados | **Nuestro** | Cada copia es de una rama nuestra (`etapa_actual`: `fe43335` y `2b8af12`). |
| #48 orden de `validateResponse` | **Nuestro** | La plantilla solo define el ciclo de `app.py` (validar → procesar → responder); el orden de dentro es nuestro. |
| #49 agentes grandes | **Nuestro** | 139 → 1560 líneas y 136 → 1468, todo código nuestro. |
| `CambioAgente` y «¿Lo dejo?» | **Límite de la organización** (lo rodeamos) | `GUIA_PARTICIPANTES.md`, «Conversación y cambio de agente»: Brain elige agente solo con el primer mensaje y no cambia solo. Por eso cada agente detecta lo del otro y cierra la conversación. No es un fallo que arreglar. |
| Recordatorios importa de `PedidoPienso/` | **Límite de la organización** (aceptado) | La guía pide todo dentro de las carpetas de los agentes; no hay sitio para una carpeta común. |
| El LLM se equivoca con números, nombres y estados | **Límite de la organización** (lo rodeamos) | La guía lo dice: «El LLM no garantiza que un dato exista» aunque devuelva `Validado = "Si"`. Por eso todo se revalida en código. |

Conclusión: **todo lo que hay en la tabla de prioridades es nuestro y se arregla en nuestros
archivos**, sin tocar nada de la organización. Lo único que viene de la plantilla son límites de
diseño (un agente por conversación, sin transacciones en Brain, LLM poco fiable) que ya estamos
rodeando y que conviene **explicar en la demo**, no «arreglar».

### A. Quitar los stubs de `PedidoPiensoAgent.py`

- **Qué hay:** `PedidoPiensoAgent.py` líneas 7–26 importan `validaciones` y `matching` dentro de
  `try/except ModuleNotFoundError`, y las líneas 123–194 definen `_stub_resolver*`,
  `_stub_validar_pedido` y `_StubMatching` por si esos módulos no existían. Existen desde el 28/11.
- **Por qué importa:** si mañana `matching.py` falla al importar por otro motivo cuyo nombre acabe
  en `matching`, el agente sigue funcionando con el stub, que no aplica la regla 7 bien, y nadie lo
  ve. En la demo hay que justificar código que no se usa.
- **Ojo:** `_stub_resolver` **sí se usa**: elige el lote (líneas 863 y 865). Se queda con otro
  nombre (`_resolver_lote`); el resto se borra.
- **Hecho cuando:** imports directos, cero `_stub`/`_Stub`, tests en verde.

### B. Una regla, un sitio

| Duplicado | Dónde | Riesgo |
|---|---|---|
| `etapa_actual` | `validaciones.py:142` y `opcionales.py:154` | La regla 6 y la pista de etapa pueden calcular etapas distintas. La de `validaciones` rompía con `Real` como texto. |
| Kilos mínimo y máximo | `validaciones.py:15-16` (`KILOS_*_PEDIDO`) y `opcionales.py:19-20` (`KILOS_*`) | Cambiar uno y no el otro rompe la división de pedidos. |
| Quitar acentos / normalizar | `PedidoPiensoAgent._normalizar:75`, `matching.py:74`, `fechas.py:20`, `ReminderAgent.normalizar_frase:140` | Una frase que entiende un agente y otro no. |
| Palabras en catalán (salir, sí) | `PedidoPiensoAgent.py:49-61` y `ReminderAgent.py:33` | Ya divergen: «cancella» solo sale en PedidoPienso. |
| Palabras de «esto es un recordatorio» | `PedidoPiensoAgent._OTRO_AGENTE:68` y la lista de `ReminderAgent.py:77` (copiada a mano, lo dice su comentario) | Si una palabra está en una y no en la otra, «recuérdame pedir pienso» rebota entre agentes. |

- **Propuesta:** `validaciones` usa la `etapa_actual` y los kilos de `opcionales`; nuevo
  `PedidoPienso/lexico.py` solo con lo que **tiene que** ser idéntico en los dos agentes
  (normalizar, catalán, palabras de recordatorio). El vocabulario en castellano **no** se junta:
  PedidoPienso compara conjuntos de palabras y Recordatorios usa frases ancladas con regex, y hay
  tests que dependen de esa diferencia.
- **Cómo:** rehacerlo sobre el `main` de ese momento a mano, reutilizando de la rama
  `hector-adr001-arquitectura` solo `PedidoPienso/lexico.py` y `tests/test_adr001.py` (que
  comprueba que los dos agentes entienden lo mismo y que regla y pista dan la misma etapa).
- **Cambia algo de comportamiento:** sí, a favor. Recordatorios entendería «cancella» y «dacord»,
  y PedidoPienso «avisamelo». Hay que pasar `tools/escenarios.py` antes y después.

### C. Prioridades escritas en `validateResponse`

- **Qué hay:** en los dos agentes, el orden de los `return` tempranos decide quién gana (cambio de
  agente > salir > consultas > «sí» al resumen > captura). En PedidoPienso hay comentarios bloque
  a bloque; en Recordatorios solo un resumen en el docstring. Nada dice el orden completo de un
  vistazo.
- **Por qué importa:** fue la causa de los 38 tests que fallaron al juntar tarjetas con el
  `prefijo`/R6 el 28/11, y `FASE2.md` ya avisa de que es un punto de choque.
- **Propuesta:** una lista numerada al principio de cada `validateResponse`, con el motivo de cada
  posición, y un test por cada pareja que choca (por ejemplo «sí» a «¿Lo dejo?» nunca crea).
  Sin mover código.

### D. Partir los agentes grandes (después de la demo)

Dos clases de ~1500 líneas son difíciles de explicar y de tocar a la vez. Candidatos claros, que ya
son casi independientes:

- PedidoPienso: `handle_info_state` y sus ayudantes (líneas 1354–1494) → `PedidoPienso/consultas_pienso.py`;
  pedidos divididos (`_trozos`, `_crear_trozos`, 1283–1349) → `opcionales.py` o `dividir.py`;
  cambio de agente (`_cambio_de_agente`) → compartido con Recordatorios.
- Recordatorios: cancelar y mover (`PendienteCancelar`, `PendienteMover`) → `Recordatorios/acciones.py`.

**No** se propone una clase base común con máquina de estados declarativa (opción C de abajo).

## 3. Causa común de #41 y #42

Los dos bugs son el mismo fallo de diseño: **la confirmación se decide en más de un sitio** y en
alguno basta con que el LLM diga `*_CREATE` (o que la frase empiece por «vale») para que se actúe
sobre lo que estaba pendiente.

- #41: `if mismo and estado_llm == "PP_CREATE" and not self._usuario_niega()` crea si el LLM
  lo propone y el usuario **no niega**, en vez de **si el usuario afirma**.
- #42: «vale, cancela el 13» se toma como «sí» al #12 que se había preguntado.

La regla que deberían cumplir los dos agentes, y que conviene escribir igual en los dos arreglos:

> Se crea o se cancela **solo si** el estado anterior era de confirmación, lo que se va a crear o
> cancelar es **idéntico** a lo que se enseñó (`_canon` o el `id` preguntado) y el **texto del
> usuario** es una afirmación. El estado que proponga el LLM no cuenta.

Un test por agente con esta tabla (afirma / no afirma × mismo / distinto) deja la regla 9 y la
cancelación cubiertas para siempre. Va dentro de F2-01 y F2-03, no como refactor.

## 4. Esquema de `ModelParms` (comprobado contra el código de hoy)

Brain guarda `agent_state` entero, así que todo lo que va aquí sobrevive entre mensajes. El LLM ve
el estado anterior: los datos auxiliares **nunca** van dentro de `Pedido` ni de `Reminder`.
Una clave nueva va con su archivo en `docs/decisiones/` (`FASE2.md`).

**PedidoPienso**

| Clave | Tipo | La escribe | Para qué |
|---|---|---|---|
| `Pedido` | `[{Granja, FechaPedido, LoteGranja, Observaciones, Lineas: [{Pienso, LineasPienso: [{Silo, Kilos}]}]}]` | LLM; el código normaliza los códigos | Lo que se está capturando |
| `Estado` | `PP_*` | código | Estado decidido (no el del LLM) |
| `Validado` | `"Si"` / `"No"` | código | `"Si"` solo tras `validar_pedido` sin errores |
| `PedidoValidado` | pedido | código | Copia exacta del resumen enseñado (regla 9) |
| `Pendiente` | `{campo, candidatos, granja?}` | código | Pregunta de elegir granja, pienso, silo o lote |
| `PedidosCreados` | `[{Clave, PedidoId}]` | código | Trozos ya creados de un pedido dividido |
| `CambioAgente` | `{parms, texto}` | código | Se preguntó «¿Lo dejo?»: el estado de antes, por si dice que no |

**Recordatorios**

| Clave | Tipo | La escribe | Para qué |
|---|---|---|---|
| `Reminder` | `{Fecha, Hora, Texto, Tono, ReminderId}` | LLM; el código normaliza | Lo que se está capturando |
| `Estado` | `REM_*` | código | Estado decidido |
| `Validado` | `"Si"` / `"No"` | código | Datos válidos y en el futuro |
| `PendienteHora` | dict | código | «A las 2»: falta saber si es de mañana o de tarde |
| `PendienteCancelar` | `{id, desc}` | código | Qué recordatorio se preguntó si cancelar |
| `PendienteMover` | dict (`elegir`, `frase`, `Fecha`, `Hora`…) | código | Cuál mover y a cuándo |
| `CambioAgente` | `{parms, texto}` | código | Igual que en PedidoPienso, para ir al otro agente |

## 5. Opciones consideradas

### Opción 1: congelar y documentar

| Dimensión | Valoración |
|---|---|
| Complejidad | Baja |
| Riesgo hoy | Ninguno |
| Demo | Hay que justificar stubs y duplicados |

**A favor:** cero riesgo. **En contra:** los duplicados ya divergen y seguirán haciéndolo.

### Opción 2: consolidación pequeña después de las pruebas por voz (elegida)

| Dimensión | Valoración |
|---|---|
| Complejidad | Baja–media: A, B y C son PR pequeñas e independientes |
| Riesgo hoy | Bajo: 427 tests y el banco de `tools/escenarios.py` |
| Demo | «Una regla, un sitio» y el orden de prioridades se explican en un minuto |

**A favor:** ataca justo lo que ya ha fallado. **En contra:** toca los archivos de tres personas
y `lexico.py` pasa a ser compartido.

### Opción 3: clase base común con máquina de estados declarativa

| Dimensión | Valoración |
|---|---|
| Complejidad | Alta |
| Riesgo hoy | Alto: reescribe los dos `validateResponse` |
| Demo | Elegante, pero nadie del equipo la domina todavía |

**A favor:** resuelve de raíz el orden implícito. **En contra:** no cabe en un hackathon y va
contra lo que puntúa el jurado (saber explicar el código).

## 6. Por qué la opción 2

Las reglas obligatorias van primero (`CLAUDE.md`, «Prioridad de puntuación»), así que hoy solo se
arreglan #41, #42 y #43. Cuando Luca acabe las pruebas por voz, A, B y C son tres PR pequeñas, cada
una con sus tests, que se pueden revisar y deshacer por separado. D y la opción 3 quedan para
después de la demo.

## 7. Consecuencias

- **Más fácil:** añadir una palabra (un solo sitio), explicar en la demo quién gana en
  `validateResponse`, fusionar ramas que toquen la confirmación.
- **Más difícil:** un cambio en `lexico.py` afecta a los dos agentes (lo vigila `test_adr001.py`).
- **Revisar después de la demo:** partir los agentes (D) y si merece la pena unificar el
  vocabulario en castellano.

## 8. Tareas

1. [ ] F2-01, F2-02 (Héctor) y F2-03 (Eric) con la regla de la sección 3.
2. [x] Issues creadas: A #46, B #47, C #48, D #49.
3. [ ] Tras las pruebas por voz: A, luego B, luego C, una PR cada una desde `main`.
4. [ ] Archivar la rama local `hector-adr001-arquitectura` cuando B esté en `main`.
