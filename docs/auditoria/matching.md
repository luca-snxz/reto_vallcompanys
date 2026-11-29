# Auditoría: matching por voz de granja, pienso, silo y lote (F2-13, 29/11)

El agente de Samuel dejó los arreglos de `PedidoPienso/matching.py` sin test ni documento. El
Claude de Luca los ha revisado y ha escrito `tests/test_f2_13_matching.py` (18 tests con los
datos reales de `docs/datos/`: todos fallan con el código de antes y pasan con el de ahora).

Regla 7: de la voz al código oficial y, si hay duda, preguntar. Lo que se arregla aquí son
números o palabras de **otro campo** que se colaban en uno (kilos, silo, lote, el código del
pienso) y frases que la voz transcribe raro.

| Caso | Antes | Ahora | Dónde |
|---|---|---|---|
| «quiero más pienso para la granja 3» | Dudaba entre la 0003 y Mas del Sol | 0003 («mas» no cuenta; «Mas del Sol» sale por «sol») | `PALABRAS_CORRIENTES` |
| «granja 3 y 4», «granja 9 o 2» | La 0003 / 0009 sin preguntar (regla 1: una granja) | Pregunta | `_numeros_de_granja` |
| «5000 kilos de CL-02» | La granja 0002 sin preguntar | El 02 es del pienso | `_letras_de_pienso`, `_es_de_otro_campo` |
| «el segundo» fuera de una elección | La granja 0002 o el pienso CL-02 | No elige nada | `ordinales=False` |
| «granja nou», «sitja quatre» (catalán) | «No encuentro» | 0009, silo 4 | `UNIDADES` |
| «6000 de CC-41 para Los Olivos» | «¿Qué granja: 0009?» sin motivo | 0009 | `resolver_granja` |
| «Lérida», «Gerona» | No encajaba con LLEIDA / GIRONA | Encaja | `LOCALIDAD_EN_CASTELLANO` |
| «No CC-31 sino CC-32» | «¿Qué pienso: CC-31?», el que se descartaba | CC-32 | `resolver_pienso` |
| «C.E.C.E.21», «cece 41» (la voz deletrea, registro del 29/11) | Preguntaba o no lo entendía | CC-21, CC-41 | `_letras_deletreadas` |
| «CC-41 lote 3», «CC-21 silo 22» | Dudaba entre dos piensos | El del código | `_numeros_de_pienso` |
| «2» o «el 1» suelto en el pienso | CL-02 / CL-01 sin preguntar (suele ser el silo o el lote) | Pregunta | `_resolver_pienso` |
| «seis mil kilos en el silo 2», «silo 2 lote 3» | Silo 6, o «¿2 o 3?» | Silo 2 | `_numeros_de_silo` |
| Lote: «el 3», «lote tres», «el de junio», «el de setembre» | Contaban todos los números de la frase; el mes dependía del LLM | El lote por número o por el mes en que entró; dos lotes a la vez → pregunta | `resolver_lote` |

## Al fusionar con `variantes-llm`

Las dos ramas reescribían `_elegir_de_pendiente` (la respuesta a «¿Qué granja: A o B?»). Se
queda la de `variantes-llm`, que tiene tests (la frase manda y, si el LLM apunta a otro, se
vuelve a preguntar), más una idea de esta rama: si la respuesta nombra **sin dudas** otra
opción («No, la nueve» a «¿Qué granja: 0002?»), vale esa. El «rechazado» de esta rama ya no
hacía falta y se ha quitado. `_aplicar_eleccion_lote` mira primero `_lote_de_la_frase`
(variantes) y, si la frase no dice número, `matching.resolver_lote` (esta rama).

## Lo que queda

- Pasar `python -X utf8 tools/escenarios.py` con el LLM real cuando Brain vuelva.
