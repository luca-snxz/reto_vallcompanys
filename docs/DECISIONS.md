# Decisiones compartidas

Decisiones que afectan a todo el equipo (stack, estructura, APIs, formatos de datos).
Añade nuevas al principio. No borres las antiguas; si cambian, añade una nueva que la sustituya.

<!-- Formato:
## AAAA-MM-DD — Título
- Quién: usuario
- Decisión: …
- Por qué: …
-->

## 2026-11-28 — Dividir pedidos > 27000 kg: contrato y clave `PedidosCreados`
- Quién: RecklessCat55 (Héctor, vía Claude)
- Decisión:
  - `validaciones.validar_pedido(pedido, brain_api, dividir=True)` valida el pedido **entero**
    con todas las reglas menos el máximo de 27000 kg (silos y etapas con la suma total), lo
    divide con `opcionales.dividir_pedido` y comprueba que cada trozo tenga 5000–27000 kg.
    Devuelve el contrato de siempre más `pedidos` (lista de trozos). Sin `dividir`, todo igual.
  - El agente usa ese camino solo si el total pasa de 27000. `PedidoValidado` sigue siendo el
    pedido entero; los trozos se recalculan con `dividir_pedido`, que siempre reparte igual.
  - Clave nueva `ModelParms["PedidosCreados"]`: lista de `{"Clave", "PedidoId"}` con los
    trozos ya creados en Brain, para no repetirlos si falla uno y se reintenta. La conserva
    `_validar_y_preguntar` (pasa por ahí en cada revalidación, también antes de crear).
- Por qué: si cada trozo se validase por separado, todos podrían pasar y la suma superar el
  máximo de la etapa o la capacidad de un silo. Límite conocido: si después de un fallo a
  medias el usuario hace una consulta o dice «no» antes de reintentar, ese mensaje no pasa por
  `_validar_y_preguntar` y `PedidosCreados` se pierde. Para cubrirlo habría que conservarla
  también en `validateResponse`, que es de Luca.

## 2026-11-28 — Opcionales que quedan: quién los hace
- Quién: luca-snxz (vía Claude)
- Decisión:
  - **Héctor**: opcionales 2 (dividir pedidos > 27000 kg) y 4 (piensos secundarios) de
    PedidoPienso. Para ellos puede tocar `PedidoPienso/validaciones.py` (de Samuel) y, solo en
    `validatePedido`/`_validar_y_preguntar`, `_resumen`, `processResponse` (crear) y
    `createPedido`, `PedidoPienso/PedidoPiensoAgent.py` (de Luca). Sin cambiar estados ni la
    estructura del JSON; las claves nuevas de `ModelParms` se anotan aquí.
  - **Eric**: opcionales 1 y 2 de Recordatorios (listar y cancelar por `ReminderId`).
  - Samuel revisa las PR de Héctor que tocan `validaciones.py`.
  - Detalle en `docs/tareas/RecklessCat55.md` § 3 y `docs/tareas/epl1185.md` § 4.
- Por qué: las dos tocan las reglas de Samuel; Héctor ya tiene `dividir_pedido` y
  `validar_secundario` en `opcionales.py`.

## 2026-11-28 — Entrega: fork de la plantilla al final ⚠️ ACORDARSE AL ENTREGAR
- Quién: equipo (anotado por luca-snxz vía Claude)
- Decisión: seguimos trabajando en este repo privado. **Al final** se crea un fork público de
  https://github.com/Vallcompanys-IA/reto_vallcompanys, se sube allí todo nuestro trabajo
  (el contenido de `main`) y se entrega la URL de ese fork.
- Por qué: las bases piden un fork público y este repo no lo es. Resuelve el «Pendiente»
  de la entrada «Plantilla del reto importada como base».
- Antes de subir al fork: comprobar que `config.py` no lleva URL ni token de ngrok.

