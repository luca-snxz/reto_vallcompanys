# 04 — PedidoPienso: las 10 reglas obligatorias y cómo se aplican

Archivo principal: `PedidoPienso/validaciones.py` (Samuel). Tests:
`tests/test_validaciones.py`.

## 1. Diseño de `validaciones.py`

- **Funciones puras**: reciben datos ya descargados de Brain y no hacen llamadas. Así se
  prueban sin red, sin reloj y sin LLM. Solo `validar_pedido` llama a `brain_api[...]`.
- **Recibe códigos oficiales**: el matching ya está hecho antes (si llegara «los olivos»,
  diría que la granja no existe).
- **No modifica el pedido original**: devuelve una copia normalizada (kilos como `int`, silo
  `"02"` → `"2"`, lote rellenado si solo hay uno).
- **Mensajes cortos** para el reloj y sin comillas « » (el reloj no las dibuja).
- **Si Brain falla** (timeout, error 500…) → `ok = False` con «No puedo consultar los datos
  ahora. Prueba otra vez.». Nunca `ok = True` sin haber validado.

Contrato (acordado en `docs/DECISIONS.md`):

```python
validar_pedido(pedido, brain_api) -> {
    "ok": bool,                 # True solo si no hay errores NI pregunta pendiente
    "errores": [str],           # frases cortas para el reloj
    "pregunta": str | None,     # p. ej. "Hay 2 lotes activos: 02, 03. Cual quieres?"
    "lotes_candidatos": [str],
    "pedido_normalizado": dict,
}
```

`ok = False` con `errores` vacío y `pregunta` llena significa **hay que preguntar**, no es un
error.

## 2. Orden de las comprobaciones en `validar_pedido`

1. Si llega una lista con más de un pedido → «Solo se puede pedir para una granja cada vez.»
2. Falta la granja → error.
3. `get_farm(granja)`: si Brain responde **404** → «La granja X no existe.»; cualquier otro
   fallo → error de Brain (para no decirle a un granjero que su granja no existe cuando el
   problema es la conexión). Si `Vigente` es falso → «La granja X no está vigente.» y se para
   aquí: no tiene sentido mirar silos de una granja que no vale.
4. Lote (`validar_lote`).
5. Kilos (`validar_kilos`).
6. Silos y capacidad (`validar_silos`).
7. Catálogo según el circuito (`validar_catalogo`). Si un pienso falla aquí, no se valida su
   programa, para no dar dos errores por lo mismo.
8. Programa: `validar_programa_madres` o `validar_programa_engorde` según `TipoGranja`.

Se acumulan todos los errores (el agente enseña los dos primeros).

## 3. Las reglas una a una

### Regla 1 — Una sola granja por pedido
En el agente: si el LLM devuelve varios pedidos con granjas distintas, se pide que elija una;
si son de la misma granja, se juntan. En `validar_pedido`: una lista con más de un elemento es
un error.

### Regla 2 — Varios piensos y un pienso en varios silos
La estructura lo permite: cada pienso es una entrada de `Lineas` y cada reparto a un silo es
una entrada de `LineasPienso`. `iterar_lineas` aplana todo en tuplas `(pienso, silo, kilos)`
para validar.

### Regla 3 — Granja existente y vigente
Ver el punto 3 del orden. Además, el agente avisa de una granja no vigente justo al
reconocerla, antes de pedir el pienso.

### Regla 4 — Lote activo
`validar_lote` mira los lotes con `Estado = true`:
- Ninguno → «La granja no tiene ningún lote activo.» (rechazo).
- Uno → se rellena solo.
- Varios → **no elige**: devuelve `pregunta` y `lotes_candidatos`. El agente lo guarda en
  `Pendiente` y en el siguiente mensaje traduce «el 3» o «el segundo».
- Si el usuario dijo un lote activo, se acepta. Si dijo uno que no está activo, se rechaza
  aunque solo haya otro activo (no se cambia por él sin preguntar).

### Regla 5 — Silos y capacidades
`kilos_por_silo` **suma todas las líneas que van al mismo silo** (aunque sean piensos
distintos) y `validar_silos` comprueba que el silo es de la granja y que la suma no supera su
`Capacidad`. Ejemplo: silo 1 de 10000 kg con 6000 de CC-21 y 5000 de CC-22 → «Silo 1: 11000
kg superan su capacidad de 10000 kg.»

### Regla 6 — Programa según el circuito

**Catálogo** (`validar_catalogo`): en `get_piensos()`, un pienso con `Etapa` con valor es de
**ENGORDE** y uno con `Etapa = null` es de **MADRES**. No se mezclan: pedir un CM-30 en una
granja de engorde (o un CC-21 en una de madres) se rechaza.

