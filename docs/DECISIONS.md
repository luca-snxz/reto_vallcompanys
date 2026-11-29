# Decisiones compartidas

> **Desde el 28/11 (noche), las decisiones nuevas van en `docs/decisiones/`, un archivo por
> decisión** (ver `docs/decisiones/README.md`). Este archivo queda como historial; sigue
> valiendo salvo lo que una decisión nueva sustituya.

Decisiones que afectan a todo el equipo (stack, estructura, APIs, formatos de datos).
Añade nuevas al principio. No borres las antiguas; si cambian, añade una nueva que la sustituya.

<!-- Formato:
## AAAA-MM-DD: Título
- Quién: usuario
- Decisión: …
- Por qué: …
-->

## 2026-11-28: Tarjetas del reloj (rama `hector-ux-reloj`)
- Quién: RecklessCat55 (Héctor, vía Claude)
- Decisión:
  - `reply` puede empezar por una etiqueta: `[INFO]`, `[ELIGE]`, `[CONFIRMA]`, `[OK]` o `[ERROR]`.
    `watch_ui.cpp` la quita y pinta la respuesta como tarjeta a todo el ancho, con una banda
    de color, icono y palabra (INFO, ELIGE, BORRADOR, HECHO, REVISA). Sin etiqueta, o con una
    desconocida, se ve la burbuja de siempre.
  - `voice_reply` nunca lleva la etiqueta, y tampoco se guarda en `Message_text` del estado:
    la pone `build_result()`. Así el LLM no la ve ni la copia.
  - Cada agente elige la tarjeta en `set_message(texto, voz, tarjeta)`. Helper común:
    `PedidoPienso/tarjetas.py` (Recordatorios lo importa de ahí). En Recordatorios, si no se
    dice ninguna y el estado es `REM_CONFIRM`, sale `[CONFIRMA]`.
  - En el reloj, los kilos se enseñan con punto de miles («10.000 kg»; solo cifras seguidas de
    «kg») y la barra de reposo dice «Pulsa y suelta BOOT» (mantener BOOT sube el volumen).
  - Textos: lotes con fecha de entrada («02 (entró 12/09/2025) o 03 (…)»), «¿qué llevo?» repite
    el resumen, se entienden «d'acord», «endavant», «vinga», «sortir», «prou», «deixa-ho», y el
    resumen de un recordatorio lleva el día de la semana («dom 29/11/2026»).
