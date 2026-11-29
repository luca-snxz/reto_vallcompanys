# Auditoría: el mismo mensaje, el mismo resultado (F2-13, 29/11)

Qué se ha mirado: casos en que PedidoPienso hacía cosas distintas según **cómo rellenaba el LLM
el JSON** para la misma frase del granjero (como C2 y la línea vieja de Can Rovira en F2-12).
El agente de Samuel lo dejó con código y tests pero sin este documento; lo ha escrito el Claude
de Luca al fusionarlo, a partir del código y de `tests/test_f2_13_variantes_llm.py`.

Principio: manda la **frase del granjero**, leída por el código; el JSON del LLM solo ayuda.
Si la frase no deja claro qué elige, se vuelve a preguntar (regla 7). Nada se crea sin el «sí»
al resumen (regla 9).

| Caso (de dónde sale) | Antes | Ahora | Dónde | Test |
|---|---|---|---|---|
| «¿Qué granja: 0002?» → «No» o «¿Cómo?» (banco C2) | El LLM copiaba el código del estado y se daba por elegida | Solo elige la frase: «sí» (si hay un candidato), «la segunda», el nombre. Si el LLM apunta a uno que la frase no elige, se pregunta otra vez | `_elegir_de_pendiente`, `_candidato_de_la_frase` | `EleccionDeCandidatoTest` |
| «¿Qué lote? 02 o 03» → «El 2», «el segundo», «el tercero» (P04/P05, C9) | Según el `LoteGranja` del LLM salía un lote u otro | El lote sale de la frase; los números de silo o de kilos no cuentan. «El tercero, dos» o «el quinto» → se pregunta otra vez | `_aplicar_eleccion_lote`, `_lote_de_la_frase` | `EleccionDeLoteTest` |
| Lote escrito «lote 3», «Lote 03», «tres», «Lote 03 (entró…)» (C3/C4) | Volvía a preguntar el lote que se acababa de decir | Todos son «03» | `_codigo_lote` | `LoteEscritoDeOtraFormaTest` |
| Observaciones «Ninguna», «N/A», «-» (P01) | Salía «Obs: Ninguna.» y se mandaba a Brain | Sin observaciones | `_OBS_VACIAS` | `ObservacionesDeRellenoTest` |
| Fecha 2026-12-05 o 05/12/2026 en vez de YYYYMMDD (P28) | «No entiendo la fecha de entrega» | Se pasa a YYYYMMDD | `_fecha_entrega` | `FechaEnOtroFormatoTest` |
| Kilos «5,000», «5 toneladas», «5.000 kilitos» (registro 03:47) | 5 kg, o volvía a preguntar | 5000 kg | `_parse_kilos`, `_UNIDAD_KILOS` | `KilosEnOtroFormatoTest` |
| «No» solo al resumen (P20) | El LLM a veces vaciaba líneas, granja o el pedido entero: se perdía | El pedido se queda; «¿Qué quieres cambiar?». «No, el silo 3» sí cambia | `_solo_niega` | `NoAlResumenTest` |
| «Sí» al resumen con `PP_INFO_PEDIDO` del LLM (P02) | Unas veces creaba y otras repetía el resumen | Un «sí» al resumen crea (es el «sí» que detecta el código, no el estado del LLM). Una pregunta no crea | `si_al_resumen` en `validateResponse` | `SiConEstadoDeConsultaTest` |
| «¿Qué silos tiene la granja 9?» a mitad de pedido (P24, P25) | Con `PP_CAPTURE` el LLM cambiaba la granja del pedido y salía un error de etapa | Consulta de silos (o de etapa); el pedido no cambia. Con kilos es un pedido, no consulta | `_pide_consulta` | `ConsultaConEstadoDeCapturaTest` |
| «5.000 kilos de CC31 para el número 2» (reloj, 03:24) | El LLM ponía «número 2» en el silo y quedaba puesto sin decir «silo» | Un silo que sale de «número N» / «para el N» sin la palabra silo se quita y se pregunta | `_silo_sin_decir_silo` | `NumeroDeGranjaComoSiloTest` |
| «Van en el silo 1» tras «5000 kilos de CC-21» (C5) | El LLM creaba otra línea suelta y salía «¿Qué pienso quieres?» | Una línea sin pienso y otra con pienso que se completan se juntan; dos repartos de verdad no | `_juntar_dato_suelto` | `DatoSueltoEnOtraLineaTest` |

## Lo que queda

- Pasar `python -X utf8 tools/escenarios.py` con el LLM real cuando Brain vuelva (29/11 a las
  04:34 daba 502): el agente lo dejó sin pasar.
