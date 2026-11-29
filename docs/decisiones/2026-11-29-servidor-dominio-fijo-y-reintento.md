# 2026-11-29: `tools/servidor.py` con dominio fijo de ngrok, Brain caído y reintento del registro

- Quién: luca-snxz (Luca, vía Claude), al pasar el servidor del PC de Samuel al de Luca (F2-14).
- Amplía: `2026-11-29-arrancar-servidor-con-script.md`.

## Qué pasó

A las 04:34 del 29/11, al arrancar en el PC de Luca:

1. **Brain daba 502** (su Azure Application Gateway) en todas las rutas. `app.py` se registra una
   sola vez al arrancar: ese intento falló y nada lo repetía.
2. `servidor.py` decía «no contesta desde fuera». No era verdad: el cortafuegos de la red de la
   HackEPS corta `*.ngrok-free.app` (página «Application Control Violation») **solo para las
   peticiones que salen de la red**. `*.ngrok-free.dev` y `*.ngrok.io` pasan. Samuel, en la misma
   red, usaba un dominio fijo `.ngrok-free.dev` y por eso su comprobación funcionaba. A Luca ngrok
   le da una URL al azar `.ngrok-free.app`; Brain, que llama desde fuera, sí llega (las URLs de la
   misma IP funcionaron con el reloj antes).

## Decisión

En `tools/servidor.py` (sin tocar `app.py`, `config.py` salvo la URL, ni `BRAIN_*`):

- **`NGROK_DOMAIN`** (opcional, en `.env` o variable de entorno; nunca a git): si está, ngrok se
  abre con `--url=https://<dominio>`.
- **Mira si Brain contesta** al empezar (GET a la raíz, solo lectura) y lo dice claro.
- **Reintenta el registro** con la ruta `/register` que ya trae `app.py`, cada 30 s y solo cuando
  Brain contesta (si no, `app.py` escribe un traceback por intento), **hasta el primer éxito**.
  No reintenta para siempre: un PC viejo que se queda abierto le quitaría el reloj al nuevo.
- **Si la URL pública no contesta**, mira si es la página del cortafuegos y lo explica en vez de
  decir que está roto.
- Los mensajes salen en orden (`line_buffering`).

Cómo arrancar y mover el servidor: `docs/SERVIDOR.md`. CLAUDE.md ya no dice de quién es el PC
principal: es el que tiene `tools/servidor.py` abierto (está en `docs/tareas/FASE2.md`).

Tests: `tests/test_f2_11_servidor.py` (sin red). También se ha cambiado la URL real de ngrok de
Samuel que había en esos tests por `xxx-yyy-zzz.ngrok-free.dev` (la URL no va a GitHub).
