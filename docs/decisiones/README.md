# Decisiones (desde el 28/11/2026, noche)

Una decisión = **un archivo nuevo** en esta carpeta. Así dos personas nunca editan la misma
línea y no hay conflictos (antes todos escribían al principio de `docs/DECISIONS.md` y
cada PR chocaba con las demás).

- Nombre: `AAAA-MM-DD-tema-corto.md` (ej. `2026-11-29-tarjetas-nuevas.md`).
- Nunca se borra ni se reescribe una decisión de otro: si cambia, se crea otra que diga
  «sustituye a `…`».
- `docs/DECISIONS.md` queda como historial de todo lo decidido hasta el 28/11. Sigue siendo
  válido salvo lo que una decisión de aquí diga que sustituye.

## Plantilla

```markdown
# Título

- Fecha: AAAA-MM-DD
- Quién: usuario de GitHub (nombre)
- Sustituye a: (archivo o sección de DECISIONS.md, si cambia algo anterior)

## Decisión
Qué se hace, en dos o tres frases.

## Por qué
El motivo.

## A quién afecta
Archivos, claves de `ModelParms`, estados, firmware…
```

## Cuándo hace falta una decisión

Siempre que cambie algo que usan otros: la estructura del JSON del LLM, los estados, las
claves extra de `ModelParms`, las tarjetas (`[INFO]`…), `config.py`, `requirements.txt`,
el firmware, o cómo se prueba y se arranca el servidor.
