# Datos reales de Brain (descargados el 2026-11-28)

Generados con `python tools/datos.py` (solo lecturas GET; no registra nada en Brain).
Vuelve a ejecutarlo si Brain cambia. Archivos:

- `granjas.json` — `get_farms(vigente_only=False)` (12 granjas).
- `piensos.json` — `get_piensos()` (14 piensos).
- `granjas/<codigo>.json` — por granja: `farm`, `lotes`, `silos` y `programa`.

## Casos del checklist

| Granja | Nombre | Tipo | Vigente | Lotes activos | Silos |
|---|---|---|---|---|---|
| 0001 | Los Almendros | ENGORDE | sí | 03 | 3 |
| 0002 | El Robledal | ENGORDE | sí | **02 y 03 (varios: preguntar)** | 2 |
| 0003 | Can Rovira | MADRES | sí | 04 | 3 |
| 0004 | La Pradera | ENGORDE | sí | **ninguno (rechazar)** | 4 |
| 0005 | El Encinar | ENGORDE | sí | 03 | 5 |
| 0006 | Mas del Sol | MADRES | sí | 04 | 6 |
| 0007 | La Dehesilla | ENGORDE | **NO** | ninguno | 2 |
| 0008 | Can Ferrer | MADRES | sí | 03 | 4 |
| 0009 | Los Olivos | ENGORDE | sí | 04 | 6 |
| 0010 | El Pinar | ENGORDE | **NO** | 03 | 3 |
| 0011 | Masia La Font | MADRES | sí | 03 | 5 |
| 0012 | Valle Verde | ENGORDE | **NO** | ninguno | 1 |

- **MADRES**: 0003, 0006, 0008, 0011 (el programa no tiene etapas; cada fila asigna un pienso `CM-xx` a un silo).
- **ENGORDE**: 0001, 0002, 0004, 0005, 0007, 0009, 0010, 0012.
- **No vigentes**: 0007, 0010, 0012 (rechazar).
- **Varios lotes activos**: 0002. **Sin lote activo**: 0004 (y los no vigentes 0007, 0012).
- Etapa actual de ENGORDE (más alta con `Real > 0`): 0001→2, 0002→3, 0004→4, 0005→2, 0009→3.
  (0009 etapa 3 ya se pasa de la prevista: `Real` 33000 > `Prevista` 25000.)

## Piensos

- ENGORDE (`Etapa` 1–4): CL-01, CL-02, CL-03 (medicados), CC-21, CC-22, CC-31, CC-32, CC-41, CC-42.
  Ojo: el mismo código puede aparecer en varias etapas (CL-01 en 1 y 2, CL-03 en 1 y 4).
- MADRES (`Etapa` = null): CM-20 Reposición, CM-30 Gestación, CM-40 Lactación.
- Medicados: CL-01, CL-02, CL-03 (no permitidos en la última etapa).
