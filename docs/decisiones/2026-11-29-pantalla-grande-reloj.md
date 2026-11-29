# Pantalla del reloj grande y sencilla (F2-04)

- Fecha: 2026-11-29
- Quién: Samuraky (Samuel, vía Claude)
- Sustituye a: el aspecto de las tarjetas y pantallas de `DECISIONS.md` («Tarjetas del reloj», 28/11).
  Las etiquetas, sus colores y sus palabras (INFO, ELIGE, BORRADOR, HECHO, REVISA) no cambian.

## Decisión
- No es un chat: cada pregunta con su respuesta es una **página a pantalla completa**, con el fondo
  del color de la etiqueta y todo centrado: «Has dicho: …» pequeño, icono grande y palabra, cifra
  grande (solo `[CONFIRMA]` y `[OK]`: la mayor seguida de «kg» o, sin kilos, la primera hora),
  el texto y el recuadro de qué decir. Deslizando hacia arriba aparece la página anterior.
- Letra suave en vez de la de píxeles 5×7 ampliada: **Atkinson Hyperlegible Bold** (Braille
  Institute, hecha para gente con poca vista; licencia SIL OFL). Va dentro de `watch_ui.cpp`, al
  final (unos 17 KB), en cuatro tamaños (22, 28, 38 y 72 px) y con las tildes, la ñ y «¿ ¡» en sus
  códigos Latin-1. Se regenera con `python -X utf8 tools/fuente_reloj.py` (necesita Pillow).
- Texto de la respuesta a 38 px si la página cabe; si no, a 28 px. Constantes: `CHAT_LINE_HEIGHT`
  46, `CHAT_SPLIT_MAX_LINES` 40, `CHAT_AREA_TOP` 60, `CHAT_BUBBLE_SIDE_MARGIN` 8. El resto, como estaban.
- Grabando, pensando, error, volumen, historial borrado y recordatorio ocupan todo el centro con un
  icono grande. El recordatorio tapa también la cabecera y la barra.
- La última página `[ELIGE]` acaba con «Di cuál quieres» y la última `[CONFIRMA]`, con «Di sí o qué
  cambias». Sale de la etiqueta, no del texto.
- Una página que no cabe se enseña desde su principio, con una flecha ▼ de «hay más».
- Listados como filas, con el título en una banda de color: se reconocen por el **formato** que ya
  usan los agentes, «Título: uno; dos; tres» (al menos tres elementos; `listar_granjas`,
  `listar_silos`, `listar_programa`, `listar_piensos`) o «Título:» y un elemento por línea
  (recordatorios). Si alguien cambia ese formato, la respuesta sale como texto normal.
- Pantallas de WiFi con el mismo tema claro; las zonas de toque no se mueven.
- Diseño y capturas (antes y ahora): `docs/diseno/pantalla_grande.html`. Las capturas salen del
  `watch_ui.cpp` de verdad compilado en el PC: `python -X utf8 tools/capturas_reloj.py`
  (`--ref origin/main` para otra versión). Hace falta zig (`winget install zig.zig`).

## Por qué
Ficha F2-04: leer el chat costaba, sobre todo a gente mayor. Basado en etiquetas y estados, y no en
frases, porque los textos de los agentes cambian con los arreglos de las pruebas por voz.

## A quién afecta
- Firmware: solo `watch_chatbot/watch_ui.cpp` y las `CHAT_*` de `watch_app.cpp`.
- Agentes: nada. Pero cuanto más corta sea la respuesta de pantalla, más grande se ve: con
  «Has dicho» de una línea y sin cifra grande, a 38 px caben unas 5 líneas de unas 19 letras (unas
  95 letras); si no, pasa a 28 px. Los bloques de opciones y la tabla de silos de la plantilla
  necesitarían un formato acordado con los agentes (nueva decisión).
- Luca: hay que cargarlo cuando acaben las pruebas por voz y pasar W01–W08.
