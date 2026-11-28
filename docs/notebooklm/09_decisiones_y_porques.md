# 09 — Decisiones de diseño y sus porqués (preparación de la demo)

## 1. Decisiones de arquitectura

**El LLM propone, el código decide.**
Por qué: el LLM puede inventarse códigos, marcar `Validado = "Si"` sin validar o proponer
crear ante un «vale, no, espera». La organización lo avisa: el LLM no garantiza que un dato
exista ni que un pedido sea válido. Por eso el código recalcula siempre el estado y descarta
`Validado`, `Pendiente` y `PedidoValidado` que vengan del LLM.

**El LLM copia los datos tal cual; el código hace el matching.**
Por qué: el código tiene los datos reales de Brain, puede medir la confianza y preguntar si
duda (regla 7: nunca elegir por el usuario). El LLM no tiene esos datos.

**Detección de «sí», «no» y «salir» también por código.**
Por qué: son las tres decisiones con efectos (crear o cerrar). Una lista cerrada de frases
afirmativas y la detección de dudas («espera», «mejor no») evitan crear algo por un error del
LLM. A la vez, «cancela la línea del silo 2» no cierra el agente: solo salen las frases que
son únicamente salir más relleno.

**Se crea exactamente el resumen que se confirmó (`PedidoValidado`).**
Por qué: el usuario confirma lo que ha leído en el reloj. Si el LLM cambia algo en el mensaje
del «sí», no debe colarse en el pedido. Si el usuario corrige algo, se revalida y se enseña un
resumen nuevo. Justo antes de crear se valida otra vez.

**Se cierra la conversación al crear.**
Por qué: un «sí» repetido nunca crea dos pedidos o dos recordatorios, y el reloj vuelve al
selector de agentes para la siguiente tarea.

**Datos auxiliares en claves nuevas de `ModelParms`, nunca dentro de `Pedido`.**
Por qué: Brain guarda el `agent_state` tal cual entre mensajes, así que sirve de memoria; pero
la estructura de `Pedido` y `Reminder` la fija la organización y no se toca.

**Funciones puras para reglas, matching, opcionales y fechas.**
Por qué: se prueban sin red ni LLM, cada persona trabaja en su archivo y la integración solo
depende de contratos pequeños (`validar_pedido(...) -> {ok, errores, pregunta, ...}`,
`resolver_*(...) -> {estado, valor, candidatos}`).

**Sin dependencias nuevas.**
Por qué: cuatro ordenadores distintos (y distintas versiones de Python). El matching usa
`difflib` de la librería estándar en lugar de `jellyfish`, y la hora de España funciona aunque
falte `tzdata` en Windows.

**Errores de Brain: nunca anunciar éxito.**
Por qué: los helpers lanzan excepción si fallan. Se captura, se registra en el log y se
responde «No he podido…» o «No puedo consultar los datos ahora». «La granja no existe» solo se
dice si Brain responde 404, para no confundir un fallo de red con una granja inexistente.

**Mensajes cortos, distintos para pantalla y voz, sin comillas « ».**
Por qué: la pantalla del reloj es pequeña y la voz larga cansa. La fuente del reloj pinta
« » como «?», así que se usan comillas rectas.

**Recordatorios: el día sin mes y la franja horaria los decide el código.**
Por qué: el LLM podía elegir otro mes para «el día 1» o confundir «de la mañana» (franja) con
«mañana» (día siguiente). Las reglas son deterministas y están probadas.

## 2. Decisiones de equipo y de proceso

- **Reparto por agentes** (Opción A): cada uno con archivos propios para no pisarse.
- **Ramas personales** (`luca`, `eric`, `hector`, `samuel`) y PR pequeñas a `main`; nunca
  push directo a `main`.
- **Un log por persona** (`docs/log/<usuario>.md`) y decisiones compartidas en
  `docs/DECISIONS.md`: así ninguna sesión de Claude tiene conflictos al escribir.
- **Solo Luca ejecuta `app.py`**: Brain manda el reloj a la última URL registrada.
- **Stubs en el agente** mientras no existían `validaciones.py` y `matching.py`: Luca pudo
  avanzar en paralelo y los módulos reales se usan solos al llegar.
