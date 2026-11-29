# Auditoría: fechas, horas y cancelar en Recordatorios (F2-13, 29/11)

El agente de Samuel dejó los arreglos sin test ni documento. El Claude de Luca los ha revisado,
ha escrito `tests/test_f2_13_recordatorios.py` (22 tests: los 22 fallan con el código de antes
y pasan con el de ahora) y este documento.

Principio: un mismo mensaje da el mismo recordatorio, rellene el LLM lo que rellene. El código
lee el día, la hora y los minutos de la frase; si duda, pregunta. Nada se crea ni se cancela
sin un «sí».

| Caso | Antes | Ahora | Dónde |
|---|---|---|---|
| «Recuérdame regar mañana» (sin hora) | El LLM se inventaba a veces las 09:00 y salía el resumen | «¿A qué hora?» | `descartar_hora_no_dicha`, `fechas.menciona_hora` |
| «pasado mañana», «el lunes», «el 1 de enero» | Valía la fecha del LLM (que no sabe el día de la semana y contaba mal; «1 de enero» de 2026: «ya ha pasado») | La cuenta el código. Si nombra dos días (corrección), manda el LLM | `corregir_dia_nombrado`, `fechas.dia_nombrado` |
| «a las 21:30» con 09:30 del LLM | Se creaba a las 9:30 | 21:30 | `resolver_franja` |
| «a las 9 menos cuarto de la noche», «y cuarto», «:30» | Los minutos, del LLM (21:00 o 20:45 según tocara) | Los lee el código | `fechas.minutos_de_la_hora` |
| «a mediodía», «a medianoche» | Dependía del LLM; «a medianoche» de hoy con 00:00 decía «ya ha pasado» | 12:00 y 24:00 (final del día) | `fechas.hora_sin_numero` |
| «en treinta y cinco minutos», «veintidós» | No lo calculaba el código | Sí | `_CANTIDADES` |
| Catalán: «a les nou», «demà», «d'aquí a deu minuts», «mitja hora», «del matí», «de la tarda» | «a les nou» se aceptaba como 09:00 sin preguntar mañana o tarde | Igual que en castellano | `NUMEROS`, `RE_HORAS_DICHAS`, `RE_*_ESTRICTA` |
| «dar de comer a las 2 vacas a las 5» | «Creo uno cada vez» (veía dos horas) | Una hora: las 5 | `fechas.quitar_cantidades` |
| Las 2:30 del último domingo de marzo | Se creaba una hora que no existe en España | «no existen por el cambio de hora. Dime otra hora.» | `fechas.hora_inexistente` |
| «cancela el de vacunar» con ReminderId 12 del LLM | «¿Cancelo el #12 regar?» | El número del LLM solo vale si el usuario dice un número: #14 | `handle_cancel_state`, `dice_el_numero` |
| «no, el otro» a «¿Cancelo el #12?» | «Vale, no cancelo nada» | Se propone el otro (o «No tienes otro…»), y hace falta otro «sí» | `gestionar_cancelacion` (`RE_EL_OTRO`), `cancelar_excluir` |
| «cancela el de las 9», «borra la alarma de mañana» | Enseñaba la lista entera | Busca también por hora y día, como al mover | `handle_cancel_state`, `consultas.buscar_por_hora` |
| «borra el de regar el huerto» con «regar» y «regar huerto» | Preguntaba entre los dos | El que encaja con más palabras; con empate, pregunta | `consultas.buscar_por_texto` |
| «lista mis alarmas», «muéstrame los recordatorios» | Dependía del LLM («Dime qué recordatorio quieres crear») | Lista | `RE_CONSULTA` |

Al fusionar con `control` hubo un conflicto en la respuesta a «¿Cancelo el #N?»: se quedan los
dos cambios («no, el otro» se mira antes que «no» / «ninguno»).

## Lo que queda

- Pasar `python -X utf8 tools/escenarios.py` con el LLM real cuando Brain vuelva.