- Por qué: investigación UX del reloj para granjeros (vista cansada, guantes, ruido, catalán).
  [Documento](https://claude.ai/artifact/D2jMquEJoD98nJo7KEAm5P),
  [pantallas](https://claude.ai/artifact/1uVNwZ8Z6Nxdfcc4m6jEXq) y maqueta en
  `docs/maqueta/reloj.html`.
- Se mantiene el tema claro de Luca en `watch_ui.cpp`: la investigación proponía fondo negro,
  pero el tema claro ya está probado en el reloj. Si se quiere cambiar, lo decide Luca.
- Afecta a: Luca (`PedidoPiensoAgent.py`, prompt, `watch_ui.cpp`), Eric (`ReminderAgent.py`).

## 2026-11-28: Mover o posponer un recordatorio que ya existe (clave `PendienteMover`)
- Quién: epl1185 (Eric, vía Claude)
- Decisión:
  - «Pasa el de regar a las 10», «retrasa el de vacunar media hora», «adelántalo una hora»,
    «mueve el 14 al viernes». Lo reconoce el código (verbo de mover + cuál), no el LLM. Cuál:
    por número o por texto; si encajan varios, pregunta «¿Cuál muevo?» (nunca elige él).
  - Brain no tiene «modificar»: tras el «sí» se comprueba que el viejo sigue pendiente, se
    **crea el nuevo** y **solo si se ha creado** se cancela el viejo. Si falla la creación no
    se cancela nada (un «sí» lo reintenta); si falla la cancelación se avisa con los dos
    números y no se reintenta (crearía un tercero).
  - Clave nueva `PendienteMover` en `ModelParms`: id, texto, `scheduled_at` y tono del viejo,
    y `Fecha` / `Hora` nuevas cuando ya se ha preguntado («¿Muevo…?», estado `REM_CONFIRM`,
    `Validado` "Si"). Para elegir entre varios: `{"elegir": [ids], "frase"}`. `Reminder` se
    queda vacío mientras se mueve. Sin estados nuevos.
  - «A las 10» sin mañana/tarde: la más cercana a la hora que tenía (la pregunta enseña la
    hora en 24 h). Lo que no se dice se queda: «al lunes» mantiene la hora; «a las 10», el día.
  - «Cambia el de las 9 a las 10» con un recordatorio a medias es corregir ese, no mover otro
    (y con verbo de cambio, «de las X a las Y» vale la Y).
- Por qué: funcionalidad 3 de las ideas de mejora. Tests sin red en
  `tests/test_recordatorios.py` (`TestMover`, con un Brain falso que apunta el orden).

## 2026-11-28: Cambiar de agente desde Recordatorios, y el resumen solo cambia si se dice
- Quién: epl1185 (Eric, vía Claude)
- Decisión (R1 de `tools/escenarios.py`):
  - Si la frase dicha a Recordatorios habla de pienso, piensos, «kilos de», granja o silo, y no
    lleva recuérdame / avísame / alarma / recordatorio (ni es «cancela el de…» o habla del
    texto del aviso), el código cierra la conversación y pide repetir la frase para que Brain
    la dé a PedidoPienso. Lo decide el código, no el LLM.
  - Con un recordatorio a medias, antes pregunta «¿Lo dejo?». Misma clave que PedidoPienso:
    `CambioAgente` en `ModelParms` guarda el estado de antes. «Sí» / «déjalo» / «salir» ->
    cierra sin crear; «no» -> vuelve al estado de antes tal cual (también al resumen, y el
    «sí» siguiente crea); otra cosa -> sigue el recordatorio con esa frase. Mientras pregunta
    el estado es `REM_CAPTURE`: un «sí» a «¿Lo dejo?» nunca crea.
- Decisión (R6): en `REM_CONFIRM`, una frase sin fecha, hora, tono ni cambio de texto claro
  («que diga…», «cambia el texto…», «mejor…», «recuérdame…») no toca el recordatorio
  validado, aunque el LLM lo cambie: se repite el resumen con «No te he entendido.». Y solo
  un «sí» reconocido por el código crea (antes bastaba con que el LLM propusiera
  `REM_CREATE` si el recordatorio no cambiaba). Se aceptan más formas de decir que sí
  («ponlo», «genial», «pues sí», «me parece bien»).
- Por qué: los dos fallaban con el LLM real (`tools/escenarios.py --filtro R`). Cada uno tiene
  tests sin red que fallan sin el arreglo (`tests/test_recordatorios.py`, `TestOtroAgente` y
  `TestResumenSinCambios`).

## 2026-11-28: Matching y errores de la voz del reloj real (`matching.py`)
- Quién: luca-snxz (vía Claude), sobre el módulo de RecklessCat55 (Héctor)
- Decisión (solo `PedidoPienso/matching.py`, mismo contrato `ok|varios|ninguno`):
  - **Granja:** si solo decide el número y la frase trae otro número que no es de ninguna
    granja («34.300 germans jakesa colomé cb número 2»), sale `varios` con la 0002 para que el
    agente pregunte (regla 7). Los números seguidos de «kilos», «kg», «mil», «toneladas» son
    cantidades y no cuentan como código («granja 9 con seis mil kilos» ya no ofrece la 0006).
  - El punto de los miles se quita en todos los resolvers: «34.300» es 34300, no 34 y 300.
  - **Silo:** «siglo» vale como «silo», y tras silo/siglo se leen números romanos
    («siglo XIII» = 13, que en la 0002 no existe). Un romano solo («II», «el XIII») también
    vale, porque el LLM a veces quita el «siglo». Dentro de otra frase no («lo que vi»).
  - **Pienso:** la voz cambia «CC» por «GC» («GC 31», «ge ce veintiuno»): se corrige a CC-xx
    (igual GM → CM, GL → CL), pero siempre como `varios` para que el usuario lo confirme.
  - **Pienso con alternativa:** «GC 33, si es que hay, si no, 31»: si lo primero existe, es
    ese; si no existe, se propone la alternativa (CC-31) como `varios`, nunca `ok`.
- Por qué: fallos vistos en los registros del reloj real. Tests en `tests/test_matching.py`
  (`VozRelojTest`), que fallan con el código anterior.
- Ojo: con el LLM real (`tools/chat.py`) el campo `Pienso` llega como «GC 33» sin el
  «si no, 31», y la granja como «germans jakesa colomé» sin el número. El matching ya lo
  entiende si le llega la frase entera; que llegue depende del prompt o del agente.
## 2026-11-28: Historial del reloj en Telegram (opcional)
- Quién: luca-snxz (Luca, vía Claude)
- Decisión: nuevo `historial_telegram.py` en la raíz (lo usan los dos agentes, por eso no va
  dentro de una carpeta). `build_result()` de `PedidoPiensoAgent` y de `ReminderAgent`
  llama a `historial_telegram.registrar(...)`: manda a un chat de Telegram lo que dijo el
  granjero y lo que contestamos. En Recordatorios (de Eric) solo son esas dos líneas.
- Seguridad: no hace nada sin `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en `.env` (añadido a
  `.gitignore`); solo envía desde `python app.py` (los tests, `tools/chat.py` y los
  escenarios no, salvo `TELEGRAM_HISTORIAL=1`); envía en un hilo aparte con timeout de 5 s
  y un fallo de Telegram nunca cambia la respuesta al reloj. Configuración:
  `python tools/telegram_setup.py TU_TOKEN`.
- Por qué Telegram y no WhatsApp: VallChat es de Vall Companys y no tiene API para nosotros;
  la API de WhatsApp Business pide cuenta de empresa y número verificado.
- Formato: sin emojis ni códigos internos. Aviso al empezar cada conversación; lo que dice el
  granjero sale como «Tú» y la respuesta como «Asistente», enlazada a ese mensaje (un bot
  no puede escribir en nombre de la persona). Debajo, el paso en palabras («Esperando que
  confirmes el pedido») y una ficha del pedido o del recordatorio solo cuando sus datos
  cambian. Solo suena el móvil al crear algo. Si Telegram pide esperar (429) se reintenta, y
  si no entiende el HTML se manda en texto plano.

## 2026-11-28: Cambiar de agente desde PedidoPienso, y mensajes que dan pistas
- Quién: luca-snxz (Luca, vía Claude)
- Contexto: en el reloj, «quiero poner un recordatorio» dicho a PedidoPienso seguía con el
  pedido. Brain solo elige agente al empezar la conversación (`GUIA_PARTICIPANTES.md`,
  «Conversación y cambio de agente»), y «borrar historial» en el reloj solo borra los
  bocadillos de la pantalla: la conversación en Brain sigue abierta.
- Decisión:
  - Si la frase habla de recordatorio, alarma, avísame o despiértame, el código cierra la
    conversación (aunque el LLM diga otra cosa) y pide repetir la frase, para que Brain se
    la dé a Recordatorios. Si hay un pedido a medias, antes pregunta «¿Lo dejo?». La
    clave nueva `CambioAgente` de `ModelParms` guarda el estado de antes: con «no» se vuelve
    a él tal cual (también al resumen, y el «sí» siguiente crea); si contesta otra cosa,
    se sigue el pedido. Mientras se pregunta, el estado es `PP_CAPTURE`: un «sí» a «¿Lo
    dejo?» nunca crea el pedido.
  - Granja que no se encuentra dos veces seguidas: la segunda vez se enseña la lista de
    granjas vigentes (`Pendiente` con `no_encontrada`, sin candidatos para que «la octava»
    no se lea como posición). Silo que no existe: se dice qué silos tiene la granja.
  - Error de etapa de engorde: se añade qué pienso toca ahora («Ahora toca CC-21 (etapa
    2).»). Si el granjero insiste y sale el mismo error, se le dice que esa regla no se
    puede saltar.
  - Pregunta de otro tema a mitad de pedido («¿cómo se insemina una vaca?»): si no cambia el
    pedido y no tiene números ni palabras de pedido, se avisa y se repite la pregunta.
  - Prompt: un dato suelto («van en el silo 1») se guarda en una línea sin pienso.
  - Palabras que detectan un recordatorio: recordatorio, recuérdame, que me recuerdes,
    recordar, alarma, alerta, aviso, avísame, despiértame, temporizador. «Avisa» no, porque
    «que avise el camionero» es una observación del pedido.
  - Prompt: granja y pienso se copian enteros, con la alternativa («GC 33, si no, 31») y el
    número junto al nombre, para que el matching (PR #32) pueda preguntar bien.
- Por qué: los fallos salen de los registros del reloj del 28/11. Cada uno tiene un test
  que falla sin el arreglo (`tests/test_conversaciones_reloj.py`) y un escenario contra el
  LLM real (`tools/escenarios.py`, nunca escribe en Brain).
- Pendiente: lo mismo en Recordatorios («quiero pedir 5000 kilos de pienso»), que es de
  Eric. Para la demo, decir «salir» antes de cambiar de tarea sigue siendo lo más claro.

## 2026-11-28: Arreglos de la auditoría de bugs (rama `hector-arreglos-auditoria`)
- Quién: RecklessCat55 (Héctor, vía Claude)
- Decisión (PedidoPienso):
  - **Regla 4:** si la granja cambia y el `LoteGranja` es el que venía del mensaje anterior,
    se vacía (salvo que el usuario diga «lote» en ese mensaje). Antes la 0002 (lotes 02 y 03)
    se quedaba con el 03 de la 0001 sin preguntar. `Pendiente` de lotes guarda también la
    `granja` para la que se ofrecieron.
  - **Consultas:** `PP_INFO_*` no cambian el pedido en curso; la granja consultada se busca
    primero en la frase del usuario. Solo sin pedido en curso se queda la consultada.
  - **Estado nuevo `PP_INFO_PIENSOS`** (opcional 1 pide consultar también piensos). El código
    lo reconoce aunque el LLM proponga captura («¿qué piensos hay?»).
    `opcionales.piensos_de_granja`.
  - Un «no» con `PP_EXIT` del LLM no cierra (lo que ya decía la PR #13; en PedidoPienso solo
    dependía del prompt).
  - Respuesta a «¿Qué granja: A o B?»: se busca primero entre esos candidatos y los ordinales
    («la segunda», «el último») son la posición (`matching.indice_ordinal`), no un código.
  - `_parse_kilos` usa `validaciones.a_kilos` («6000.0» = 6000, antes 60000).
    `validar_lote` acepta «3» como «03». El silo se comprueba antes que los kilos.
- Decisión (Recordatorios, encima de lo de Eric de la PR #29): hora corregida («a las 9, no, mejor a las 10»), hora
  suelta («5») pregunta mañana/tarde, medianoche repetida no suma otro día, «para» solo
  frena si es «para», tras cancelar se sale de `REM_CANCEL` (y un fallo se puede reintentar),
  «cancela este recordatorio» a medias = salir, «y cuarto» / «tres cuartos» en el tiempo
  relativo. Sin claves ni estados nuevos.
- Alarmas sin texto: otra alarma ese día a otra hora se sigue avisando (lo decidió Eric y
  tiene test), pero el mensaje dice «a otra hora» y pregunta «¿La pongo también?» en vez de
  «¿Creo otro igual?». A la misma hora sigue siendo duplicado.
- Por qué: auditoría del 2026-11-28; cada bug tiene un test que falla sin el arreglo
  (`tests/test_auditoria_pienso.py`, `tests/test_auditoria_recordatorios.py`). Probado
  también con el LLM real (`tools/chat.py`, sin crear nada).

## 2026-11-28: Cada trozo de un pedido dividido cumple el programa por sí solo
- Quién: luca-snxz (vía Claude), con el fallo que encontró Samuraky (Samuel)
- Decisión:
  - `opcionales.dividir_pedido` reparte en proporción: cada trozo lleva su parte de cada línea
    (pienso y silo), con enteros, y siempre da los mismos trozos para el mismo pedido.
  - `validaciones._dividir` valida además el programa de cada trozo por separado. Si alguno no
    cumple, se rechaza el pedido: «Partido en 2 pedidos, cada uno tiene que cumplir el programa
    por si solo. Faltan … kg de etapa …».
  - La clave de cada trozo en `PedidosCreados` lleva su posición («1/3 …»).
- Por qué: la regla opcional 2 pide que *cada* pedido generado cumpla todas las obligatorias.
  Antes los trozos se cortaban en el orden de las líneas y, si el granjero decía primero el
  pienso de la etapa siguiente, un trozo podía llevar solo ese pienso y no llegar al mínimo de
  la etapa actual. Leemos la regla al pie de la letra: cada trozo se compara con el `Real` de
  Brain, sin contar los trozos anteriores. Lo de la clave: dos trozos pueden ser iguales
  (60000 kg en un silo son 3 de 20000) y, al reintentar tras un fallo a medias, el segundo se
  daba por creado con el número del primero.
- Tests: `tests/test_dividir_etapas.py` (fallan los 3 con el código anterior).

## 2026-11-28: `docs/plan.html` borrado
- Quién: luca-snxz (vía Claude)
- Decisión: se borra `docs/plan.html`, el plan visual del principio (PR #2).
- Por qué: se quedó en el primer reparto y ya no cuadraba con nada. Lo que vale ahora está en
  `README.md`, en este archivo y en `docs/tareas/`.

## 2026-11-28: Una duda en la frase frena la creación (PR #22)
- Quién: luca-snxz (vía Claude), a raíz de la revisión de Eric
- Decisión: en PedidoPienso, `_usuario_niega` mira la frase entera. Si aparece «no»,
  «espera», «todavía», «un momento», «aún no»… no se crea el pedido aunque el LLM diga
  `PP_CREATE`; se vuelve a `PP_CAPTURE` y se pregunta qué cambiar.
- Por qué: antes solo se miraba la primera palabra y «vale, no, espera» podía crear el pedido.
  Frenar sin motivo solo cuesta una pregunta más; crear sin querer no tiene arreglo.

## 2026-11-28: `docs/notebooklm/` fuera del repo (PR #21)
- Quién: RecklessCat55 (Héctor)
- Decisión: la documentación para NotebookLM que entró con la PR #19 se quita con la #21.
- Por qué: es material de estudio personal de Héctor y no hace falta en la entrega.

## 2026-11-28: `PedidosCreados` se conserva en todos los mensajes (PR #20)
- Quién: luca-snxz (vía Claude)
- Decisión: `validateResponse` copia `PedidosCreados` del estado anterior en cada mensaje,
  también cuando el usuario hace una consulta o dice «no». El resumen avisa: «Ya está creado
  el pedido 31». Sustituye el «Límite conocido» de la entrada de dividir pedidos.
- Por qué: tras un fallo a medias, un «no» antes de reintentar perdía la lista y el trozo que
  ya existía se creaba otra vez (45000 kg en vez de 30000).

## 2026-11-28: Un «no» al resumen no cierra la conversación (PR #13)
- Quién: epl1185 (Eric) y luca-snxz
- Decisión: en los dos agentes, un «no» suelto al resumen pregunta qué hay que cambiar y la
  conversación sigue en `*_CAPTURE`. Solo «salir», «cancelar», «terminar» o «no, cancela»
  la cierran con `end_conversation()`.
- Por qué: quien dice «no» a un resumen casi siempre quiere corregir algo, no irse.

## 2026-11-28: Un día sin mes es la próxima vez que llega ese día (PR #13 y #14)
- Quién: epl1185 (Eric) en Recordatorios, RecklessCat55 (Héctor) en la fecha de entrega
- Decisión: «el día 12» dicho el 28/11 es el 12/12. Si el día ya ha pasado este mes, es el del
  mes siguiente que lo tenga (`fechas.proximo_dia`, `opcionales.fecha_desde_dia`).
- Por qué: es lo que entiende cualquiera. Con «este mes» la fecha ya habría pasado y habría
  que rechazarla.

## 2026-11-28: Entrega pedida en fin de semana, al lunes y sin preguntar
- Quién: RecklessCat55 (Héctor) y luca-snxz
- Decisión: si el granjero pide la entrega un sábado o un domingo, se pasa al lunes, o al martes
  si pide a partir de las 13:00 (`opcionales.ajustar_fecha`). No se le pregunta: la fecha sale
  en el resumen y la puede cambiar antes de confirmar.
- Por qué: en el reloj cada pregunta de más cansa, y el resumen ya le enseña la fecha.

## 2026-11-28: Cerrar la conversación después de crear (SUSTITUIDA)
> Sustituida el 29/11 por `docs/decisiones/2026-11-29-no-cerrar-tras-crear.md`: ya no se cierra.

- Quién: luca-snxz y epl1185
- Decisión: en los dos agentes, al crear el pedido o el recordatorio se llama a
  `end_conversation()` (`should_end_conversation_after_create` devuelve `True`). Si Brain falla,
  no se cierra ni se anuncia nada: el estado vuelve a `*_CONFIRM` y se pregunta si se reintenta.
- Por qué: así un «sí» repetido nunca crea dos veces lo mismo y el reloj vuelve al selector de
  agentes.

## 2026-11-28: Comillas rectas en los mensajes del reloj
- Quién: epl1185 (Eric) y Samuraky (Samuel)
- Decisión: los textos que van al reloj usan comillas rectas ("regar"), nunca « ». En
  Recordatorios, `texto_para_reloj()` cambia también las que ponga el LLM.
- Por qué: `watch_ui.cpp` no tiene esos caracteres y los pinta como `?`.

## 2026-11-28: Claves extra en `ModelParms` para recordar entre mensajes
- Quién: luca-snxz y epl1185 (anotado por luca-snxz vía Claude)
- Decisión: además de lo que trae la plantilla, `ModelParms` puede llevar:
  - PedidoPienso: `PedidoValidado` (el pedido tal como se validó y salió en el resumen; al
    confirmar se crea ese y no lo que diga el LLM), `Pendiente` (pregunta abierta: candidatos de
    granja, pienso o silo, o el lote a elegir) y `PedidosCreados` (ver la entrada de dividir).
  - Recordatorios: `PendienteHora` (hora ambigua que espera «de la mañana» o «de la tarde») y
    `PendienteCancelar` (recordatorio que espera el sí para cancelarse).
  - Nunca dentro de `Pedido` ni de `Reminder`, para no romper la estructura de la guía.
- Por qué: Brain devuelve el `agent_state` tal cual en el siguiente mensaje, así que es el único
  sitio donde guardar algo entre mensajes. Los registros de `app.py` lo confirman; falta verlo
  con el reloj en una conversación con resumen.

## 2026-11-28: Dividir pedidos > 27000 kg, contrato y clave `PedidosCreados`
- Quién: RecklessCat55 (Héctor, vía Claude)
- Decisión:
  - `validaciones.validar_pedido(pedido, brain_api, dividir=True)` valida el pedido **entero**
    con todas las reglas menos el máximo de 27000 kg (silos y etapas con la suma total), lo
    divide con `opcionales.dividir_pedido` y comprueba que cada trozo tenga 5000-27000 kg.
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

## 2026-11-28: Quién hace los opcionales que quedan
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

## 2026-11-28: Entrega con un fork de la plantilla al final ⚠️ ACORDARSE AL ENTREGAR
- Quién: equipo (anotado por luca-snxz vía Claude)
- Decisión: seguimos trabajando en este repo privado. **Al final** se crea un fork público de
  https://github.com/Vallcompanys-IA/reto_vallcompanys, se sube allí todo nuestro trabajo
  (el contenido de `main`) y se entrega la URL de ese fork.
- Por qué: las bases piden un fork público y este repo no lo es. Resuelve el «Pendiente»
  de la entrada «Plantilla del reto importada como base».
- Antes de subir al fork: comprobar que `config.py` no lleva URL ni token de ngrok.

## 2026-11-28: Reparto por agentes (Opción A de PLAN.md)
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

## 2026-11-28: Servidor del reloj y pruebas sin reloj
- Quién: equipo (anotado por luca-snxz vía Claude)
- Decisión: **solo Luca** ejecuta `python app.py` con ngrok (es quien tiene el reloj `raton8`).
  Los demás **nunca** ejecutan `python app.py`: al arrancar registra su URL en Brain y le roba
  el reloj a Luca. Para probar se usa `python tools/chat.py PedidoPienso` (o `Recordatorios`),
  que llama al mismo `/agent` y al mismo LLM sin registrar nada.
- `config.py` del repo lleva ya `DEVICE_ID = "raton8"`. `PUBLIC_ENDPOINT_URL` se queda con
  el valor de plantilla (solo Luca pone su URL, en local, con `git update-index --skip-worktree config.py`).

## 2026-11-28: Contrato inicial entre bloques de PedidoPienso (ajustable en la mesa)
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

## 2026-11-28: Plantilla del reto importada como base
- Quién: luca-snxz (vía Claude)
- Decisión: se copió el contenido de https://github.com/Vallcompanys-IA/reto_vallcompanys
  (commit `0411a53`) en este repo, sin modificar ningún archivo de la plantilla.
- Por qué: es la base obligatoria del reto.
- Pendiente: las bases piden entregar un **fork público**. Este repo no es un fork.
  Hay que decidir si (a) se hace público este repo y se pregunta si vale, o
  (b) se crea un fork al final y se sube allí nuestro trabajo.
