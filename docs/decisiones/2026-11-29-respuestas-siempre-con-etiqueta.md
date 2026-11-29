# Respuestas siempre con etiqueta: [SIGO] y página de ayuda para Brain

- Fecha: 2026-11-29
- Quién: Samuraky (Samuel, vía Claude)
- Sustituye a: la fila «sin etiqueta» de `2026-11-29-pantalla-grande-reloj.md` (página verde clara
  sin icono). Las demás etiquetas, sus colores y sus palabras no cambian.

## Decisión
- **Etiqueta nueva `[SIGO]`** (`tarjetas.SIGO`): «te pregunto / sigo contigo». La lleva toda
  respuesta de nuestros dos agentes que no tiene otra: preguntas («¿Para qué granja es el
  pedido?», «¿A las 7 de la mañana o de la tarde?»), «Vale, no lo creo…», el aviso de ruido de
  voz, los textos del LLM tal cual, los saludos.
- Se pone en **un solo sitio por agente**: `PedidoPiensoAgent.build_result` (`self._tarjeta or
  tarjetas.SIGO`) y `ReminderAgent.tarjeta_final` (devuelve `SIGO` en vez de `None`). Los textos no
  cambian. Como las demás, va solo en `reply`: ni en `voice_reply` ni en `Message_text` del estado.
  `set_message(texto, voz)` sin tarjeta sigue funcionando igual: sale con `[SIGO]`.
- **Reloj** (`watch_ui.cpp`):
  - `[SIGO]`: página tranquila, verde muy claro, sin icono ni palabra, el texto en grande (lo que
    antes salía para «sin etiqueta»).
  - **Sin etiqueta = Brain contestando sin haber abierto agente.** Página gris: «Has dicho», el
    texto de Brain pequeño y gris (cortado con «...» si no cabe, para que el recuadro se vea sin
    deslizar; la voz lo dice entero) y, si es la última página, un recuadro verde:
    «Eso no lo hago. Di: "Quiero pedir pienso" "Recuérdame..."».
  - La bienvenida enseña también esas dos frases.
  - Todo sale de la etiqueta, nunca de la frase de Brain.

## Por qué
F2-09: Brain elige el agente con la primera frase. Si no ve una tarea («¿Qué es el Robledal?»,
«¿Qué granjas hay?») contesta él mismo con preguntas genéricas, no nos llama, y el granjero se
queda charlando con Brain; «salir» tampoco hace nada porque no hay agente abierto. Desde nuestro
lado no se puede impedir (`app.py`, Brain y `watch_audio.cpp` no se tocan), pero el reloj sí puede
reconocerlo: si todas nuestras respuestas llevan etiqueta, una sin etiqueta solo puede ser de Brain.
Entonces la pantalla dice qué frase abre cada agente, que es lo único que saca de ese bucle.

## A quién afecta
- Agentes: si alguien añade una respuesta nueva, no tiene que hacer nada (sale con `[SIGO]`).
  Si quiere otra tarjeta, la pasa a `set_message` como hasta ahora. Los tests que comparen la
  `reply` exacta de una pregunta tienen que esperar `"[SIGO] ..."` (o usar `tarjetas.quitar`).
- `tests/test_f2_13_etiquetas.py` comprueba que toda `reply` empieza por una etiqueta conocida
  (rutas a mano y unas 440 respuestas de los tests de conversaciones).
- Telegram (`historial_telegram.py`): `[SIGO]` no tiene nombre en su tabla, así que la cabecera
  sale «Asistente» a secas, como antes.
- Lo que no podemos etiquetar: las respuestas que monta `app.py` por su cuenta (sin texto del
  usuario, agente sin implementar, excepción del agente: «Error interno del agente…»). Saldrían
  como página de Brain; no pasan en uso normal.
- Firmware: solo `watch_chatbot/watch_ui.cpp`. Un reloj sin este cambio enseña «[SIGO]» como
  texto delante de la pregunta (no se rompe nada), así que conviene cargarlo a la vez que los
  agentes. Capturas: `docs/diseno/capturas/10_sin_etiqueta.png`, `32_tarjeta_sigo.png`,
  `33_tarjeta_sigo_recordatorio.png`, `34_brain_texto_largo.png`, `35_brain_tras_pedido.png` y
  `02_bienvenida.png`. Prueba con el reloj: W01 de `docs/PRUEBAS_RELOJ.md`.
