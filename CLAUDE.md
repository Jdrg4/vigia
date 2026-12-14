# vigia: guía para colaboradores (y agentes)

Frigate graba una cámara RTSP y detecta personas; el servicio `vigia` lee sus eventos y, si no hay nadie en casa (ningún
celular de la casa en la red), manda a Telegram la foto y el clip. Todo corre con `docker compose` en un equipo de la casa.

## Comandos

```bash
python -m unittest discover -s tests -v      # toda la suite (sin red: todo lo externo es inyectable)
docker compose up -d --build                  # Frigate + vigia
docker logs -f vigia                          # qué está haciendo el avisador
```

## Arquitectura

| Pieza | Responsabilidad |
|---|---|
| `docker-compose.yml` | Frigate (graba, detecta, API local en `127.0.0.1:5000`) y vigia (`network_mode: host`) |
| `frigate/config.example.yml` | Plantilla de Frigate; la contraseña de la cámara va como `{FRIGATE_CAM_PASSWORD}` |
| `vigia/frigate.py` | URL y lectura de eventos; `ready()` filtra los terminados, con clip y de las etiquetas pedidas |
| `vigia/presence.py` | ¿Hay alguien en casa? MAC de los celulares en `/proc/net/arp`, con margen `away_after` |
| `vigia/telegram.py` | Bot por la API HTTP con stdlib: multipart, `/start <código>` para aprender el chat |
| `vigia/main.py` | `Vigia.tick()`: eventos nuevos → aviso si nadie está; estado en `state.json` (escritura atómica) |
| `vigia/aprende.py` | Aprendizaje nocturno: pasa al entrenamiento lo reconocido con seguridad (mascotas y caras) y reentrena |

## Reglas

- **El avisador es Python con solo la biblioteca estándar.** Nada de `pip install`; el contenedor solo agrega `tzdata`.
- **Ningún secreto en el repo.** Contraseñas, tokens, IPs y MACs reales van en `.env` y `frigate/config.yml`
  (ignorados). Los ejemplos usan una IP inventada y valores vacíos.
- **Un fallo nunca tumba el bucle.** Si falla la foto, se intenta el clip; si falla el clip, se avisa con texto.
- **Un evento visto estando en casa cuenta como visto:** no debe llegar tarde al salir.
- **El chat solo se vincula con `/start <código>`**: el usuario del bot es público y el código solo sale en los
  registros del servidor. Nunca aceptar un `/start` a secas.
- **Lo externo se inyecta** (`list_events`, `fetch`, `is_home`, `clock`, el bot) para probar sin red.

## Lo medido en hardware real

- En Frigate reciente, `detect.enabled` viene **apagado** si no se escribe: sin él, la cámara graba pero no hay eventos.
- Las cámaras **EZVIZ** traen el RTSP apagado; se enciende en la app (Vista en vivo LAN → Servicio local) y hay que
  quitar el cifrado de imagen. Rutas: `/h264/ch1/main/av_stream` (grabar) y `/h264/ch1/sub/av_stream` (detectar).
- La gráfica Intel de 4ª-5ª generación necesita `LIBVA_DRIVER_NAME=i965`; con `iHD` no decodifica.
- El equipo puede estar en UTC: la hora de los avisos sale de `TZ`, no de la del sistema.
- Si `VIGIA_STORAGE` está en otro disco con `nofail` y Docker arranca antes de montarlo, Frigate graba en la carpeta vacía de debajo, en el disco del sistema, sin dar error. Se evita con `RequiresMountsFor=` en `docker.service`.
- Los celulares duermen el wifi a ratos: por eso "en casa" dura `AWAY_AFTER_MIN` desde la última vez que se vio la MAC.

## Antes de abrir un PR

- [ ] `python -m unittest discover -s tests -v` en verde.
- [ ] Si tocaste el avisador: probado con una cámara real (un evento de persona llega a Telegram con foto y clip).
- [ ] Ningún dato real en lo que subes: `git grep -nE '192\.168\.[0-9]+\.[0-9]+' -- . ':!*.example*' ':!tests'` vacío (los tests usan datos inventados).
- [ ] El README (los dos idiomas) sigue diciendo la verdad sobre lo que cambiaste.
