# 06 — PedidoPienso: mejoras opcionales

Archivo: `PedidoPienso/opcionales.py` (Héctor), conectado al agente por Luca. Tests:
`tests/test_opcionales.py`. Las mejoras opcionales **solo cuentan como desempate**: primero
van todas las reglas obligatorias. Todas las funciones son puras (no llaman a Brain).

| Opcional | Estado en `main` |
|---|---|
| 1. Consultas informativas (granjas, silos, programa, pedido) | Hecho y conectado. |
| 2. Dividir pedidos de más de 27000 kg | Función hecha (`dividir_pedido`); la integración en la validación está **en curso** (pendiente). |
| 3. Mensajes más naturales y cortos | Hecho: pantalla y voz con textos distintos, voz más corta. |
| 4. Piensos secundarios por etapa | Hecho en la PR #16 (**pendiente** de fusionar). |
| 5. Mensaje informativo de la granja | Hecho y conectado. |
| 6. Cálculo de la fecha de entrega | Hecho y conectado. |

## Opcional 6 — Fecha de entrega (`FechaPedido`)

Se envía siempre en formato `YYYYMMDD`.

**Si el usuario no dice fecha** (`fecha_entrega`), con la hora de España y corte a las 13:00:
- Antes de las 13:00 → entrega al día siguiente.
- A partir de las 13:00 → al segundo día.
- Si cae en fin de semana → siguiente día laborable.
- Excepción del viernes: antes de las 13:00 → lunes; a partir de las 13:00 → martes.

Ejemplos: lunes 10:00 → martes. Lunes 14:00 → miércoles. Jueves 14:00 → sábado → lunes.
Viernes 12:00 → lunes. Viernes 14:00 → martes.

**Si el usuario dice una fecha** (`ajustar_fecha`):
- De lunes a viernes → se respeta.
- Sábado o domingo → lunes si el pedido se hace antes de las 13:00; martes si es a partir de
  esa hora.
- «el día 25» (`fecha_desde_dia`): mes y año actuales; si ya ha pasado, la siguiente vez que
  exista ese día. El agente aplica esto si la fecha que propone el LLM ya pasó.

**Hora de España sin dependencias**: se usa `ZoneInfo("Europe/Madrid")`. En Windows sin el
paquete `tzdata` esa zona no existe; entonces se usa la hora local del ordenador (estamos en
España). Así no hay que añadir dependencias, y los tests crean las horas sin zona horaria para
pasar también en Windows sin `tzdata`.

## Opcional 5 — Mensaje de la granja

En cuanto se reconoce la granja (y si todavía no hay líneas), el agente responde con
`mensaje_granja`:
- ENGORDE: «Los Almendros: etapa 2, pienso CC-21, pendiente 2900 kg.» (etapa actual, pienso
  principal de esa etapa y `Prevista − Real`).
- MADRES: «Can Rovira (madres). Piensos: CM-20, CM-30, CM-40.»

Ayuda al granjero a saber qué pedir y cuánto le queda.

## Opcional 1 — Consultas

Estados `PP_INFO_*` (ver fuente 03): granjas, silos con capacidad, programa con
`Real/Prevista` por etapa, y volver a ver el resumen del pedido. Se usan los listados cortos
`listar_granjas`, `listar_silos`, `listar_programa` (también hay `listar_piensos`). Por voz
solo se dice «Te muestro … en pantalla», porque leer una lista larga en voz no sirve en un
reloj.

## Opcional 4 — Piensos secundarios por etapa (PR #16, pendiente)

En el catálogo, cada etapa de ENGORDE tiene un pienso **principal** (`Principal = true`, el
del programa) y puede tener **secundarios** (`Principal = false`), por ejemplo CC-22 (Starter
engorde) en la etapa 2.

Sin este opcional, un pienso que no está en el programa se rechaza siempre. Con la PR #16,
`validar_programa_engorde` acepta un secundario (`es_secundario`) si `validar_secundario`
dice que vale:
- Solo en granjas de ENGORDE (en MADRES se rechaza).
- Solo en **su** etapa, y esa etapa tiene que ser la actual.
- Los kilos (la suma de todas sus líneas en el pedido) no pueden superar el **pendiente** de
  la etapa (`Prevista − Real`).
- Un medicado sigue sin valer en la última etapa (regla obligatoria 6).

Ejemplo: en 0001 (etapa 2, pendiente 2900 kg), 2500 kg de CC-22 valen; 3500 kg dan «CC-22
supera el pendiente de la etapa 2 (2900 kg)».

Duda anotada en `docs/PLAN.md`: si los kilos del secundario cuentan también para el máximo de
la etapa. La regla no lo dice, así que solo se valida contra el pendiente.

## Opcional 2 — Dividir pedidos de más de 27000 kg (en curso)

`dividir_pedido(pedido, maximo=27000, minimo=5000)`:
- Si el total no pasa de 27000, devuelve el pedido tal cual.
- Si pasa, lo reparte **a partes iguales** en `n = ceil(total / 27000)` pedidos (por ejemplo,
  40000 kg → 2 pedidos de 20000), recorriendo las líneas y partiendo una línea entre dos
  pedidos si hace falta. Cada hijo conserva granja, fecha, lote y observaciones.
- Si algún trozo quedara por debajo de 5000, o hay kilos no válidos, no divide (lo rechazará
  la validación normal).

Decisión importante (detectada en la revisión de Héctor): al dividir hay que validar
capacidades de silo y límites de etapa sobre el pedido **completo**, no solo trozo a trozo,
porque todos los trozos van a los mismos silos y a la misma etapa. La integración que se está
haciendo valida primero el pedido entero con todas las reglas salvo el máximo de 27000 y
después lo divide y comprueba que cada trozo esté entre 5000 y 27000 kg.
