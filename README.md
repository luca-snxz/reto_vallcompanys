# Reto Vall Companys: pedidos de pienso y recordatorios desde un reloj

Lo hicimos cuatro personas en la HackEPS 2026. Un granjero habla a un reloj y le atienden dos
agentes: uno crea y consulta pedidos de pienso para su granja, el otro le pone alarmas y
recordatorios.

El reloj, el paso de voz a texto y de texto a voz, el LLM y la base de datos los pone la
organización, en un servidor que se llama Brain. Lo nuestro es la lógica de los dos agentes, en
Python, sobre la [plantilla del reto](https://github.com/Vallcompanys-IA/reto_vallcompanys).

**Para entenderlo todo de una vez:** `docs/guia_equipo.html` (se abre con doble clic). Las 10 + 6
reglas con su código, los opcionales, los extras, una conversación paso a paso y las preguntas
que nos pueden hacer.

## Cómo funciona

Cada frase del granjero hace este viaje:

```text
Reloj -> Brain -> ngrok -> app.py (Flask, /agent) -> Brain -> Reloj
```

`app.py` crea el agente con el estado de la conversación, manda la frase al LLM con nuestro
prompt y recibe un JSON con lo que el LLM ha entendido: granja, piensos, kilos, silos, fecha y
en qué paso cree que va la conversación. A partir de ahí manda nuestro código.

El LLM propone y el código decide. El LLM saca muy bien los datos de una frase hablada, pero a
veces se equivoca, y un `"Validado": "Si"` mal puesto no puede acabar en un camión de pienso
que nadie pidió. Por eso el código no se fía del JSON: busca la granja en Brain, comprueba el
lote, los silos, el programa de alimentación y los kilos, y decide él en qué estado sigue la
conversación. El pedido solo se crea cuando el granjero dice que sí a un resumen que ya está
validado. Si dice algo que suena a duda («vale, no, espera»), no se crea aunque el LLM diga que
sí.

Brain nos devuelve en cada mensaje el estado tal como lo dejamos. Lo aprovechamos para guardar
lo que no cabe en el JSON de la plantilla: el pedido validado que espera el sí
(`PedidoValidado`), una pregunta a medias (`Pendiente`, `PendienteHora`, `PendienteCancelar`)
y los trozos ya creados de un pedido grande (`PedidosCreados`).

## Pedidos de pienso

Está en `PedidoPienso/`. Antes de enseñar el resumen, el agente comprueba:

- que haya una sola granja, que exista y que esté vigente;
- el lote activo: si no hay ninguno, rechaza el pedido; si hay varios, pregunta cuál;
- que los silos sean de esa granja y que no se pase su capacidad, sumando todas las líneas que
  van al mismo silo;
- el programa de la granja: en las de madres, cada silo lleva el pienso que le toca; en las de
  engorde se calcula la etapa actual con sus mínimos y máximos, y en la última etapa no se
  admite pienso medicado;
- que el total esté entre 5000 y 27000 kg y que ninguna línea sea 0.

Un pedido puede llevar varios piensos y un mismo pienso puede repartirse entre varios silos.
Lo que el granjero dice de palabra («la granja nueve», «el silo dos») se traduce a los códigos
oficiales en `matching.py`. Si hay dos candidatos parecidos, o ninguno fiable, el agente
pregunta. Nunca elige por el granjero.

También hace cosas que el reto deja como opcionales:

- Contesta consultas sin crear nada: qué granjas hay, los silos de una granja, su programa o un
  pedido.
- Parte en pedidos iguales lo que pase de 27000 kg; 30000 kg salen como dos de 15000. Cada
  trozo lleva su parte de cada pienso y de cada silo. Primero valida el pedido entero, para que
  dos trozos que caben por separado no se pasen juntos, y después cada trozo por su cuenta, porque
  cada uno es un pedido de verdad y tiene que cumplir el programa. Si Brain crea uno y falla el
  otro, al reintentar no repite el que ya existe.
- Acepta piensos secundarios de engorde en la etapa en la que están, sin pasar de lo que le
  falta a esa etapa.
- Pone la fecha de entrega. Pedido antes de las 13:00, entrega al día siguiente; después, al
  otro. Si cae en fin de semana pasa al lunes, o al martes si se pidió por la tarde.
- Si el granjero nombra la granja sin decir el pienso, le cuenta en qué etapa está, qué pienso le
  toca y cuánto falta.

## Recordatorios

Está en `Recordatorios/`. Crea alarmas con fecha y hora, con texto o sin él. Entiende cosas
como «mañana a las 9», «en 10 minutos» o «el día 12»; un día sin mes es el próximo día 12 que
llegue. Los tiempos relativos («en 10 minutos», «dentro de 2 horas», «en media hora», «en hora
y media») los calcula el código a partir de la hora actual, no el LLM, y pasan bien de un día
al siguiente. Si la expresión es parte del mensaje («mañana a las 8 que el camión llega en una
hora»), o si se dice también una hora o un día concretos, mandan esa hora y ese día. Si la hora es ambigua («a las 6»), pregunta si es de la mañana o de la tarde; con «a las 12»,
si es del mediodía o de la noche (las 12 de la noche son el final de ese día). «Las 2 de la
noche» son las 02:00 y «las 10 de la noche», las 22:00. No acepta
fechas que no existen ni momentos que ya han pasado, y si no se dice tono, o se dice uno que no
existe, usa `tono1`. Antes de crear enseña un resumen y espera el sí. En ese resumen avisa si
ya hay uno con el mismo texto ese día («Ojo: ya tienes "regar" mañana a las 9. ¿Creo otro
igual?») o otro a la misma hora («A las 09:00 ya suena "vacunar". ¿Lo pongo igualmente?»): por
voz es fácil pedir lo mismo dos veces. Solo avisa; decide el usuario con su sí o su no.

Además lista los recordatorios pendientes («¿qué recordatorios tengo?»), o solo los de un día
(«¿qué tengo mañana?», «¿tengo algo el viernes?», «¿qué hay el 5 de diciembre?»), y los cancela
por número o por texto («cancela el de regar»). Siempre pregunta antes de cancelar, y si hay varios que
encajan, pregunta cuál. Solo cancela el que ha preguntado y solo con un «sí» del usuario o una
orden clara («bórralo»): si contesta con otro número («vale, cancela el 13»), pregunta por ese,
y si contesta con una pregunta, vuelve a preguntar. Que el LLM proponga cancelar no basta.

También mueve uno que ya existe: «pasa el de regar a las 10», «retrasa el de vacunar media
hora», «adelántalo una hora», «mueve el 14 al viernes». Pregunta antes («¿Muevo "regar" de las
09:00 a las 10:00?»). Brain no tiene «modificar», así que tras el sí **crea el nuevo y, solo si
eso sale bien, cancela el viejo**: si fallara la creación, el viejo sigue como estaba.

En los dos agentes, «salir», «cancelar» o «terminar» cierran la conversación en cualquier
momento. Un «no» suelto al resumen no cierra: el agente pregunta qué hay que cambiar.
Crear tampoco cierra: después de «Pedido N creado» (o del recordatorio) el agente dice «¿Algo
más? Di salir para terminar.», con el pedido vacío para que otro «sí» no cree nada; si se pide
otra vez lo mismo, avisa «Ojo: es igual que el pedido N» (`docs/decisiones/2026-11-29-no-cerrar-tras-crear.md`).

Brain elige el agente con la primera frase y no lo cambia hasta que la conversación se
cierra. Si al agente de pienso le piden un recordatorio, cierra él y pide repetir la frase,
que ya va a Recordatorios; si había un pedido a medias, antes pregunta si lo deja. Al revés
igual: si a Recordatorios le piden pienso («quiero pedir 5000 kilos de pienso»), cierra y pide
repetir la frase (si hay un recordatorio a medias, antes pregunta si lo deja). «Recuérdame
pedir pienso mañana» sí es un recordatorio.

En el resumen de Recordatorios, solo un «sí» crea. Una frase que no cambia nada («te paso el
plomo por whatsapp», dicha a otra persona) no toca el recordatorio: el agente dice que no la
ha entendido y repite el resumen.

## Qué hay en cada carpeta

| Ruta | Qué es |
|---|---|
| `PedidoPienso/PedidoPiensoAgent.py` | Estados del agente de pienso, resumen y creación del pedido |
| `PedidoPienso/PedidoPiensoPrompt.py` | Prompt del LLM para pienso |
| `PedidoPienso/validaciones.py` | Reglas de negocio: granja, lote, silos, programa y kilos |
| `PedidoPienso/matching.py` | De lo que se dice a voz a los códigos oficiales |
| `PedidoPienso/opcionales.py` | Fecha de entrega, dividir pedidos, secundarios y consultas |
| `PedidoPienso/tarjetas.py` | Etiquetas `[INFO]`, `[ELIGE]`, `[CONFIRMA]`, `[OK]`, `[ERROR]` que el reloj pinta como tarjetas (las usan los dos agentes) |
| `PedidoPienso/historial.py` | Guarda cada mensaje del reloj en `registros/` (fuera de git) para revisar qué pasó |
| `PedidoPienso/historial_telegram.py` | Copia opcional de cada conversación en un chat de Telegram |
| `Recordatorios/ReminderAgent.py` | Estados del agente de recordatorios |
| `Recordatorios/ReminderPrompt.py` | Prompt del LLM para recordatorios |
| `Recordatorios/fechas.py` | Fechas, horas y tonos |
| `Recordatorios/consultas.py` | Listar, cancelar, mover y cambiar uno ya creado |
| `tools/chat.py` | Hablar con un agente desde la terminal, sin reloj |
| `tools/escenarios.py` | Pasa de golpe las frases que el reloj entendía mal, con el LLM real y sin crear nada |
| `tools/datos.py` | Descarga los datos reales de Brain a `docs/datos/` |
| `tools/conversaciones.py` | Lee el registro del reloj: qué se oyó, qué propuso el LLM y qué decidió el código |
| `tools/telegram_setup.py` | Configura la copia en Telegram (una vez por PC) |
| `tools/flashear_reloj.py` | Compila y carga el firmware en el reloj; pone el 8 solo en una copia temporal |
| `watch_chatbot/watch_ui.cpp` | Pantalla del reloj: colores por estado, tarjetas, scroll que sigue al dedo (solo lo que permite la organización) |
| `tests/` | Tests unitarios |
| `docs/` | Decisiones, plan, guion de la demo, pruebas de voz y el diario de cada uno |
| `docs/guia_equipo.html` | Guía del equipo: todo el proyecto explicado, reglas con su código, conversación paso a paso y preguntas del jurado |
| `docs/base_de_datos.html` | Qué hay en Brain explicado: tipos de granja, etapas, códigos de pienso, silos y qué se le puede pedir a cada granja |

`app.py`, `call_LLM.py` y las guías (`GUIA_*.md`, `*/REGLAS_*.md`) son de la organización y no
los hemos tocado.

## Probarlo

Hace falta Python 3.11 o 3.12.

```powershell
python -m pip install -r requirements.txt
python tools/chat.py PedidoPienso            # o Recordatorios
python tools/chat.py PedidoPienso --estado   # enseña también el estado tras cada mensaje
python tools/escenarios.py --filtro A         # frases difíciles; --repetir 3 porque el LLM varía
```

`tools/chat.py` usa el mismo `/agent` y el mismo LLM de Brain que el reloj, pero no registra
nada en Brain. Esto importa porque solo hay un reloj y Brain le manda los mensajes a la última
URL que se registró. Por eso solo una persona del equipo arranca `python app.py` con ngrok, como
explica `GUIA_PARTICIPANTES.md`; los demás prueban con `tools/chat.py`.

Los tests no necesitan red. Usan un Brain falso con los datos reales de granjas y piensos que
guardamos en `docs/datos/`:

```powershell
python -m unittest discover tests
```

## Equipo

- Luca ([luca-snxz](https://github.com/luca-snxz)): prompt y estados de PedidoPienso, creación
  del pedido y el servidor del reloj.
- Eric ([epl1185](https://github.com/epl1185)): el agente de Recordatorios entero.
- Héctor ([RecklessCat55](https://github.com/RecklessCat55)): datos de Brain, matching y los
  opcionales de pienso.
- Samuel ([Samuraky](https://github.com/Samuraky)): reglas de negocio de PedidoPienso.

Cada decisión que tomamos está apuntada, con su porqué, en `docs/DECISIONS.md` (hasta el
28/11) y en `docs/decisiones/` (una por archivo, desde entonces). Lo que hizo cada
uno en cada sesión está en `docs/log/`.