**MADRES** (`validar_programa_madres`): no hay etapas. El programa asigna a cada silo el
pienso que admite. Cada línea tiene que llevar exactamente el pienso que el programa asigna a
su silo; si no: «El silo 2 no admite CM-40. Admite: CM-30.»

**ENGORDE** (`validar_programa_engorde`): el programa tiene una fila por etapa con `Pienso`,
`Prevista`, `Real`, `DesvioInf` y `Desvio`.

- **Etapa actual** = la etapa más alta con `Real > 0`; si todas tienen `Real = 0`, la etapa 1.
- **Mínimo para pasar de etapa** = `Prevista × (1 − DesvioInf / 100)`.
- **Máximo permitido en la etapa** = `Prevista × (1 + Desvio / 100)`.
- Los límites se aplican al **consumo proyectado**: `Real + kilos del pedido en esa etapa`
  (sumando todas sus líneas).
- Un pienso de una etapa **anterior** a la actual, o que no está en el programa → «este pienso
  no está disponible en la granja-etapa actual.»
- Para pedir pienso de una etapa **posterior**, la etapa anterior tiene que llegar a su mínimo
  contando lo que ya va en el mismo pedido. Si no: «Faltan N kg de etapa X para pedir etapa Y.»
- Si `Real + pedido` supera el máximo de la etapa: «Etapa X: solo quedan N kg hasta el máximo.»
- En la **última etapa** no se permite ningún pienso `Medicado` (CL-01, CL-02, CL-03).

Ejemplo de la guía oficial: `Prevista = 25000`, `DesvioInf = 25`, `Desvio = 40`.
- Mínimo = 25000 × 0,75 = **18750**; máximo = 25000 × 1,40 = **35000**.
- Con `Real = 12700` faltan 6050 kg para el mínimo. Si el pedido trae 5000 kg de esa etapa,
  aún faltan 1050 → no puede incluir pienso de la etapa siguiente. Con 6050 kg sí puede.
- Con `Real = 33000`, pedir 5000 kg más de esa etapa (38000 > 35000) se rechaza.

Con datos reales de Brain:
- **0001 Los Almendros**: etapa actual 2 (`Real` 9100 de `Prevista` 12000, desvíos 25 %).
  Mínimo 9000 (ya alcanzado, así que puede pedir CC-31 de etapa 3) y máximo 15000 (quedan
  5900 kg de CC-21). Pedir CL-02 (etapa 1) se rechaza por ser una etapa ya pasada.
- **0009 Los Olivos**: etapa actual 3 con `Real` 33000 y `Prevista` 25000 (ya pasada de la
  prevista). Máximo 35000 → solo caben 2000 kg más de CC-31. Para pedir CC-41 (etapa 4) ya
  tiene el mínimo de etapa 3 (18750).

Interpretación que tomamos (anotada para revisar): un pienso medicado se rechaza si su etapa
es la última del programa.

### Regla 7 — Matching de voz a códigos oficiales
La hace `matching.py` antes de validar (ver fuente 05). Si hay varios candidatos o ninguno
fiable, se pregunta. **Nunca se elige por el usuario.** A Brain y a `create_pedido` solo llegan
códigos oficiales.

### Regla 8 — Entre 5000 y 27000 kg
`validar_kilos`: cada línea tiene que ser un entero positivo (0, negativos, decimales o texto
no numérico son error) y el total tiene que estar entre **5000 y 27000 kg, ambos incluidos**.
Los kilos se leen como se escriben en España: en texto, el punto es separador de miles
(«6.000» = 6000) y la coma es decimal.

### Regla 9 — Confirmación antes de crear
En el agente (fuente 03): solo se crea en `PP_CREATE`, que solo se alcanza desde `PP_CONFIRM`
con un «sí» al **mismo** resumen (`PedidoValidado`). Si el usuario cambia algo, se revalida y
se enseña un resumen nuevo. Justo antes de crear se vuelve a validar.

### Regla 10 — Salir en cualquier momento
En el agente: palabras de salir detectadas por código o `PP_EXIT` del LLM →
`end_conversation()`, en cualquier estado.

## 4. Ante un rechazo

El enunciado pide explicar brevemente el motivo y pedir el dato a corregir, **sin cerrar el
agente ni crear el pedido**. Por eso todos los errores dejan el estado en `PP_CAPTURE` con un
mensaje del tipo «<motivo>. ¿Qué cambio?», y el pedido se conserva para que el usuario solo
corrija lo que falla.
