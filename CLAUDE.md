# Reglas para todos los Claudes de este repo

Este proyecto lo hacen 4 personas, cada una con su propio Claude en su ordenador.
Todos leéis este archivo al empezar. Seguidlo siempre.

## Equipo
| Persona | GitHub | Archivo de memoria |
|---|---|---|
| ? | luca-snxz | `docs/log/luca-snxz.md` |
| ? | epl1185 | `docs/log/epl1185.md` |
| ? | RecklessCat55 | `docs/log/RecklessCat55.md` |
| ? | Samuraky | `docs/log/Samuraky.md` |

## Al empezar cada sesión
1. `git fetch origin` y pon tu rama al día con `main` (`git merge origin/main`).
2. Lee `docs/log/<tu-usuario>.md` (tu memoria) y `docs/DECISIONS.md`.
3. Mira las issues abiertas en GitHub: trabaja solo en la issue asignada a tu persona.

## Mientras trabajas
- **Nunca** hagas commit ni push directamente a `main`.
- Una rama por tarea: `<usuario>/<issue>-<descripcion-corta>` (ej. `Samuraky/12-login`).
- Toca solo los archivos de tu área (ver "Reparto" abajo). Si necesitas cambiar algo
  compartido (config, dependencias, esquema de datos), anótalo en `docs/DECISIONS.md`
  en la misma PR y avísalo en la descripción.
- Commits pequeños y frecuentes; PR pequeña en cuanto algo funcione.

## Al terminar cada sesión (obligatorio)
Añade una entrada al **principio** de `docs/log/<tu-usuario>.md`:
fecha, qué hiciste, qué queda pendiente, problemas encontrados. Haz commit y push.
Solo escribes en TU archivo de log: así nunca hay conflictos entre Claudes.

## Reparto de áreas
(Rellenar cuando se decida el proyecto)
- luca-snxz: …
- epl1185: …
- RecklessCat55: …
- Samuraky: …

## Proyecto
(Rellenar: idea, stack, cómo arrancarlo, cómo probarlo)
