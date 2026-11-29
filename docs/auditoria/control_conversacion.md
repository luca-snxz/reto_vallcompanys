# Auditoría: control de la conversación (F2-13, 29/11)

Qué se ha mirado: salir, «sí» / «no», ruido de la voz, cambio de agente y bucles, en los dos
agentes. Fuentes: los registros del reloj del 29/11 (PC de Samuel y de Luca) y una batería de
variantes de cada frase contra los detectores del código (`_usuario_quiere_salir`,
`_usuario_afirma`, `_usuario_niega`, `_menciona_salir`, `_cambio_de_agente` en PedidoPienso;
`es_salida`, `es_afirmacion`, `es_negacion`, `cambio_de_agente` en Recordatorios;
`PedidoPienso/ruido_voz.py`).

Principio de todos los arreglos: el código decide, no el LLM. En cada test el LLM simulado
propone lo contrario de lo que toca (no propone salir cuando hay que salir, propone crear cuando
no hay un «sí»). Ante la duda, se vuelve a preguntar: nunca se crea ni se cancela.

Tests: `tests/test_f2_13_control.py` (33 tests, sin red). Cada uno fallaba antes del arreglo.

## 1. Salir (regla 10 de pienso, regla 6 de recordatorios)

| Frase | Antes | Ahora | Dónde |
|---|---|---|---|
| «Hasta luego», «Ya está», «Nada más», «Me voy», «Déjalo estar» (pienso) | No salía si el LLM no proponía `PP_EXIT` (Recordatorios sí salía) | Sale | `_SALIR_FRASES`, `_usuario_quiere_salir` |
| «Ja està», «Adéu», «Fins després» (catalán, los dos) | No salía | Sale | `_SALIR_FRASES` / `_PALABRAS_SALIR`; `RE_SALIR` |
| «Fin», «Acabamos» (pienso), «Acabamos», «Me voy», «Déjalo estar» (recordatorios) | No salía | Sale | `_PALABRAS_SALIR`; `RE_SALIR` |
| «Salut» (catalán de «salud», como transcribe Brain «salir») | No salía | Sale (solo como frase entera) | `_SALIR_MAL_OIDO`; `RE_SALIR` |
| «No, salir» | No salía en ninguno: el «no» lo convertía en «¿Qué quieres cambiar?» | Sale. Solo con pausa (coma o punto) tras el «no»: «No quiero salir» no sale | `_usuario_quiere_salir`; `es_salida` |
| «Sí, salir», «Bueno, adiós.» | No salía en pienso; en recordatorios tampoco | Sale | relleno de `_usuario_quiere_salir`; `es_salida` (quita «vale/sí/bueno…» de delante) |
| **«Vale, salir» / «Sí, salir» en el resumen de un recordatorio** | **Creaba el recordatorio** si el LLM no proponía `REM_EXIT` (`RE_SI` solo mira el principio) | Sale y no crea | `es_afirmacion` (`RE_SALIR_NO_SI`), `es_salida` |
| **«Vale, salir» / «Sí, salir» / «Sí, déjalo» a «¿Cancelo el #12?»** | **Cancelaba el #12** | No cancela; sale | igual |
| «Ya está, gracias», «Adiós, gracias» | No salía | Sale | `_usuario_quiere_salir`; `RE_SALIR` |
| «la sal», «quiero la sal» (pienso) | **Salía** («sal» es palabra de salir y «la» es relleno) | No sale | `_usuario_quiere_salir` |

Lo que no es salir y sigue sin serlo: «no» suelto al resumen (pregunta qué cambiar), «salir de la
granja», «No quiero salir». Test: `PiensoSalirTest`, `RecordatoriosSalirTest`.

«Vale, cancela» a «¿Cancelo el #12?» sigue cancelando el #12 (decisión de F2-03): el relleno de
delante solo se quita para las palabras de salir que no son «cancela».

## 2. «Sí» y «no» (regla 9 de pienso, regla 5 de recordatorios)

