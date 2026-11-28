# Restricciones: se quitan las de reparto, se quedan las de la organización

- Fecha: 2026-11-28
- Quién: luca-snxz (Luca, vía Claude)
- Sustituye a: «Toca solo los archivos de tu área» y «Trabaja solo en la tarea asignada a tu
  persona» de `CLAUDE.md` y `docs/tareas/COMUN.md`

## Decisión
- **Se quitan** (eran solo para repartir el arranque de la fase 1 y bloqueaban a la gente):
  - «Toca solo los archivos de tu área» y la columna «Área asignada» como límite. Ahora es
    «Conoce mejor»: a quién preguntar.
  - «Trabaja solo en la tarea o issue asignada a tu persona».
  - En el firmware, «solo `watch_ui.cpp` y las `CHAT_*`» se cambia por la lista exacta de la
    organización (qué archivos y qué constantes no se tocan).
- **Se quedan** (son de la organización o rompen el proyecto):
  - `app.py`, `call_LLM.py`, las variables de Brain de `config.py` y las guías y reglas oficiales
    no se tocan.
  - Firmware: los archivos y constantes que prohíbe `watch_chatbot/GUIA_PERSONALIZACION_RELOJ.md`.
  - Solo Luca ejecuta `python app.py` (un solo reloj).
  - Nada de commits a `main`, ni secretos en GitHub.
  - Acceso a Brain solo con `self.brain_api`, mismo `ModelName` y estructura del JSON.
- **Coordinación sin prohibir:** `docs/tareas/FASE2.md` dice quién está cambiando qué, para
  avisarse antes de tocar lo mismo.

## Por qué
Un compañero no pudo cambiar el táctil del reloj y Luca sí. Revisado:
- La lectura del dedo y los gestos están en `watch_hardware.cpp` y las constantes `TOUCH_*`:
  eso lo **prohíbe la organización**, así que sigue prohibido para todos.
- Lo que sí se puede es cambiar desde `watch_ui.cpp` qué pasa en pantalla con el gesto (así se
  hizo el scroll que sigue al dedo, `scrollChatBy`). Nuestro `CLAUDE.md` era más estricto que la
  organización con `watch_app.cpp` y no explicaba esta vía; ahora sí.
- Comprobado contra la plantilla original: ningún cambio nuestro toca un archivo o constante
  prohibidos (`app.py`, `call_LLM.py` y las guías están igual; en `config.py` solo cambia
  `DEVICE_ID`; en el firmware solo `watch_ui.cpp` y las `CHAT_*` de `watch_app.cpp`).
- En GitHub no hay protección de ramas (repo privado gratuito) y los tres compañeros tienen
  permiso de escritura: no había ningún bloqueo técnico, solo el texto de `CLAUDE.md`.

## A quién afecta
A los cuatro Claudes: `CLAUDE.md` (secciones 2 y 7), `docs/tareas/COMUN.md`, `docs/tareas/FASE2.md`.
