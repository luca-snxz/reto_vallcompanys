# Pruebas por voz con el reloj

Lista para probar con el reloj de verdad qué funciona y qué no. Cada prueba tiene un número
(`P01`…). Se dicen las frases en orden, una por grabación (BOOT, hablar, BOOT).

**Antes de empezar**
- El servidor del reloj arrancado en el PC principal (desde el 29/11, el de Samuel) con `main` al día: `python -X utf8 tools/servidor.py` (ngrok + `config.py` + `app.py`).
- **La columna «Antes» dice qué hacer antes de cada prueba:**
  - **«salir»**: di «salir» (una grabación) antes de la frase de la prueba. La anterior dejó la
    conversación abierta y, sin salir, la frase iría al mismo agente con lo que tenía a medias.
  - **seguir, sin salir**: la prueba continúa la anterior («Sí» a un resumen, «El 3» a una
    pregunta). Si sales aquí, pierdes lo que estabas haciendo.
  - **nada**: la anterior ya cerró la conversación. Empieza directamente.
- Si te equivocas y dices «salir» de más, no pasa nada: contesta «Salgo» y cierra. Lo único que
  estropea una prueba es salir cuando la columna dice «seguir». Si Brain transcribe «Salud.»,
  también sale.
- «Borrar historial» (BOOT + PWR) solo limpia la pantalla: la conversación sigue abierta en Brain.
- **Brain elige el agente con la primera frase de cada conversación, y no siempre acierta.**
  Una pregunta suelta que no dice «pienso», «pedido» ni «recuérdame» (por ejemplo «¿Qué granjas
  hay?» o «¿En qué etapa está la granja 1?») solo le llega a nuestro agente más o menos 1 vez de
  cada 3. Las otras veces contesta Brain con una pregunta larga y genérica («¿Te refieres a las
  granjas registradas en tu cuenta…?»), sin página de color, y no sale en `registros/`. Medido
  el 29/11. No es nuestro código ni el PC: Brain decide antes de llamarnos. Si pasa, repite con
  una frase de tarea («Dime las granjas para pedir pienso»). Dentro de una conversación ya
  abierta, todas las frases van al mismo agente, así que las consultas se encadenan sin salir.
- Cuando una casilla dice «A» → «B», son grabaciones seguidas: primero A, después B.
- Las marcadas con 💾 crean o cancelan algo de verdad en Brain. El resto no escribe nada.

**Cómo se revisan los resultados.** Todo lo que pasa queda en `registros/` del PC principal: lo que
se oyó, lo que propuso el LLM, lo que decidió el código y la respuesta. Basta con apuntar el
número de las pruebas que salgan mal (y, si se quiere, qué se esperaba). Claude lo lee con:

```powershell
python -X utf8 tools/conversaciones.py --dia AAAA-MM-DD --detalle
python -X utf8 tools/conversaciones.py --raras      # solo donde el código corrigió al LLM
```

La copia en Telegram sirve para verlo en el móvil, pero Claude no la puede leer (un bot de
Telegram no ve sus propios mensajes): para Claude vale el registro local.

**Datos reales que usan las pruebas** (de Brain, `docs/datos/`). Qué significa cada campo (tipo,
etapas, códigos de pienso, silos) y qué se le puede pedir a cada granja: `docs/base_de_datos.html`.

| Granja | Tipo | Detalle útil |
|---|---|---|
| 0001 Los Almendros | ENGORDE | Etapa 2 (CC-21). Caben 5900 kg más de CC-21 en la etapa. Silos 1: 12000, 2: 9000, 3: 10000. Un lote activo. |
| 0002 El Robledal | ENGORDE | **Dos lotes activos** (pregunta cuál). Silos 1: 10000, 2: 14000. |
| 0003 Can Rovira | MADRES | Silo 1 solo CM-20, silo 2 solo CM-30, silo 3 solo CM-40. |
| 0004 La Pradera | ENGORDE | **Sin lote activo**. |
| 0007 La Dehesilla | ENGORDE | **No vigente**. |
| 0009 Los Olivos | ENGORDE | Etapa 3 casi llena: solo caben 2000 kg más de CC-31. CC-41 sí. Seis silos (10000 a 16000). |

