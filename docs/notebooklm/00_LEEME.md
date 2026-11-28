# Cuaderno NotebookLM — Reto Vall Companys (HackEPS 2026)

Esta carpeta contiene la documentación completa de nuestra solución, pensada para cargarla
como **fuentes** en un cuaderno de NotebookLM. Cada archivo es una fuente independiente y se
entiende por sí sola; juntas explican **cómo funciona la app de punta a punta y por qué está
hecha así**.

Estado documentado: rama `main` del 2026-11-28 (después de la PR #15), con 140 tests en verde.
Lo que todavía está en PR abierta o en curso se marca como **(pendiente)**.

## Fuentes de este cuaderno

| Archivo | De qué trata |
|---|---|
| `01_vision_general.md` | El reto, las piezas del sistema, la idea clave («el LLM propone, el código decide») y el reparto del equipo. |
| `02_flujo_peticion_y_brain.md` | Qué pasa en cada mensaje: reloj → Brain → `app.py` → agente → Brain → reloj. Contrato JSON, estado entre mensajes, cierre de conversación, banco de pruebas. |
| `03_pedidopienso_agente.md` | La máquina de estados de PedidoPienso: `validateResponse`, `processResponse`, confirmación, consultas y creación del pedido. |
| `04_pedidopienso_reglas_negocio.md` | Las 10 reglas obligatorias de pienso y cómo las aplica `validaciones.py` (lotes, silos, kilos, MADRES, ENGORDE con fórmulas y ejemplos). |
| `05_matching_voz.md` | Cómo se pasa de lo que dice el granjero por voz («ce ce treinta y uno», «los olivos») al código oficial. |
| `06_pedidopienso_opcionales.md` | Mejoras opcionales de pienso: fecha de entrega con corte a las 13:00, mensaje de la granja, consultas, secundarios y división de pedidos. |
| `07_recordatorios.md` | El agente Recordatorios: fechas, horas, «a las 2» (¿mañana o tarde?), «para el 1», confirmación, salida y tonos. |
| `08_datos_y_pruebas.md` | Los datos reales de Brain (12 granjas, 14 piensos), los casos del checklist y los tests. |
| `09_decisiones_y_porques.md` | Todas las decisiones de diseño con su porqué, problemas que tuvimos y preguntas típicas de la demo. |

## Cómo montar el cuaderno

1. Entra en https://notebooklm.google.com y crea un cuaderno nuevo
   («Reto Vall Companys — cómo funciona la app»).
2. «Añadir fuente» → «Subir archivo» (o «Texto copiado») y añade los archivos `01` a `09`
   (este `00_LEEME.md` también se puede añadir como índice).
3. Opcional: añadir también como fuentes las guías oficiales de la organización
   (`GUIA_PARTICIPANTES.md`, `PedidoPienso/GUIA_PEDIDO_PIENSO.md`,
   `PedidoPienso/REGLAS_RETO_PEDIDO_PIENSO.md`, `Recordatorios/GUIA_RECORDATORIOS.md`,
   `Recordatorios/REGLAS_RETO_RECORDATORIOS.md`). Son la fuente de verdad del enunciado.

## Preguntas que conviene hacerle al cuaderno (para preparar la demo)

- ¿Por qué no nos fiamos del `Estado` ni del `Validado` que devuelve el LLM?
- ¿Qué pasa exactamente cuando el granjero dice «sí» al resumen de un pedido?
- ¿Cómo se calcula la etapa actual de una granja de ENGORDE y los mínimos y máximos?
- ¿Qué hace el agente si el usuario dice «granja nueve» y hay dudas entre dos granjas?
- ¿Cómo se calcula la fecha de entrega si el pedido se hace un viernes a las 14:00?
- ¿Qué hace Recordatorios si el usuario dice «a las 2» sin decir mañana o tarde?
- ¿Por qué solo una persona del equipo ejecuta `python app.py`?
- ¿Qué está pendiente y qué es opcional?

## Cómo mantenerlo al día

Si cambia el código, actualiza el archivo del tema correspondiente en `docs/notebooklm/` y
vuelve a subirlo al cuaderno (NotebookLM no sincroniza archivos locales solo).
