# El servidor del reloj: arrancarlo y moverlo de un PC a otro

Hay **un solo reloj** (`raton8`) y Brain le manda los mensajes a la **última URL registrada**.
Por eso solo un PC a la vez tiene el servidor: el **PC principal** es el que tiene
`tools/servidor.py` abierto. Los demás prueban con `python tools/chat.py PedidoPienso` (o
`Recordatorios`) y `python -X utf8 tools/escenarios.py`, que no registran nada.

## Arrancar

```powershell
python -X utf8 tools/servidor.py
```

Hace, en orden: revisa el PC (Python 3.11 o más, Flask, `DEVICE_ID`, puerto libre, ngrok con
token), mira si Brain contesta, abre ngrok, pone la URL en `config.py` (marcado con
`skip-worktree`: la URL nunca se sube), arranca `python app.py` (sin tocarlo) y comprueba que se
ha registrado en Brain. Ctrl+C para todo.

`--comprobar` solo revisa el PC; `--si` no pregunta si el PC anterior ya ha parado.

## Preparar un PC (una vez)

1. `git pull` y `python -m pip install -r requirements.txt`.
2. Token de ngrok de **tu** cuenta: `.\ngrok.exe config add-authtoken TU_TOKEN` (de
   dashboard.ngrok.com). Nunca a git.
3. **Recomendado: dominio fijo de ngrok.** En dashboard.ngrok.com → *Domains*, la cuenta gratis
   tiene uno (`algo.ngrok-free.dev`). Ponlo en el `.env` de la raíz (no va a git):

   ```text
   NGROK_DOMAIN=algo.ngrok-free.dev
   ```

   Sirve para dos cosas: la URL no cambia en cada arranque, y no cae en redes que bloquean
   `*.ngrok-free.app` (la de la HackEPS lo hace, ver abajo). Sin él también funciona.
4. Para la copia en Telegram, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` en el mismo `.env`
   (opcional; se copia a mano entre PCs).

## Mover el servidor a otro PC

1. **En el PC viejo:** Ctrl+C en `tools/servidor.py` (o cerrar `app.py` y ngrok).
2. **En el PC nuevo:** `git pull` y `python -X utf8 tools/servidor.py`. Se registra solo: desde
   ese momento el reloj habla con este PC.
3. El firmware **no** hay que cargarlo otra vez al cambiar de PC: el reloj habla con Brain, no con
   el PC. Solo si ha cambiado el firmware: `python -X utf8 tools/flashear_reloj.py` con el reloj
   por USB (busca solo el puerto: COM5 en el PC de Luca, COM8 en el de Samuel).
4. Apuntarlo en `docs/tareas/FASE2.md` («Quién está en qué»).

Si el PC viejo no para, no se rompe nada: gana el último que se registró. Por eso
`servidor.py` reintenta el registro **solo hasta el primer éxito**, nunca en bucle: si no, un PC
olvidado le volvería a quitar el reloj al nuevo.

## Qué significa cada aviso

| Aviso | Qué pasa | Qué hacer |
|---|---|---|
| «Brain no contesta (502)» | El servidor de la organización está caído (su pasarela de Azure da 502). No es nuestro | Nada: el script deja `app.py` abierto y reintenta el registro cada 30 s. Cuando vuelva, sale «Registrado en Brain». Avisar a la organización si dura |
| «la red de este PC bloquea …ngrok-free.app» | El cortafuegos de la red corta ese dominio **solo para lo que sale de este PC**. Brain llama desde fuera y sí llega | Nada para que funcione. Para poder comprobarlo desde aquí: `NGROK_DOMAIN` con un `.ngrok-free.dev` |
| «no contesta desde fuera» (sin cortafuegos) | ngrok o `app.py` no van | Mirar la ventana; reiniciar |
| «El puerto 5000 está ocupado» | Ya hay un `app.py` abierto en este PC | Cerrarlo (o `LOCAL_PORT` en `config.py`) |
| «ngrok no ha dado URL» | Otro PC tiene ngrok abierto con la misma cuenta, o `NGROK_DOMAIN` no es de tu cuenta | Cerrar el otro ngrok; revisar el dominio |

## Comprobar que llega de verdad

Con «Registrado en Brain» en pantalla, decir al reloj «Dime las granjas para pedir pienso» (las
consultas sueltas Brain no siempre nos las pasa, F2-09) y mirar:

```powershell
python -X utf8 tools/conversaciones.py
```

Decisiones: `docs/decisiones/2026-11-29-arrancar-servidor-con-script.md` y
`docs/decisiones/2026-11-29-servidor-dominio-fijo-y-reintento.md`.