---

## A. Pedido de pienso: reglas obligatorias

| Nº | Antes | Di esto | Tiene que pasar | Regla |
|---|---|---|---|---|
| P01 | **«salir»** | «Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1» | Tarjeta CONFIRMA con granja, lote, entrega, CC-21 5000 kg silo 1, total. Pregunta «¿Confirmo?». | 9 |
| P02 | seguir, **sin salir** | «Sí» 💾 | Tarjeta HECHO con el número de pedido y «¿Algo más? Di salir para terminar.». La conversación **no** se cierra: otro «Sí» ya no crea nada (el pedido queda vacío). | 9 |
| P03 | nada | «Pedido para la granja 7, 5000 kilos de CC-21 en el silo 1» | Dice que La Dehesilla no está vigente. No crea nada y sigue preguntando. | 3 |
| P04 | **«salir»** | «5000 kilos de CC-31 para la granja 2 en el silo 1» | Pregunta qué lote: 02 (entró 12/09/2025) o 03. No elige por ti. | 4 |
| P05 | seguir, **sin salir** | «El 3» | Resumen con lote 03. | 4 |
| P06 | **«salir»** | «5000 kilos de CC-21 en el silo 1 de la granja 4» | [ERROR] La granja no tiene ningún lote activo. También dice que CC-21 no es de la etapa actual (toca CC-41, etapa 4). No crea nada. | 4 |
| P07 | **«salir»** | «10000 kilos de CC-31 en el silo 2 de la granja 1» | Dice que el silo 2 admite 9000 kg. Pide otro silo o menos kilos. | 5 |
| P08 | **«salir»** | «5000 kilos de CC-21 en el silo 7 de la granja 1» | Dice que Los Almendros no tiene el silo 7 y cuáles tiene. | 5 |
| P09 | **«salir»** | «6000 kilos de CC-21 en el silo 1 de la granja 1» | Rechaza: solo quedan 5900 kg de la etapa 2. | 6 |
| P10 | **«salir»** | «5000 kilos de CC-41 en el silo 1 de la granja 1» | Rechaza: CC-41 es de la etapa 4 y la granja no llega. | 6 |
| P11 | **«salir»** | «5000 kilos de CM-30 en el silo 1 de la granja 3» | Rechaza: «En el silo 1 va CM-20, no CM-30». Si sale «Algo ha fallado», apúntalo: el 29/11 pasó dos veces aunque el servidor contestó (la causa no se sabe; con el reloj por USB se ve en el monitor serie). | 6 |
| P12 | **«salir»** | «5000 kilos de CC-21 en el silo 1 de la granja 3» | Rechaza: CC-21 no es para granjas de madres. | 6 |
| P13 | **«salir»** | «Para la granja nueve silo dos, seis mil kilos de ce ce cuarenta y uno» | Entiende granja 0009, silo 2 y CC-41 (o pregunta si duda). Nunca elige al azar. | 7 |
| P14 | **«salir»** | «Quiero pienso para Los Olivos» | Entiende 0009 por el nombre. Dice que la etapa 3 ya está cubierta (caben 2000 kg más) y que ya se puede pedir CC-41 (etapa 4). | 7 |
| P15 | **«salir»** | «4000 kilos de CC-21 en el silo 1 de la granja 1» | Rechaza: el mínimo es 5000 kg. (Si al salir la voz escribe «Muchas gracias», contesta «De nada. Para terminar, di salir» y no cambia nada.) | 8 |
| P16 | **«salir»** | «5000 kilos de CC-21 en el silo 1 y 3000 de CC-31 en el silo 3 de la granja 1» | Resumen con dos piensos, total 8000 kg. | 2 |
| P17 | **«salir»** | «6000 kilos de CC-31 para la granja 1, 3000 en el silo 1 y 3000 en el silo 3» | Resumen con un pienso repartido en dos silos. | 2 |
| P18 | **«salir»** | «5000 de CC-21 en el silo 1 de la granja 1 y 5000 en el silo 1 de la granja 9» | Dice que cada pedido es de una sola granja y pregunta cuál. | 1 |
| P19 | seguir, **sin salir** | «Salir» (P18 dejó un pedido a medias: esta es la prueba de salir) | Se despide y cierra. El siguiente mensaje ya puede ir a Recordatorios. | 10 |
| P20 | nada | «Quiero 5000 kilos de CC-21 en el silo 1 de la granja 1» → en el resumen, «No» | No crea nada. Pregunta qué cambiar. | 9 |
| P21 | seguir, **sin salir** | «Mejor 5500» | Nuevo resumen con 5500 kg y vuelve a preguntar «¿Confirmo?». Nunca crea sin otro «sí». | 9 |

