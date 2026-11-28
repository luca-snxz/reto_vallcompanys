# El firmware se carga con `tools/flashear_reloj.py`

- Fecha: 2026-11-28
- Quién: luca-snxz (Luca, vía Claude)
- Sustituye a: cargar a mano desde el Arduino IDE cambiando la `X` en el repo

## Decisión
- `python -X utf8 tools/flashear_reloj.py` copia `watch_chatbot/` a una carpeta temporal, cambia
  la `X` por el número de `config.DEVICE_ID` (raton8 → 8) en `DEVICE_ID`, `DEFAULT_WIFI_SSID` y
  `DEFAULT_WIFI_PASS` de esa copia, compila con arduino-cli y lo carga por USB (`COM5` por
  defecto, `--puerto` para otro). `--solo-compilar` comprueba que compila sin tocar el reloj.
- Si alguna de las tres variables no está exactamente una vez con la `X`, para y no compila.
- Apunta en `registros/reloj-firmware.txt` (fuera de git) la fecha y la versión
  (`rama@commit`) que lleva el reloj.
- Placa: `esp32:esp32:esp32s3`, `PartitionScheme=huge_app`, `PSRAM=opi`, como dice
  `watch_chatbot/GUIA_PERSONALIZACION_RELOJ.md`.

## Por qué
- La organización solo deja cambiar la `X` por el 8, y solo en la copia que se carga: en el repo
  se queda la `X`. Hacerlo a mano en el repo acaba subido a GitHub tarde o temprano.
- Una de las causas de las respuestas raras era un reloj con un firmware viejo. Con el registro
  se sabe qué versión lleva.

## A quién afecta
Quien cargue el reloj (hay uno solo: avisar en la mesa antes). No cambia ningún archivo del
firmware.
