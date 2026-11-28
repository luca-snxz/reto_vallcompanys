# 01 — Visión general de la app

## El reto en pocas palabras

Un granjero lleva un **reloj inteligente** (ESP32-S3) y le habla. Quiere dos cosas sin sacar
el móvil:

1. **Pedir pienso** para una de sus granjas: qué granja, qué pienso, cuántos kilos y en qué
   silos. Antes de registrar el pedido hay que comprobar muchas reglas de negocio.
2. **Crear recordatorios o alarmas** que aparezcan y suenen en el reloj a una hora.

El reto de Vall Companys (HackEPS 2026) consiste en programar los **dos agentes
conversacionales** que atienden esas conversaciones:

- **`PedidoPienso`** — crea y consulta pedidos de pienso validando 10 reglas obligatorias.
- **`Recordatorios`** — crea alarmas/recordatorios validando 6 reglas obligatorias.

Todo lo demás ya lo da la organización: el reloj, la transcripción de voz a texto, el texto a
voz, el modelo de lenguaje (LLM) y la base de datos. Nosotros solo escribimos la **lógica de
los agentes en Python**.

## Las piezas del sistema

| Pieza | Quién la hace | Qué hace |
|---|---|---|
| **Reloj** | Organización (firmware en `watch_chatbot/`) | Graba el audio, lo envía, muestra el texto de la respuesta y reproduce la voz. Hace sonar las alarmas. |
| **Brain** | Organización (servidor central, URL pública) | Transcribe el audio, elige el agente según el primer mensaje, guarda el estado de la conversación, da acceso a la BBDD (granjas, piensos, pedidos, recordatorios), llama al LLM y convierte la respuesta en voz. |
| **ngrok** | Herramienta | Da una URL pública temporal que apunta al `app.py` que corre en el portátil de Luca, para que Brain pueda llamarlo. |
| **Nuestro backend** (`app.py` + carpetas de agentes) | Plantilla + nosotros | Servidor Flask con el endpoint `POST /agent`. Por cada mensaje, ejecuta el agente que toca y devuelve texto, voz y estado nuevo. |

Flujo de cada mensaje:

```text
Reloj -> Brain -> ngrok -> nuestro app.py (/agent) -> Brain -> Reloj
```

## La idea clave: «el LLM propone, el código decide»

En cada mensaje, el LLM recibe nuestro prompt, el estado anterior de la conversación y lo
que ha dicho el usuario, y devuelve un JSON con los datos rellenados y un `Estado`
propuesto. **Nunca nos fiamos de ese JSON**:

- El LLM puede inventarse un código de granja, equivocarse de silo, poner `Validado = "Si"`
  sin haber validado nada o proponer crear el pedido cuando el usuario solo ha dicho «vale,
  no, espera».
- Por eso el LLM solo **extrae** lo que dice el usuario (tal cual: «los olivos», «silo
  dos», «crecimiento treinta y uno») y propone un estado.
- El **código** pasa esos textos a códigos oficiales (matching), valida todo contra los datos
  reales de Brain, decide el estado real y solo crea algo cuando el usuario ha confirmado
  exactamente el resumen que se le enseñó.

Esta separación es la decisión de diseño más importante de toda la app: hace que los errores
del LLM no puedan crear pedidos ni recordatorios inválidos.

## Qué hay en el repositorio

| Ruta | Qué es | ¿Lo tocamos? |
|---|---|---|
| `app.py` | Servidor Flask, helpers de Brain, ciclo de cada petición. | No (plantilla). |
| `call_LLM.py` | Llama al LLM a través de Brain y devuelve el JSON. | No (plantilla). |
| `config.py` | `DEVICE_ID` (`raton8`), URL pública de ngrok, URL y token de Brain. | Solo `DEVICE_ID` y la URL. |
| `PedidoPienso/PedidoPiensoAgent.py` | Máquina de estados del agente de pienso. | Sí (Luca). |
| `PedidoPienso/PedidoPiensoPrompt.py` | Prompt del LLM de pienso. | Sí (Luca). |
| `PedidoPienso/validaciones.py` | Reglas de negocio de pienso (funciones puras). | Sí (Samuel). |
| `PedidoPienso/matching.py` | Voz → códigos oficiales de granja, pienso y silo. | Sí (Héctor). |
| `PedidoPienso/opcionales.py` | Fecha de entrega, mensaje de granja, listados, secundarios, división. | Sí (Héctor). |
| `Recordatorios/ReminderAgent.py` | Máquina de estados del agente de recordatorios. | Sí (Eric). |
| `Recordatorios/ReminderPrompt.py` | Prompt del LLM de recordatorios. | Sí (Eric). |
| `Recordatorios/fechas.py` | Helpers puros de fecha, hora, franja y tono. | Sí (Eric). |
| `tools/chat.py` | Banco de pruebas desde la terminal sin reloj. | Sí (Luca). |
| `tools/datos.py` + `docs/datos/` | Descarga y copia de los datos reales de Brain. | Sí (Héctor). |
| `tests/` | 140 tests unitarios (`python -m unittest discover tests`). | Sí (todos). |
| `docs/` | Coordinación del equipo: decisiones, plan, tareas, logs y este cuaderno. | Sí. |
| `GUIA_*.md`, `*/REGLAS_*.md` | Enunciado oficial. Fuente de verdad ante dudas. | No. |
| `watch_chatbot/` | Firmware del reloj (Arduino). Solo para la mejora visual opcional. | Opcional. |

## El equipo y el reparto

El reparto se decidió por agentes (la «Opción A» del plan), para que cada persona tuviera
archivos propios y nadie pisara a nadie:

| Persona | Usuario GitHub | Área |
|---|---|---|
| Luca | luca-snxz | PedidoPienso: prompt, máquina de estados, crear pedido, integración de las piezas. Tiene el reloj (`raton8`) y es el único que ejecuta `python app.py` con ngrok. |
| Eric | epl1185 | Agente Recordatorios completo (después: listar y cancelar). |
| Héctor | RecklessCat55 | Datos reales de Brain, matching voz → código, opcionales de pienso (fecha de entrega, info de granja, consultas, secundarios, división). |
| Samuel | Samuraky | Reglas de negocio de pienso (`validaciones.py`): granja, lote, silos, kilos y programa MADRES/ENGORDE. |

Cada persona trabaja en su rama (`luca`, `eric`, `hector`, `samuel`) y lleva el trabajo a
`main` con pull requests pequeñas. Cada uno escribe solo en su log (`docs/log/<usuario>.md`)
para que no haya conflictos. Las decisiones compartidas se apuntan en `docs/DECISIONS.md`.

## Cómo se puntúa

1. Primero cuentan **todas** las reglas obligatorias de los dos agentes.
2. Después, como desempate, las mejoras opcionales de los agentes y de la interfaz del reloj.
3. En la demo hay que **saber explicar** qué hace el código y por qué. Este cuaderno existe
   para eso.

## Entrega

La organización pide la URL de un repositorio **público** que sea un fork de la plantilla
(`Vallcompanys-IA/reto_vallcompanys`). Trabajamos en un repo privado propio y, al final, se
crea el fork público, se sube allí el contenido de `main` y se entrega esa URL. Antes de subir
hay que comprobar que `config.py` no lleva la URL ni el token de ngrok.
