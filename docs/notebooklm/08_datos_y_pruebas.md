# 08 — Datos reales de Brain y cómo se prueba la app

## 1. Datos reales (`docs/datos/`)

`python tools/datos.py` descarga de Brain (solo lecturas GET, no registra nada):
`granjas.json` (`get_farms(vigente_only=False)`), `piensos.json` (`get_piensos()`) y, por
cada granja, `granjas/<codigo>.json` con `farm`, `lotes`, `silos` y `programa`. Descargado el
2026-11-28. Si Brain cambia, se vuelve a ejecutar.

¿Por qué? Sin ver los datos reales no se podían diseñar bien el matching ni las reglas del
programa (por ejemplo, descubrimos que Brain devuelve `Silo` como texto, «1», y no como número,
y que el mismo pienso aparece en varias etapas del catálogo). Además, los tests usan estos
datos para probar con casos de verdad sin conexión.

### Las 12 granjas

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

- MADRES: 0003, 0006, 0008, 0011 (el programa asigna un pienso `CM-xx` a cada silo).
- No vigentes: 0007, 0010, 0012. Varios lotes activos: 0002. Sin lote activo: 0004.
- Etapa actual en ENGORDE: 0001 → 2, 0002 → 3, 0004 → 4, 0005 → 2, 0009 → 3 (0009 ya supera
  su prevista en la etapa 3: `Real` 33000 > `Prevista` 25000).

### Los 14 piensos del catálogo

- ENGORDE (con `Etapa`): CL-01 Starter medicado, CL-02 Crecimiento medicado, CL-03 Engorde
  medicado, CC-21 Prestarter engorde, CC-22 Starter engorde, CC-31 Crecimiento engorde, CC-32
  Crecimiento avanzado, CC-41 Acabado engorde, CC-42 Acabado final engorde.
- Principales por etapa: CL-02 (1), CC-21 (2), CC-31 (3), CC-41 (4). Los demás son
  secundarios.
- Medicados: CL-01, CL-02, CL-03 (no permitidos en la última etapa).
- Ojo: el mismo código sale en varias etapas (CL-01 en 1 y 2; CL-03 en 1 y 4).
- MADRES (`Etapa = null`): CM-20 Reposición, CM-30 Gestación, CM-40 Lactación.

## 2. Tests unitarios

```text
python -m unittest discover tests      # 140 tests, todos OK en main
```

| Archivo | Tests | Qué prueba |
|---|---|---|
| `tests/test_validaciones.py` | 56 | Reglas de negocio de pienso: kilos (también «6.000»), silos y capacidad sumada, lotes, catálogo, MADRES, ENGORDE (etapa actual, mínimos, máximos, medicados), granja 404 frente a error de Brain. Usa un Brain falso. |
| `tests/test_matching.py` | 15 | Voz → código con los datos reales: números en letra, «ce ce», nombres, localidades, empates, ruido. |
| `tests/test_opcionales.py` | 13 | Fecha de entrega (corte 13:00, fines de semana, viernes, «día N»), división, info de granja, secundarios, listados. |
| `tests/test_recordatorios.py` | 56 | Fechas y horas válidas e inválidas, futuro, tonos, «a las 2», «para el 1», medianoche, confirmación con dudas, salida, comillas para el reloj. |

¿Por qué tantos tests de funciones puras? Porque las reglas de negocio y las fechas se pueden
probar **sin red, sin LLM y sin reloj** en milisegundos, y porque cuatro personas tocan código
que se usa entre sí: los tests avisan si un cambio rompe algo de otro.

## 3. Pruebas de punta a punta

- `python tools/chat.py PedidoPienso --estado` (o `Recordatorios`): conversación real con el
  LLM y Brain desde la terminal, sin reloj y sin robarle el reloj a Luca (ver fuente 02).
  **Cuidado**: confirmar crea el pedido o el recordatorio de verdad. Para recordatorios de
  prueba se usan fechas lejanas y se cancelan después.
- Con el reloj: solo Luca, con `app.py` y ngrok.

## 4. Checklist oficial de PedidoPienso (todos comprobados con LLM y Brain reales)

| # | Caso | Granja de prueba | Resultado esperado |
|---|---|---|---|
| 1 | Granja no vigente | 0007 | Se rechaza sin crear nada. |
| 2 | Varios lotes activos | 0002 | Enseña los lotes y pregunta cuál, sin elegir. |
| 3 | Más kilos de los que caben en un silo | cualquiera | Pide corregir cantidad o silo. |
| 4 | Pienso de una etapa no permitida en ENGORDE | p. ej. CL-02 en 0001 | Rechaza y sigue capturando. |
| 5 | Menos de 5000 kg | cualquiera | Rechaza y no crea. |
| 6 | Pedido válido confirmado | p. ej. 0001 | Crea exactamente las líneas, silos, kilos y observaciones. |

Otros rechazos que pide la guía y están cubiertos: granja inexistente, granja sin lote activo
(0004), silo que no es de la granja, pienso de otro circuito (CM-xx en ENGORDE o CC-xx en
MADRES), kilos negativos o cero, más de 27000 kg y mezclar varias granjas en un pedido. Ningún
rechazo rompe la conversación: se queda en captura pidiendo el dato corregido.

En la integración del 2026-11-28 también se probó con voz real: «ce ce veintiuno» y
«crecimiento treinta y uno» se resolvieron bien y se creó un pedido exacto. En Recordatorios
se probaron hora pasada, «a las 2» (pregunta mañana/tarde), creación, alarma sin texto y
salir.