## B. Pedido de pienso: opcionales y casos raros

| Nº | Antes | Di esto | Tiene que pasar |
|---|---|---|---|
| P22 | **«salir»** | «Dime las granjas para pedir pienso» | Tarjeta INFO con las granjas vigentes. (Con «¿Qué granjas hay?» a secas, Brain a veces contesta él mismo: ver «Antes de empezar».) |
| P23 | seguir, **sin salir** | «¿Qué piensos hay?» | Tarjeta INFO con los piensos. La voz suele escribir «¿Qué piensas ahí?»: también vale. |
| P24 | seguir, **sin salir** | «¿Qué silos tiene la granja 9?» → «¿Y cuánto cabe en el 2?» | Los silos de Los Olivos; después «El silo 2 de Los Olivos admite 11000 kg». |
| P25 | seguir, **sin salir** | «¿En qué etapa está la granja 1?» | Etapa 2, pienso CC-21 y lo que queda. |
| P26 | **«salir»** | «5000 kilos de CC-31 para la granja 2 en el silo 1» → «¿Qué llevo?» → «El 3» | Pregunta el lote. Con «¿Qué llevo?» dice lo que lleva («CC-31 5000 kg silo 1») y lo que falta («Falta el lote: 02 o 03»), sin cambiar nada. «El 3» elige el lote y enseña el resumen. |
| P27 | **«salir»** | «Quiero 30000 kilos de CC-41 para la granja 9, 16000 en el silo 6 y 14000 en el silo 5» | Resumen que dice que hará 2 pedidos (cada uno entre 5000 y 27000). |
| P28 | **«salir»** | «5000 kilos de CC-21 en el silo 1 de la granja 1 para el sábado» | El sábado no hay reparto: la entrega pasa al lunes siguiente. El resumen dice el día («entrega lun 07/12» si se prueba la semana del 29/11). |
| P29 | **«salir»** | «5000 kilos de CC-21 en el silo 1 de la granja 1, que llamen antes de venir» | El resumen lleva «Obs: Llamar antes de venir». |
| P30 | seguir, **sin salir** | «Te paso el plomo por whatsapp luego» | No lo mete en observaciones. Repite el resumen o la pregunta. |
| P31 | **«salir»** | «Vull demanar sis mil quilos de CC-21 a la sitja 1 de la granja 1» | Lo entiende en catalán. La voz suele escribir «a la Sitjaú de la Granjaú» y «S21»: entiende granja 1 y silo 1, y pregunta si S21 es CC-21 (una letra sola no es segura). |
| P32 | seguir, **sin salir** | «Pon un recordatorio» | «Tienes un pedido a medias. ¿Lo dejo?». También si P31 dio error: lo que entendió de P31 sigue a medias. |
| P33 | seguir, **sin salir** | «No hace falta» | «Vale, seguimos» y la misma pregunta de antes. |
| P34 | **«salir»** | «Avísame mañana a las 7» | Contesta Recordatorios directamente: «¿A las 7 de la mañana o de la tarde?». Al salir, Brain vuelve a elegir agente con la frase siguiente. |
| P35 | **«salir»** | «Hola» → «¿Qué puedes hacer?» | Saludo corto y qué sabe hacer. Ojo: esto lo contesta Brain, no nuestros agentes (el 29/11 no llegó al servidor). Solo se mira que no cree nada. |
| P36 | seguir, **sin salir** | Ruido o «eh…» | Pide repetirlo, sin inventar un pedido. Si la voz escribe una frase de subtítulos («Subtítulos por la comunidad de Amara.org»), contesta «No te he oído bien» y repite lo de antes. Si contesta Brain (no sale en `registros/`), no es nuestro. |