- **Entrega**: fork público de la plantilla al final, sin URL ni token de ngrok en `config.py`.

## 3. Problemas que tuvimos y cómo se resolvieron

| Problema | Solución |
|---|---|
| `main` se reescribió con force-push (solo para quitar firmas; mismo contenido) y las ramas daban «unrelated histories». | Se rebasaron las ramas sobre la historia nueva sin perder nada; se guardaron copias de respaldo. |
| Otra herramienta de IA reescribió ramas con force-push. | Desde entonces solo Claude lleva git en el equipo; tags de respaldo. |
| Tests de fechas fallaban en Windows sin `tzdata`. | Los tests crean horas sin zona horaria, igual que `ahora_espana()` sin `tzdata`. |
| El reloj pintaba « » como «?». | Comillas rectas en todos los mensajes (`texto_para_reloj`). |
| «6.000» se leía como 6 kg. | En texto, el punto es separador de miles y la coma decimal. |
| El LLM proponía salir ante un simple «no» al resumen de un recordatorio. | Un «no» solo sale si va con una palabra de salir; si no, se pregunta qué cambiar. |
| «no, el 6» tras «el 5 de enero» perdía el mes. | Se mantiene el mes y año de la fecha anterior (`dia_en_mes`). |
| Al dividir pedidos, validar solo cada trozo dejaba pasar capacidades y límites de etapa. | Se valida el pedido completo antes de dividir (en curso). |

## 4. Qué falta y qué es opcional (a 2026-11-28)

- **Obligatorio**: las 10 reglas de PedidoPienso y las 6 de Recordatorios están en `main` y
  probadas.
- **Pendiente de fusionar**: PR #16 (piensos secundarios, Héctor) y PR #17 (listar y cancelar
  recordatorios, Eric).
- **En curso**: dividir pedidos de más de 27000 kg dentro de la validación (Héctor).
- **Opcional**: mejora visual del reloj (`watch_chatbot/watch_ui.cpp`), en marcha en la rama
  `luca-reloj`.
- **Dudas abiertas**: si los kilos de un secundario cuentan también para el máximo de la etapa
  (la PR #16 la anota en `docs/PLAN.md`), y si «medicado en la última etapa» se refiere a la
  etapa del pienso o a la etapa en la que está la granja (ver el log de Samuel).

## 5. Preguntas típicas de la demo y respuesta corta

- **¿Qué pasa si el LLM se equivoca?** El código no se fía: hace el matching con datos reales,
  valida todas las reglas contra Brain y solo crea tras un «sí» al mismo resumen.
- **¿Cómo sabéis la etapa de una granja de engorde?** La etapa más alta con `Real > 0` (si
  todas son 0, la 1). Mínimo para pasar = `Prevista × (1 − DesvioInf/100)`; máximo =
  `Prevista × (1 + Desvio/100)`, aplicados a `Real + kilos del pedido`.
- **¿Y si hay dos granjas parecidas?** El matching devuelve «varios» y se pregunta cuál.
- **¿Y si el usuario dice «sí» pero cambia algo?** Si los datos cambian respecto al resumen, no
  se crea: se revalida y se enseña un resumen nuevo.
- **¿Cómo se sale?** Diciendo «salir», «cancelar», «terminar»… en cualquier momento; el agente
  llama a `end_conversation()` y Brain borra la conversación.
- **¿Qué fecha de entrega pone si no la digo?** Con corte a las 13:00 (hora de España): antes,
  el día siguiente; después, el segundo; fines de semana al siguiente laborable; viernes →
  lunes o martes.
- **¿Qué hace Recordatorios con «a las 2»?** Pregunta si es de la mañana o de la tarde; si ya lo
  dijo, lo aplica el código.
- **¿Cómo probáis sin el reloj?** `tools/chat.py` (mismo `/agent`, mismo LLM, sin registrar
  URL) y 140 tests unitarios.
- **¿Por qué el pedido es una lista si solo hay una granja?** Es la estructura que fija la
  organización; nosotros garantizamos que tenga un solo elemento.
