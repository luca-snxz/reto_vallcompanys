# No cerrar la conversación tras crear

- Fecha: 2026-11-29
- Quién: luca-snxz (Luca, vía Claude)
- Sustituye a: cerrar con `end_conversation()` al crear un pedido o un recordatorio.

## Decisión
- Al crear bien un pedido (o los trozos de un pedido dividido) o un recordatorio (también al
  moverlo), el agente **no cierra**. Contesta con la tarjeta `[OK]` de siempre y añade
  «¿Algo más? Di salir para terminar.» (voz: «… ¿Algo más?»).
- El estado vuelve a `PP_WAITING_REQUEST` / `REM_WAITING_REQUEST` con el pedido o el
  recordatorio **vacío**. Así un «sí» de después no tiene nada que crear: aunque el LLM vuelva a
  proponer `PP_CREATE` o `REM_CREATE`, crear exige venir de `*_CONFIRM` (ya era así).
- **Clave nueva en `ModelParms`: `UltimoCreado`.** Solo la escribe y la lee el código; el LLM no
  la necesita.
  - Pienso: `{"Ids": ["501", ...], "Clave": <clave del pedido>}`.
  - Recordatorios: el `Reminder` creado, con su `ReminderId`.
  - `build_result` la arrastra de un turno al siguiente mientras la conversación siga abierta.
- Para qué sirve `UltimoCreado`:
  - Si el resumen nuevo es **igual** que lo último creado, avisa: «Ojo: es igual que el pedido
    501, que ya está creado.» (o «el #42»). Si después dice «sí», se crea: lo ha confirmado
    sabiéndolo.
  - Al salir dice lo que sí quedó creado: «Salgo. El pedido 501 está creado.», o, con otro a
    medias, «Salgo. Lo último no lo he pedido; el pedido 501 sí está creado.».
- «salir» sigue cerrando siempre. Si falla al crear, todo igual que antes.
- `should_end_conversation_after_create` devuelve `False` en los dos agentes.

## Por qué
- Las guías lo dejan a nuestra elección («decidir si sigue o cierra»:
  `PedidoPienso/GUIA_PEDIDO_PIENSO.md`, `Recordatorios/GUIA_RECORDATORIOS.md`).
- Si se cierra, la frase siguiente la vuelve a repartir Brain (F2-09): «¿Qué es el Robledal?» o
  «¿Cuántos pedidos tengo?» se las queda él y contesta genérico. Abierto, las contesta el agente.
- Encadenar dos pedidos o dos alarmas seguidas ya no obliga a volver a abrir el agente.
- El riesgo es crear dos veces lo mismo por un «sí» de más. Se evita vaciando el estado y con
  el aviso «Ojo: es igual que…».

## Qué cambia para los demás
- Pruebas del reloj: P02 y R02 de `docs/PRUEBAS_RELOJ.md` ya no cierran.
- Tests: `tests/test_no_cerrar_tras_crear.py`. Los que comprobaban el cierre
  (`test_conversaciones_reloj`, `test_dividir`, `test_f2_02_dividido_a_medias`,
  `test_pedidos_creados` y `test_recordatorios`) ahora comprueban que sigue abierta.
- Si alguien quiere volver a cerrar: `should_end_conversation_after_create` → `True`.
