# El historial del reloj vive en `PedidoPienso/`

- Fecha: 2026-11-28
- Quién: luca-snxz (Luca, vía Claude)
- Sustituye a: la ubicación «en la raíz» de «Historial del reloj en Telegram» en `docs/DECISIONS.md`

## Decisión
- `historial_telegram.py` y el nuevo `historial.py` pasan a `PedidoPienso/` (igual que
  `tarjetas.py`, que también usan los dos agentes). Se importan con
  `from PedidoPienso import historial`.
- `historial.py` guarda cada mensaje del reloj en `registros/conversaciones-AAAA-MM-DD.jsonl`
  (carpeta fuera de git): lo que se oyó, lo que propuso el LLM, el estado antes y después, la
  respuesta y la versión del código (`rama@commit`). Después manda la copia a Telegram.
- Solo escribe desde `python app.py` (el servidor del reloj). `REGISTRO_LOCAL=1` lo activa en
  otras pruebas y `REGISTRO_LOCAL=0` lo apaga. Un fallo al escribir nunca cambia la respuesta.
- Para leerlo: `python -X utf8 tools/conversaciones.py` (últimos 30), `--dia AAAA-MM-DD`,
  `--detalle` (propuesta del LLM frente a lo que decidió el código) y `--raras` (solo los
  mensajes donde el código corrigió al LLM).

## Por qué
- `GUIA_PARTICIPANTES.md`: «El trabajo del reto debe hacerse dentro de las carpetas de cada
  agente y sus prompts». Los agentes importan el historial, así que va dentro de una de ellas.
- El bot de Telegram no puede leer los mensajes que él mismo manda, así que Claude no puede
  revisar las pruebas desde Telegram. El registro local sí se puede leer y comparar.

## A quién afecta
`PedidoPienso/historial.py`, `PedidoPienso/historial_telegram.py`, `build_result()` de los dos
agentes, `tools/conversaciones.py`, `tools/telegram_setup.py`, `tests/test_historial*.py`.
