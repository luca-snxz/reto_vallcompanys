# 2026-11-29: el servidor del reloj se arranca con `tools/servidor.py`

Al pasar el servidor al PC de Samuel (F2-08) hubo que repetir a mano cinco pasos y salió algo
distinto en cada PC (el reloj en COM8 en vez de COM5, Python 3.13, ngrok sin token). Para que
cualquiera del equipo pueda ser el PC principal:

```powershell
.\ngrok.exe config add-authtoken TU_TOKEN   # una vez por PC
python -X utf8 tools/servidor.py
```

- Comprueba Python (3.11 o más), Flask y requests, `DEVICE_ID`, que el puerto esté libre y que
  ngrok tenga token. `--comprobar` solo hace esto.
- Pregunta si el PC anterior ya ha parado (un solo reloj: gana la última URL registrada).
- Abre ngrok (o usa el que ya esté abierto hacia ese puerto), escribe **solo**
  `PUBLIC_ENDPOINT_URL` en `config.py` y lo marca con `git update-index --skip-worktree`.
- Arranca `python app.py` **sin tocarlo** y comprueba que la URL pública llega a `/agent`.

No cambia nada de lo que la organización prohíbe: `app.py`, `BRAIN_*` y
`AUTO_REGISTER_ON_STARTUP` quedan igual. Los pasos a mano de la guía siguen valiendo.

`tools/flashear_reloj.py` busca solo el puerto USB del reloj (fabricante Espressif) y encuentra
arduino-cli también si se instaló con winget.