| Frase | Antes | Ahora | Dónde |
|---|---|---|---|
| «Sí, señor», «Sip», «Clar» (pienso) | No creaba (se repetía el resumen) | Crea | `_SI_NUCLEO`, `_SI_RELLENO`, `_AFIRMATIVOS` |
| «Confírmalo», «Confirma», «Sip», «Clar» (recordatorios) | No creaba | Crea | `RE_SI` |
| **«Sí, ¿y a qué hora suena?»** (recordatorios) | **Creaba** | Vuelve a preguntar (como pienso desde el issue #41: una pregunta no es un «sí») | `es_afirmacion` |
| **«Vale, pero luego lo miro»**, «sí, pero…» sin otro cambio (recordatorios) | **Creaba** | Vuelve a preguntar | `es_afirmacion` |
| «Ni hablar», «Para» (pienso) | Repetía el resumen («Aún no está creado») | «Vale. ¿Qué quieres cambiar?» | `_usuario_niega` |
| «Ni hablar», «De ninguna manera» (recordatorios) | Repetía el resumen | «Vale, no lo creo. ¿Qué quieres cambiar?» | `RE_DUDA` |
| «Ninguno» a «¿Cancelo el #12?» | Enseñaba otra vez la lista «¿Cuál cancelo?» (no cancelaba) | «Vale, no cancelo nada.» | `gestionar_cancelacion` |
| «Ninguno de esos» a «¿Cuál cancelo?» | Igual | Igual que «ninguno» | `RE_NINGUNO` |

Ya estaban bien (regresión en los tests): «Sí», «Si», «Sí, sí», «Vale», «Ok», «OK.», «Venga»,
«Dale», «Claro», «Perfecto», «Correcto», «Adelante», «Hazlo», «Sí, d'acord», «Endavant»; «No»,
«No, no», «Mejor no», «Que no», «Espera»; y las mixtas «sí, pero cambia el silo», «vale pero
espera», «no, sí», «sí, no» no crean en ninguno. Test: `PiensoSiNoTest`, `RecordatoriosSiNoTest`.

## 3. Ruido de la voz

| Frase | Antes | Ahora | Dónde |
|---|---|---|---|
| «Residentes de Monsalud. Camila Reyes Wanted. Residentes de Vildanar. Valdivianes. …» (reloj, 03:39) | Llegaba al LLM («No he entendido la solicitud»); en un resumen podía cambiar algo | «No te he oído bien» y se repite lo de antes, sin tocar nada | `ruido_voz._frases_repetidas` |
| «Gràcies», «Moltes gràcies» | Repetía el resumen como si fuera otra cosa | «De nada. Para terminar, di salir.» y lo de antes | `ruido_voz._GRACIAS` |

La regla nueva de ruido: 5 frases o más, sin números, y alguna de 10 letras o más repetida. Así
no cuentan «Sí. Sí. Sí. Sí.» ni un pedido (lleva números). Ya estaban: Amara.org, «Gracias por
ver el vídeo», «Suscríbete», «gracias» suelto. Test: `PiensoRuidoTest`, `RecordatoriosRuidoTest`.

## 4. Cambio de agente

| Frase | Antes | Ahora | Dónde |
|---|---|---|---|
| «Avisa'm demà a les 9», «Posa'm un recordatori» (en PedidoPienso) | Se quedaba en pienso («¿Para qué granja…?») | Cierra para que Brain elija Recordatorios | `_OTRO_AGENTE` |
| «¿Qué piensas hay?» (la voz por «¿qué piensos hay?», registro de Luca 01:08), «quilos de pinso», «hacer un pedido» (en Recordatorios) | Se quedaba en recordatorios | Cierra para que Brain elija PedidoPienso | `RE_OTRO_AGENTE` |
| «¿Tú qué piensas?» | — | Sigue en recordatorios (solo «piensas» + hay/ahí/tengo…) | `RE_OTRO_AGENTE` |
| «Déjalo, ponme una alarma» con un pedido a medias (y al revés) | Preguntaba «¿Lo dejo?» aunque ya lo había dicho | Lo deja y cierra. «Recuérdame echar sal» sigue preguntando | `_cambio_de_agente` (`_DEJA_PEDIDO`); `cambio_de_agente` (`RE_DEJA`) |

Test: `PiensoCambioDeAgenteTest`, `RecordatoriosCambioDeAgenteTest`. «grajas» ya estaba (F2-12).

## 5. Bucles: la misma respuesta dos veces seguidas

Registro de Luca, 01:41–01:42: «Retraso el de regar media hora» → «¿Qué recordatorio quieres
retrasar?» → «El de regar.» → «¿Qué recordatorio quieres retrasar?» otra vez. El granjero no sabe
qué decir para avanzar y parece que el reloj no le oye. (La primera frase ya la entiende el código
desde F2-07, pero cualquier pregunta del LLM o del código puede repetirse igual.)

**Ahora, en los dos agentes:** si el texto que va a decir el reloj es idéntico al del mensaje
anterior, se le añade qué se espera con un ejemplo y «Para terminar, di salir.». Ejemplo:

    ¿Qué recordatorio quieres retrasar?
    Dímelo entero, por ejemplo "retrasa el de regar media hora". Para terminar, di salir.

- Solo cambia el texto: el estado, el pedido, el recordatorio y la tarjeta siguen igual, y nada se
  crea ni se cancela por esto.
- La pista depende de la pregunta: granja, pienso, kilos, silo, lote (con un lote de la lista),
  «¿Confirmo?» (`Di "sí" para crearlo, o dime qué cambio…`), «¿Cuál cancelo?» (con el número del
  primero de la lista o «ninguno»), mañana o tarde, hora, día, mover, «¿Lo dejo?», Brain caído…
- Respeta los avisos que ya había al repetir: «Esa regla no me la puedo saltar.» (pienso,
  `_validar_y_preguntar`), «Aún no está creado.» (pienso, F2-01) y «No te he entendido.»
  (recordatorios, R6). Esos cambian el texto, así que la primera repetición sigue siendo la suya;
  solo si la siguiente vuelve a salir igual, se orienta. Con la pista puesta, la tercera vez se
  sigue orientando (no vuelve a la pregunta pelada).
- No se toca: consultas (repetir la lista de granjas o de recordatorios es la respuesta), ruido
  (ya dice «No te he oído bien») y al cerrar.

Dónde: `PedidoPienso/bucles.py` (común, como `ruido_voz.py`), `_evitar_bucle` (pienso) y
`evitar_bucle` (recordatorios), llamados al principio de `build_result`. Lo anterior se lee en
`__init__`, antes de que el cambio de agente toque `prevState`. Test: `PiensoBucleTest`,
`RecordatoriosBucleTest`.

## Lo que no se ha cambiado, y por qué

- **«Nada» suelto en pienso** no sale (en recordatorios sí). En pienso, a «Vale. ¿Qué quieres
  cambiar?» «nada» quiere decir «está bien así»; salir perdería el pedido. Lo decide el LLM.
- **«Vale, gracias» al resumen** cuenta como «gracias» (ruido): «De nada. Para terminar, di
  salir.» y el resumen otra vez, no crea. Es ambiguo («vale» o «gracias, adiós»); el lado seguro
  es volver a preguntar.
- **«Va» y «Para salir»** no son ni «sí» ni salir: «va» empieza muchas frases («va a llover») y
  «para salir» casi nunca se dice así.
- **«Salir» con la conversación ya cerrada** lo contesta Brain (F2-12): no llega a nuestro código.
- **Elegir agente al principio** (`¿Qué granjas hay?` contestado por Brain, F2-09): no es nuestro.
- **«Vale, no lo muevo.» cuando se iba a cambiar el texto o el tono** (registro de Luca 01:44):
  la frase no es exacta, pero no hace daño; es del tema de etiquetas y textos de pantalla.