## 2026-11-28 — Reparto por agentes (Opción A de PLAN.md)
- Quién: equipo (anotado por luca-snxz vía Claude)
- Decisión:
  | Persona | Rama | Bloques | Archivos que son suyos |
  |---|---|---|---|
  | Luca | `luca` | P1 + P5: prompt, máquina de estados, crear pedido, integración y pruebas con el reloj | `PedidoPienso/PedidoPiensoAgent.py`, `PedidoPienso/PedidoPiensoPrompt.py` |
  | Eric | `eric` | R1 → R2: agente Recordatorios completo; después T3 (tests de checklist) | `Recordatorios/*` |
  | Héctor | `hector` | T2 + P2: datos reales de Brain y matching voz → código; después P6 (opcionales de pienso) | `tools/datos.py`, `docs/datos/`, `PedidoPienso/matching.py`, `tests/test_matching.py` |
  | Samuel | `samuel` | P3 + P4: reglas de negocio (granja, lote, silos, kilos, programa MADRES/ENGORDE) con tests | `PedidoPienso/validaciones.py`, `tests/test_validaciones.py` |
- Detalle de cada tarea: `docs/tareas/<usuario-github>.md`.
- Por qué: los 4 estamos en la misma mesa; cada uno tiene archivos propios y no se pisan.

## 2026-11-28 — Servidor del reloj y pruebas sin reloj
- Quién: equipo (anotado por luca-snxz vía Claude)
- Decisión: **solo Luca** ejecuta `python app.py` con ngrok (es quien tiene el reloj `raton8`).
  Los demás **nunca** ejecutan `python app.py`: al arrancar registra su URL en Brain y le roba
  el reloj a Luca. Para probar se usa `python tools/chat.py PedidoPienso` (o `Recordatorios`),
  que llama al mismo `/agent` y al mismo LLM sin registrar nada.
- `config.py` del repo lleva ya `DEVICE_ID = "raton8"`. `PUBLIC_ENDPOINT_URL` se queda con
  el valor de plantilla (solo Luca pone su URL, en local, con `git update-index --skip-worktree config.py`).

## 2026-11-28 — Contrato inicial entre bloques de PedidoPienso (ajustable en la mesa)
- Quién: luca-snxz vía Claude (propuesta para arrancar; si se cambia, se anota aquí)
- Matching (Héctor, `PedidoPienso/matching.py`): funciones puras, sin llamar a Brain; el
  agente les pasa las listas ya descargadas. El LLM solo extrae el texto tal cual lo dice
  el usuario; el código busca el valor oficial.
  ```python
  resolver_granja(texto, farms)   # farms = get_farms()["farms"]
  resolver_pienso(texto, piensos) # piensos = get_piensos()["piensos"]
  resolver_silo(texto, silos)     # silos = get_farm_silos(granja)["silos"]
  # todas devuelven:
  {"estado": "ok" | "varios" | "ninguno", "valor": "0009" | None, "candidatos": [{"valor": "0009", "texto": "0009 - Los Olivos"}]}
  ```
- Validación (Samuel, `PedidoPienso/validaciones.py`): recibe un pedido con códigos ya oficiales.
  ```python
  validar_pedido(pedido, brain_api) -> {
      "ok": bool,
      "errores": [str],          # frases cortas para el reloj; vacío si ok
      "pregunta": str | None,    # si hay que elegir algo (p. ej. varios lotes activos)
      "lotes_candidatos": [str], # códigos de lote si hay que elegir
      "pedido_normalizado": dict # mismo formato, Kilos como int, LoteGranja rellenado si había uno solo
  }
  ```
  `PedidoPiensoAgent.validatePedido()` (Luca) solo llama a `validar_pedido`.
- Datos extra entre mensajes (candidatos pendientes, lote elegido…): en claves nuevas dentro
  de `ModelParms` (p. ej. `ModelParms["Pendiente"]`), nunca dentro de `Pedido`.

## 2026-11-28 — Plantilla del reto importada como base
- Quién: luca-snxz (vía Claude)
- Decisión: se copió el contenido de https://github.com/Vallcompanys-IA/reto_vallcompanys
  (commit `0411a53`) en este repo, sin modificar ningún archivo de la plantilla.
- Por qué: es la base obligatoria del reto.
- Pendiente: las bases piden entregar un **fork público**. Este repo no es un fork.
  Hay que decidir si (a) se hace público este repo y se pregunta si vale, o
  (b) se crea un fork al final y se sube allí nuestro trabajo.
