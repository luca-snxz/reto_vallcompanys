# 2026-11-29: el PC de Samuel pasa a ser el principal, y ruido de la voz en los dos agentes

## PC principal

Hasta hoy solo Luca ejecutaba `python app.py` con ngrok (un solo reloj: Brain manda los
mensajes a la última URL registrada). A Luca se le ha acabado el uso de Claude, así que **desde
el 29/11 el servidor corre en el PC de Samuel** y su Claude sigue el trabajo. Es el suyo porque ya tiene
Arduino instalado (para cargar el firmware en el reloj). La regla no cambia:
**un solo PC a la vez**. Antes de arrancar en el nuevo, el anterior para su servidor. Pasos en
la ficha F2-08 de `docs/tareas/FASE2.md`.

## Ruido de la voz (`PedidoPienso/ruido_voz.py`)

En las pruebas por voz, la transcripción se inventó frases con ruido o silencio: «Subtítulos por
la comunidad de Amara.org» (R09) y «Muchas gracias» (P15, cuando se dijo «pues sal»). Los dos
agentes las reconocen al empezar `validateResponse` y **no cambian nada**: dejan el estado como
estaba y repiten lo último que dijo el reloj, con «No te he oído bien.» o «De nada. Para
terminar, di salir.» delante. Si es el primer mensaje de la conversación, cierran, para que Brain
vuelva a elegir agente con la frase buena.

Está en `PedidoPienso/` porque es común a los dos agentes (como `tarjetas.py` y el historial).