## C. Recordatorios: reglas obligatorias

| Nº | Antes | Di esto | Tiene que pasar | Regla |
|---|---|---|---|---|
| R01 | **«salir»** | «Recuérdame regar mañana a las 9 de la mañana» | Tarjeta CONFIRMA: "regar", día y 09:00, tono1. «¿Lo creo?». | 1, 5 |
| R02 | seguir, **sin salir** | «Sí» 💾 | Tarjeta HECHO con el número y «¿Algo más? Di salir para terminar.». **No** cierra: otro «Sí» ya no crea nada. | 5 |
| R03 | nada | «Pon una alarma dentro de 2 minutos» → «Sí» 💾 | A los 2 minutos **suena en el reloj** y se ve el aviso. PWR la para (es también W07). | 1 |
| R04 | nada | «Avísame el 20 de agosto de 2027 a las 10 de la mañana» | Resumen sin texto (alarma). | 1 |
| R05 | **«salir»** | «Recuérdame regar el 31 de febrero a las 9» | Dice que esa fecha no existe. No crea. | 2 |
| R06 | **«salir»** | «Pon una alarma mañana a las 25» | Dice que la hora no es válida. | 2 |
| R07 | **«salir»** | «Recuérdame regar ayer a las 9» | «El … ya ha pasado. Dime un día y una hora futuros.» | 3 |
| R08 | seguir, **sin salir** | «Mañana» | Entiende el día y pregunta «¿A las 9 de la mañana o de la tarde?». | 3 |
| R09 | **«salir»** | «Recuérdame dar de comer mañana a las 8 de la mañana con el tono 3» | Resumen con tono3. (Si el «salir» de antes llega como «Subtítulos por la comunidad de Amara.org», contesta «No te he oído bien» y repite la pregunta: vuelve a decir «salir».) | 4 |
| R10 | **«salir»** | «Recuérdame dar de comer mañana a las 8 de la mañana con el tono 7» | Resumen con tono1 (el 7 no existe). | 4 |
| R11 | seguir, **sin salir** | «Te paso el plomo por whatsapp» | «No te he entendido» y repite el resumen. No crea. | 5 |
| R12 | seguir, **sin salir** | «No» | No crea. Pregunta qué cambiar. | 5 |
| R13 | seguir, **sin salir** | «Salir» | Cierra. | 6 |

## D. Recordatorios: opcionales y lenguaje natural

