# 03 — Agente PedidoPienso: máquina de estados

Archivos: `PedidoPienso/PedidoPiensoAgent.py` (lógica) y `PedidoPienso/PedidoPiensoPrompt.py`
(prompt). Responsable: Luca. Usa `matching.py` (Héctor), `validaciones.py` (Samuel) y
`opcionales.py` (Héctor).

## 1. El JSON del agente

El estado que viaja entre mensajes (y que el LLM tiene que devolver con la misma estructura):

```json
{
  "ModelName": "PedidoPienso",
  "ModelParms": {
    "Pedido": [
      {
        "Granja": "0009",
        "FechaPedido": "20261130",
        "LoteGranja": "04",
        "Lineas": [
          { "Pienso": "CC-31",
            "LineasPienso": [ { "Kilos": "6000", "Silo": "1" }, { "Kilos": "4000", "Silo": "2" } ] }
        ],
        "Observaciones": ""
      }
    ],
    "Estado": "PP_CONFIRM",
    "Validado": "Si",
    "PedidoValidado": { "...": "copia exacta del pedido enseñado en el resumen" },
    "Pendiente": { "campo": "LoteGranja", "candidatos": [ { "valor": "02", "texto": "Lote 02" } ] }
  },
  "Message_text": "Granja 0009 Los Olivos, lote 04, entrega 30/11. CC-31: 6000 kg silo 1, 4000 kg silo 2. Total 10000 kg. ¿Confirmo?",
  "Message_voice": "Pedido de 10000 kilos para Los Olivos. ¿Lo confirmo?"
}
```

- `Pedido` es una lista (la organización la define así), pero normalmente tiene **un solo**
  elemento: una granja por pedido.
- Cada pienso es un elemento de `Lineas`; si un pienso va a varios silos, tiene varias
  entradas en `LineasPienso` (regla 2).
- `PedidoValidado` y `Pendiente` son claves nuestras (ver más abajo).

## 2. Estados

| Estado | Significado |
|---|---|
| `PP_WAITING_REQUEST` | Saludo o petición todavía poco clara. |
| `PP_CAPTURE` | El usuario está dando o corrigiendo datos; falta algo o algo está mal. |
| `PP_CONFIRM` | Pedido completo **y validado**; se enseña el resumen y se espera el «sí». |
| `PP_CREATE` | El usuario ha confirmado ese resumen: se crea el pedido en Brain. |
| `PP_INFO_FARMS` / `PP_INFO_SILOS` / `PP_INFO_PROGRAM` / `PP_INFO_PEDIDO` | Consultas (opcional): solo leen datos, nunca crean. |
| `PP_EXIT` | Salir: se cierra la conversación. |

Regla común: un dato erróneo o incompleto → seguir en `PP_CAPTURE` y pedir la corrección
(nunca cerrar ni crear). Solo se pasa a `PP_CONFIRM` con datos válidos, y solo a `PP_CREATE`
si el usuario confirma ese resumen.

## 3. El prompt: qué le pedimos al LLM

`PedidoPiensoPrompt.py` le dice al LLM que su único trabajo es devolver el mismo JSON
actualizado. Las instrucciones importantes:

- **Conservar** lo que ya había y cambiar solo lo que diga el usuario.
- Copiar granja, pienso y silo **tal cual los dice el usuario** («los olivos», «granja 9»,
  «crecimiento 31», «silo dos»). **No traducir a códigos**: eso lo hace el código, con datos
  reales. Si ya hay un código oficial en el estado previo, dejarlo.
- Kilos solo con cifras («6 mil» → «6000»).
- Si cambia una cantidad o un silo, modificar esa línea (no duplicar).
- `FechaPedido` solo si el usuario dice una fecha (formato `YYYYMMDD`); si no, la calcula el
  backend.
- Si hay `Pendiente` con candidatos, el usuario está eligiendo: poner el `valor` elegido.
- No borrar claves extra de `ModelParms`. `Validado` siempre `"No"`: lo decide el backend.
- Proponer un estado, y mensajes cortos para la pantalla (máx. ~120 caracteres) y la voz.
  No decir nunca que el pedido está creado o validado.

¿Por qué el LLM no traduce a códigos? Porque no tiene los datos de Brain y se inventaría
códigos plausibles. Con el texto original, el matching del código puede decidir con datos
reales y **preguntar** si hay dudas (regla 7).

## 4. `validateResponse()` paso a paso

Es el método que decide el estado real. En orden:

1. **Normalizar la respuesta del LLM** (`_normalizar_respuesta`). Si no es un diccionario,
   se parte del estado previo. Se fuerza `ModelName`, se convierte `Pedido` en lista, se
   limpian los campos (todo a texto), se arregla el caso en que el LLM pone `Kilos`/`Silo`
   directamente en la línea, y un estado desconocido pasa a `PP_CAPTURE` o
   `PP_WAITING_REQUEST`. Se **descartan** `Validado`, `Pendiente` y `PedidoValidado` del LLM:
   esas claves se leen siempre del estado previo.
