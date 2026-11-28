# 05 — Matching: de la voz del granjero al código oficial

Archivo: `PedidoPienso/matching.py` (Héctor). Tests: `tests/test_matching.py` (con los datos
reales de `docs/datos/`). Cubre la **regla obligatoria 7**.

## 1. El problema

El granjero habla y la transcripción llega con el lenguaje de la calle y con errores:

| Lo que dice | Lo que necesita Brain |
|---|---|
| «granja nueve», «la nueve», «los olivos», «la de Huesca» | `0009` |
| «ce ce treinta y uno», «crecimiento treinta y uno», «cc31» | `CC-31` |
| «silo dos», «el 2», «el segundo» | `2` |

La regla 7 pide identificar el valor oficial y, **si hay varios candidatos o ninguno fiable,
preguntar**. Nunca elegir por el usuario. Los endpoints y la creación del pedido solo reciben
códigos oficiales.

## 2. Por qué lo hace el código y no el LLM

- El LLM no tiene la lista de granjas, piensos y silos de Brain: se inventaría códigos.
- Pasarle todas las listas en cada mensaje haría el prompt enorme y seguiría pudiendo
  equivocarse sin avisar.
- El código, con los datos reales, puede **medir** cómo de seguro está y preguntar cuando duda.

Por eso el prompt le dice al LLM que copie granja, pienso y silo **tal cual**, y el agente
llama a `matching` con las listas ya descargadas de Brain.

## 3. Contrato

Funciones puras (no llaman a Brain):

```python
resolver_granja(texto, farms)    # farms   = get_farms()["farms"]
resolver_pienso(texto, piensos)  # piensos = get_piensos()["piensos"]
resolver_silo(texto, silos)      # silos   = get_farm_silos(granja)["silos"]
```

Todas devuelven:

```python
{"estado": "ok" | "varios" | "ninguno",
 "valor": "0009" | None,
 "candidatos": [{"valor": "0009", "texto": "0009 - Los Olivos"}]}
```

- `ok` → un único candidato fiable; `valor` es el código oficial.
- `varios` → hay que preguntar entre `candidatos`. También se devuelve con **un solo**
  candidato si es poco fiable, para que el usuario lo confirme.
- `ninguno` → nada parecido.

El agente, con `varios`, pregunta «¿Qué granja: A o B?» y guarda los candidatos en
`ModelParms["Pendiente"]`; con `ninguno`, dice «No encuentro la granja "X". ¿Cuál es?».

## 4. Cómo funciona por dentro

### Normalización (`_analizar`)
1. Minúsculas y sin tildes; letras y cifras separadas («cc31» → «cc», «31»).
2. **Números en letra a cifras**: «treinta y uno» → 31, «veintiuno» → 21, «cero nueve» → 09,
   ordinales («segundo» → 2).
3. **Letras deletreadas**: la voz dice «ce», «ele», «eme» → c, l, m; las letras sueltas
   seguidas se juntan («ce ce» → «cc»). Así «ce ce veintiuno» → «cc» + 21.
4. Se quitan las **palabras de relleno** («granja», «pienso», «silo», «la», «el», «de»,
   «kilos», «quiero», «pon»…).
5. Resultado: una lista de palabras útiles y una lista de números.

### Puntuación
- Similitud de palabras con `difflib.SequenceMatcher` (librería estándar: **sin dependencias
  nuevas**). Una palabra «casa» si se parece al menos un 75 % («lactancia» ~ «lactación»).
- Puntuación de texto = 60 % de las palabras del usuario que casan + 40 % de las palabras
  del candidato que quedan cubiertas.
- Una palabra que existe **exacta** en algún candidato no cuenta como «parecida» en otro: si
  existe «starter», «starter» no casa con «prestarter».

### Decisión (`_decidir`)
- Por debajo de **0,6** un candidato no cuenta.
- Para dar un candidato por bueno (`ok`) necesita al menos **0,7** y no tener a nadie a menos
  de **0,1** de distancia (empate → `varios`).

### Granja
- Número dicho: casa con el código (`int("0009") == 9`).
- Palabras: casan con el **nombre** y, como extra, con la **localidad** («la de Huesca» → la
  granja de Huesca).
- Si dice número **y** nombre: si coinciden, seguro; si se contradicen («la 9, los
  almendros»), se pregunta por ambas.
- Las palabras que no se parecen a ninguna granja se ignoran como ruido («con 6000 kilos»).

### Pienso
- Se separa el código en letras y número (`CC-31` → «cc», 31) y se compara con la descripción
  («Crecimiento engorde»).
- Número y texto: si el número coincide, puntúa alto; si no, muy bajo.
- El mismo código aparece varias veces en el catálogo (uno por etapa): se cuenta una vez.

### Silo
- Se compara el número dicho con el identificador del silo. «silo 2 y 3» da dos candidatos
  perfectos → `varios` (se pregunta). Otros números de la frase («6000 kilos») no molestan
  porque solo cuentan los que son silos de esa granja.

## 5. Ejemplos comprobados con datos reales

- «los olivos» → `0009`. «los almendros» → `0001`.
- «ce ce veintiuno» → `CC-21`. «crecimiento treinta y uno» → `CC-31`. «prestarter» → `CC-21`.
- «silo dos» → `2`.

## 6. La elección del lote

Para elegir lote cuando hay varios activos no se usa `matching.py` sino un resolvedor
mínimo dentro del agente (`_stub_resolver`), que basta porque los candidatos son pocos
códigos cortos («02», «03») y el usuario dice «el 3», «el dos» o «el 03».