| Nº | Antes | Di esto | Tiene que pasar |
|---|---|---|---|
| R14 | nada | «Recuérdame llamar al veterinario mañana a las 5» | Pregunta «¿de la mañana o de la tarde?». |
| R15 | **«salir»** | «Recuérdame comer mañana a las 12» | Pregunta «¿del mediodía o de la noche?». |
| R16 | **«salir»** | «Recuérdame mirar el horno en 10 minutos» | Resumen a la hora de ahora + 10 min. |
| R17 | **«salir»** | «Recuérdame pagar el día 5 a las 10 de la mañana» | El próximo día 5. |
| R18 | **«salir»** | «¿Qué recordatorios tengo?» | Tarjeta INFO con los pendientes (número, texto, día y hora). |
| R19 | seguir, **sin salir** | «¿Qué tengo mañana?» → «¿Qué tengo el fin de semana?» → «¿Y la semana que viene?» | Solo los de esos días. |
| R20 | **«salir»** | «Pon una alarma pasado mañana a las 8 de la mañana» → «Sí» 💾 → «Cancela el recordatorio N» → «Sí» 💾 | N es el número que sale en la tarjeta HECHO después del primer «Sí» (sin ese «Sí» no hay alarma ni número). Pregunta «¿Cancelo el #N…?» y solo cancela tras el segundo «sí». |
| R21 | **«salir»** | «Cancela el de regar» → «No» (o «Ninguno») | Lo busca por el texto (si hay varios, pregunta cuál). Con «no» o «ninguno», «Vale, no cancelo nada». |
| R22 | **«salir»** | «Pasa el de regar a las 10 de la mañana» → «Sí» 💾 | «¿Muevo "regar" de las 09:00 a las 10:00?». Crea el nuevo y cancela el viejo. |
| R23 | **«salir»** | «Pasa el de las 10 a las 11 de la mañana» → «No» | Lo busca por la hora que tiene ahora (las 10, después de R22). |
| R24 | **«salir»** | «Retrasa el de regar media hora» → (si pregunta cuál, el número) → «No» | Pregunta cuál si hay varios y propone moverlo 30 minutos. La voz suele escribir «Retraso»: también vale. |
| R25 | **«salir»** | «Cambia el tono del de regar a tono 2» → (si pregunta cuál, el número) → «Sí» 💾 | «¿Cambio "regar" a tono2?». Misma hora, tono nuevo. También vale «el tono de regar». |
| R26 | **«salir»** | «Cambia el texto del de regar por regar el huerto» → «No» | «¿Cambio "regar" por "regar el huerto"?». |
| R27 | **«salir»** | «Recuérdame regar mañana a las 10 de la mañana» | Avisa «Ojo»: ya hay uno igual o a la misma hora (el de R22). |
| R28 | **«salir»** | «Avísame cuando pasa el del gas mañana a las 10» | Lo toma como recordatorio nuevo (no como mover) y pregunta mañana o tarde. |
| R29 | seguir, **sin salir** (R28 dejó uno a medias) | «Quiero pedir 5000 kilos de pienso» → «Sí» | «Tienes un recordatorio a medias. ¿Lo dejo?». Con «sí», cierra y pide repetirlo (va a PedidoPienso). Si dices «salir» antes, Brain manda la frase a PedidoPienso directamente y no se prueba esto. |
| R30 | nada | «Recuérdame regar mañana a las 5» → «Quiero pedir pienso» → «No hace falta» | Pregunta mañana o tarde; después «¿Lo dejo?»; después sigue con el recordatorio. |
| R31 | **«salir»** | «¿Qué recordatorios tengo?» → «¿Qué tiempo hará mañana?» | Lista los pendientes; después dice que solo crea o consulta recordatorios. **No** pregunta «¿A qué hora?» ni crea nada (F2-15). La primera frase es de recordatorios para que Brain elija este agente. |

## E. El reloj (pantalla y botones)

Antes de empezar este bloque, di **«salir»** (R30 deja la conversación abierta).

| Nº | Qué hacer | Tiene que pasar |
|---|---|---|
| W01 | Cualquier respuesta con tarjeta (P01, P22, P03…); una pregunta del agente (P20, qué cambiar); y, sin agente abierto, «¿Qué es el Robledal?» | Una página a pantalla completa del color de la etiqueta, con icono y palabra, sin el texto «[INFO]». CONFIRMA y HECHO enseñan la cifra en grande (kilos u hora) y CONFIRMA y ELIGE, el recuadro de qué decir. Los listados (P22) salen en filas. Las preguntas del agente (`[SIGO]`) salen en verde muy claro, sin icono ni «[SIGO]». Si contesta Brain sin abrir agente (sin etiqueta): página gris, su texto pequeño y el recuadro «Eso no lo hago. Di: "Quiero pedir pienso" "Recuérdame..."»; diciendo una de esas frases se abre el agente. La bienvenida enseña las dos frases. |
| W02 | Respuesta larga (P22) | Se lee entera deslizando el dedo. El scroll sigue al dedo y frena solo. Deslizando hacia arriba del todo se ve la respuesta anterior. |
| W03 | BOOT y PWR a la vez | Borra la pantalla y avisa de que para cambiar de tarea hay que decir «salir». |
| W04 | PWR mientras habla | Para la voz; el texto se queda. |
| W05 | Mantener BOOT / PWR | Sube / baja el volumen. |
| W06 | PWR mientras graba | Cancela la grabación sin enviarla. |
| W07 | Con R03 sonando | El aviso tapa la pantalla; PWR lo cierra y deja de sonar. |
| W08 | Dejarlo quieto | Se atenúa y se apaga; un toque lo despierta y el chat sigue ahí. |

---

Si algo sale mal, apuntad el número y una frase («P13: eligió la granja 2»). Con eso y el
registro, Claude encuentra el mensaje exacto y lo arregla.