2. **Salir (regla 10)**. Si el LLM propone `PP_EXIT` **o** el código detecta que el usuario
   quiere salir, se marca la acción «exit». El código detecta la salida cuando la frase solo
   tiene palabras de salir («salir», «cancelar», «terminar», «adiós», «déjalo»…) y relleno
   («quiero», «el pedido», «por favor»…). Así «cancela el pedido» sale, pero «cancela la línea
   del silo 2» no (eso es una corrección y la gestiona el LLM).
3. **Consultas**. Si el LLM propone un `PP_INFO_*`, se marca la acción «info» y no se toca el
   pedido.
4. **Atajo del «sí» (regla 9)**. Si el estado previo era `PP_CONFIRM`, hay `PedidoValidado`
   guardado y el usuario dice algo afirmativo de una lista cerrada («sí», «vale», «confirmo»,
   «adelante», «correcto», «de acuerdo»…), se crea **exactamente `PedidoValidado`**, aunque el
   LLM haya cambiado algo del JSON por error. Antes de crear se vuelve a validar.
5. **Sin datos todavía**. Si no hay ni granja ni líneas: si el LLM dice que es un saludo, vale
   su mensaje; si no, se pregunta «¿Para qué granja es el pedido de pienso?».
6. **Una sola granja (regla 1)**. Si llegan varios pedidos con granjas distintas, se pide que
   elija una. Si son de la misma granja, se juntan sus líneas en un pedido.
7. **Preparar el pedido** (`_preparar_pedido`, ver punto 5). Pasa los textos a códigos
   oficiales y pregunta el siguiente dato que falte. Si algo falta, se lanza internamente
   `_PedidoNoListo` con la pregunta, y el agente se queda en `PP_CAPTURE` con lo que ya se ha
   resuelto (así el siguiente mensaje parte de los códigos ya encontrados).
8. **¿Sigue siendo el mismo resumen?** Si venimos de `PP_CONFIRM`, se compara el pedido actual
   con `PedidoValidado` en una forma canónica (`_canon`: granja, lote, fecha, observaciones y
   líneas ordenadas). Si es el mismo y el usuario dice «no», «espera», «cambia»… → «Vale. ¿Qué
   quieres cambiar?» en `PP_CAPTURE`. Si es el mismo y el LLM propone `PP_CREATE` sin negación
   → crear. Si ha cambiado algo → se revalida y se enseña un **resumen nuevo**.
9. **Elección de lote pendiente**. Si se había preguntado por el lote, se traduce «el 3», «el
   segundo»… a uno de los lotes ofrecidos.
10. **Validar (`validatePedido`)** con las reglas de negocio de `validaciones.py`:
    - Si hay que preguntar algo (varios lotes activos) → `PP_CAPTURE`, se guarda
      `Pendiente = {"campo": "LoteGranja", "candidatos": [...]}` y se pregunta.
    - Si hay errores → `PP_CAPTURE` con los dos primeros errores y «¿Qué cambio?».
    - Si todo está bien → `PP_CONFIRM`, `Validado = "Si"`, se guarda el pedido normalizado en
      `PedidoValidado` y se enseña el resumen.

## 5. `_preparar_pedido`: de lo dicho a códigos oficiales

Va pidiendo los datos en orden, uno cada vez (mensajes cortos para el reloj):

1. **Granja**. Sin granja → «¿Para qué granja es el pedido?». Con texto, se resuelve con
   `matching.resolver_granja` contra **todas** las granjas (también las no vigentes, para poder
   decir «no está vigente» en lugar de «no la encuentro»).
   - `ok` → código oficial («0009»).
   - `varios` → «¿Qué granja: 0002 - El Robledal o 0009 - Los Olivos?» y se guardan los
     candidatos en `Pendiente`.
   - `ninguno` → «No encuentro la granja "X". ¿Cuál es?».
2. **Granja vigente**. Si la granja está dada de baja se dice ya («La granja 0007 no está
   vigente»), antes de pedir el pienso.
3. **Mensaje de la granja (opcional 5)**. Si aún no hay líneas, se responde por ejemplo «Los
   Almendros: etapa 2, pienso CC-21, pendiente 2900 kg. ¿Qué pienso quieres?».
4. **Pienso** de cada línea, con `matching.resolver_pienso` contra el catálogo.
5. **Kilos y silo** de cada reparto: se interpretan los kilos («6000», «6.000», «6 mil»); 0 o
   negativos se rechazan; el silo se resuelve con `matching.resolver_silo` contra los silos de
   esa granja.
6. **Fecha de entrega (opcional 6)**: si el usuario no dijo fecha, se calcula con el corte de
   las 13:00; si la dijo, se ajusta (ver fuente 06).

## 6. `processResponse()`: los efectos

- **exit** → «Pedido cancelado. Hasta luego.» y `end_conversation()`.
- **info** → `handle_info_state(estado)` (consultas, ver abajo).
- **create** → comprueba otra vez que el estado es `PP_CREATE`, `Validado = "Si"` y que hay
  `PedidoValidado`; si no, vuelve a `PP_CAPTURE` («Falta revisar el pedido»). Después llama a
  `createPedido(PedidoValidado)`:
  - Aplana `Lineas → LineasPienso` en `lines = [{"pienso", "kilos", "silo"}]` con kilos
    numéricos.
  - Llama a `brain_api["create_pedido"](granja, fecha_pedido, lote_granja, lines,
    metadata={"origen": "reloj", "agente": "PedidoPienso"}, observaciones)`.
  - Si Brain falla o no devuelve `pedido_id`, **no se anuncia éxito**: se vuelve a
    `PP_CONFIRM` con «No he podido crear el pedido. ¿Lo intento otra vez?».
  - Si va bien: «Pedido 25 creado. 10000 kg» y se **cierra la conversación**
    (`should_end_conversation_after_create` devuelve `True`). Cerrar evita que un «sí»
    repetido cree el pedido dos veces y devuelve el reloj al selector de agentes.
- Cualquier otro caso (capturando, confirmando) → no se crea nada.

## 7. Consultas (`handle_info_state`, opcional 1)

Nunca cambian ni crean el pedido. Al acabar se sigue donde se estaba (`PP_CAPTURE` si había un
pedido a medias, `PP_WAITING_REQUEST` si no):

- `PP_INFO_FARMS` → lista de granjas vigentes («0001 Los Almendros; 0002 El Robledal; …»).
- `PP_INFO_SILOS` → silos de la granja del pedido o de la que acaba de decir, con capacidad.
- `PP_INFO_PROGRAM` → mensaje de la granja + programa (en ENGORDE «E2 CC-21 12700/25000 kg»).
- `PP_INFO_PEDIDO` → si había un resumen pendiente de confirmar, se vuelve a enseñar y se
  sigue esperando el «sí»; si no, «Aún no hay un pedido completo».

## 8. Manejo de errores

- Fallo de Brain al preparar o validar → «No puedo consultar los datos ahora. Repítemelo en un
  momento.» y se sigue en `PP_CAPTURE`. Nunca se rompe la conversación ni se crea nada.
- Fallo al crear → se vuelve a `PP_CONFIRM` para reintentar.
- Las excepciones se registran en el log (`logger.exception`) para depurar.

## 9. Stubs de integración

El agente importa `validaciones` y `matching` con un import opcional: si el módulo no existía
todavía (al principio del hackathon), usaba unos **stubs** mínimos que había dentro del propio
agente. Así Luca pudo programar y probar la máquina de estados antes de que Samuel y Héctor
terminaran sus partes, y en cuanto los módulos llegaron a `main` se empezaron a usar solos.
Hoy los dos módulos existen y los stubs ya no se usan, salvo `_stub_resolver`, que sirve para
interpretar la elección de lote («el 3»).

## 10. Ejemplo de conversación

Con los datos reales de la granja 0001 Los Almendros (ENGORDE, lote activo 03; etapa 2 con
`Prevista` 12000 y `Real` 9100, desvíos del 25 %; silos 1 = 12000 kg y 2 = 9000 kg). El
número del pedido y la fecha de entrega son ilustrativos.

```text
tú> quiero pedir pienso para los almendros
reloj> Los Almendros: etapa 2, pienso CC-21, pendiente 2900 kg. ¿Qué pienso quieres?
tú> 7000 kilos de ce ce veintiuno en el silo uno y 4000 de crecimiento treinta y uno en el silo dos
reloj> Etapa 2: solo quedan 5900 kg hasta el maximo. ¿Qué cambio?
       (máximo etapa 2 = 12000 × 1,25 = 15000; 9100 + 7000 = 16100 > 15000)
tú> mejor 3000 de ce ce veintiuno
reloj> Granja 0001 Los Almendros, lote 03, entrega 30/11. CC-21: 3000 kg silo 1. CC-31: 4000 kg silo 2. Total 7000 kg. ¿Confirmo?
       (etapa 2: 12100 ≤ 15000; ya supera el mínimo de 9000, así que se permite pedir
        etapa 3; total entre 5000 y 27000; el único lote activo, 03, se rellena solo)
tú> sí
reloj> Pedido 27 creado. 7000 kg        (y se cierra la conversación)
```

Fíjate en que «ce ce veintiuno» → CC-21 y «crecimiento treinta y uno» → CC-31 los resuelve el
matching, y que el usuario solo corrige la cantidad que falla: el resto del pedido se conserva.
