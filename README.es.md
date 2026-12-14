<p align="center">
  <img src="docs/assets/banner.svg" alt="vigia — tu cámara, tu disco, tu celular" width="100%">
</p>

<p align="center">
  <a href="LICENSE.md"><img alt="Licencia: FSL-1.1-ALv2" src="https://img.shields.io/badge/licencia-FSL--1.1--ALv2-2dd4bf"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12%20stdlib-3776ab">
  <img alt="Frigate" src="https://img.shields.io/badge/NVR-Frigate-0b1220">
  <img alt="Telegram" src="https://img.shields.io/badge/avisos-Telegram-229ed9">
  <img alt="Autoalojado" src="https://img.shields.io/badge/autoalojado-docker%20compose-2496ed">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Español</b>
</p>

---

**vigia graba tu cámara en tu propio disco y, si alguien aparece cuando no estás en casa, te manda a Telegram la foto
y el clip.** Sin nube de pago y sin que el video salga de tu casa, salvo el aviso que te mandas a ti mismo.

Usa [Frigate](https://frigate.video), un grabador libre con detección de personas, y le agrega lo que falta para el día
a día: saber si estás en casa (tu celular en el wifi) y avisarte solo cuando no estás, con el video del momento.

> [!WARNING]
> **No abras puertos en el router.** La API de Frigate que usa vigia no tiene clave y solo escucha en la propia
> máquina. Para ver la cámara fuera de casa usa una VPN como Tailscale.

## Por qué vigia

- 📼 **Graba en tu disco.** Todo el video una semana y lo que tuvo personas un mes; se cambia en la configuración.
- 🧍 **Personas, no "algo se movió".** Una sombra, la lluvia o el ventilador no disparan avisos.
- 🏠 **Sabe si estás en casa.** Si tu celular está en el wifi, no molesta; si no aparece en 15 minutos, empieza a avisar.
- 📲 **Telegram con foto y clip.** Con la cámara, la hora y qué tan seguro está el detector.
- 🪶 **Liviano.** El avisador es Python sin dependencias; Frigate hace el video y la detección.

## Cómo funciona

```mermaid
flowchart LR
    C["📷 Cámara (RTSP)"] --> F["Frigate<br/>graba + detecta personas"]
    F --> D[("💽 Tu disco")]
    F -- "evento terminado" --> V["vigia"]
    V -- "¿celular en el wifi?" --> R["🏠 Red de la casa"]
    V -- "nadie en casa" --> T["📲 Telegram<br/>foto + clip"]
```

1. **Frigate** graba la cámara y marca cuándo aparece una persona.
2. **vigia** revisa esos eventos cada pocos segundos y mira si tu celular está en la red de la casa.
3. **Si no estás**, te manda la foto y el clip del momento a tu bot de Telegram.

## Arranque rápido

**Requisitos:** un equipo Linux que quede prendido, con **Docker** y un disco con espacio; una cámara con **video
local por RTSP**; y un bot de Telegram (escríbele a [@BotFather](https://t.me/BotFather), `/newbot`, y guarda el token).

```bash
git clone https://github.com/Jdrg4/vigia && cd vigia
cp .env.example .env                               # contraseña de la cámara, token del bot, MAC de tu celular
cp frigate/config.example.yml frigate/config.yml   # la IP de tu cámara
docker compose up -d --build
```

Después mira `docker logs vigia`: muestra un código, y le escribes a tu bot `/start <código>`. Te responde y desde ahí
avisa. El código evita que otra persona que encuentre tu bot se quede con los avisos. La interfaz de Frigate queda en
`https://<ip-del-equipo>:8971` (la clave inicial sale en `docker logs frigate`).

### Cámaras EZVIZ

Las EZVIZ traen el video local apagado. Para encenderlo: app → perfil → **Configuración → Vista en vivo LAN** → la
cámara → engranaje → **Servicio local → RTSP**, y desactiva el **cifrado de imagen**. El usuario es `admin` y la
contraseña es el código de verificación de la etiqueta.

### La MAC de tu celular

Android: Wi-Fi → tu red → detalles. iPhone: Wi-Fi → (i) → Dirección Wi-Fi. Es la "MAC aleatoria" de esa red, que es fija
para tu casa. Varias se separan con coma en `HOME_DEVICES`. Si no pones ninguna, vigia avisa siempre.

## Configuración

| Variable (`.env`) | Para qué |
|---|---|
| `FRIGATE_CAM_PASSWORD` | Contraseña del video local de la cámara |
| `VIGIA_STORAGE` | Carpeta de las grabaciones. Si es otro disco, Docker debe esperar a que se monte (`RequiresMountsFor=` en `docker.service`): si no, Frigate graba debajo, en el disco del sistema |
| `LIBVA_DRIVER_NAME` | `iHD` en Intel de 6ª generación o más; `i965` en 4ª-5ª |
| `TELEGRAM_TOKEN` / `TELEGRAM_CHAT_ID` | El bot; el chat se aprende con `/start <código>` |
| `HOME_DEVICES` | MAC de los celulares de la casa |
| `AWAY_AFTER_MIN` | Minutos sin ver un celular para dar la casa por sola (15) |
| `LABELS` | Qué avisa: `person`, `car`, `dog`… (de las de Frigate) |
| `IGNORE_SUB_LABELS` | Lo que el clasificador `mascotas` marca y no avisa (`gato,perro,none`) |
| `MIN_SCORE` | Puntaje mínimo del detector para avisar (0 = el de Frigate) |
| `APRENDER_HORA` / `APRENDER_MODELOS` | Hora (0-23, o `no`) del aprendizaje nocturno y los modelos que revisa |
| `TZ` | Zona horaria de la hora de los avisos, p. ej. `America/Bogota` |

Cuánto se guarda y qué se detecta se ajusta en `frigate/config.yml` (secciones `record` y `objects`).

### Si llegan avisos de perros, gatos u objetos como "persona"

El detector de Frigate (el de CPU) es genérico: un gato pegado al lente, un perro grande o ropa colgada de noche le
parecen personas, con puntajes iguales a los de una persona real (nunca pasa de 0.84). Subir el umbral no sirve: se
pierden personas de verdad. Lo que sí sirve es un **clasificador entrenado con fotos de tu cámara**:

1. En la plantilla viene `classification.custom.mascotas`: revisa cada "persona" y le pone `persona`, `gato`, `perro`
   o `none` (objeto o fondo).
2. Entrénalo en Frigate → **Clasificación** → `mascotas`: en "Recientes" asigna cada foto a su clase (sobre todo los
   errores) y dale **Entrenar**. Con 20-30 fotos por clase ya mejora; vuelve a hacerlo cuando aparezca un error nuevo.
3. vigia no avisa si el clasificador dijo `gato`, `perro` o `none` (`IGNORE_SUB_LABELS`), salvo que el detector
   estuviera seguro (0.8 o más): podría ser alguien que lleva al perro.
4. Seguir también `dog` y `cat` (`objects.track`) ayuda a que el detector los nombre bien desde el principio.

### Quién es quién: mascotas y personas por nombre

- **Mascotas:** el modelo `quien` le pone nombre a cada gato o perro (una clase por mascota en Clasificación →
  `quien`). Los animales de afuera llevan su propia clase (p. ej. `gato_vecino`): así se sabe que no son tuyos. Una
  clase se renombra sin perder sus fotos.
- **Personas:** el reconocimiento de caras de Frigate junta las caras en **Caras → Entrenar**; asígnale a cada una su
  nombre. El aviso dice "Jose en entrada" y, si no reconoce la cara, "Persona desconocida en entrada".
- **Aprende solo:** cada noche (`APRENDER_HORA`) vigia pasa al entrenamiento lo que Frigate reconoció con mucha
  seguridad y que el evento entero confirma: un recorte por evento y pocos por clase, para no reforzar un error. En
  caras toma las seguras pero no perfectas (0.80-0.95), que son las que le enseñan ángulos y luces nuevas. Si algo
  entró mal, bórralo de la clase en la interfaz.

Para cambiar el detector mismo por uno mejor está [Frigate+](https://frigate.video/plus/) (de pago).

## Seguridad

| Control | Qué pasa |
|---|---|
| **Claves fuera del repo** | `.env` y `frigate/config.yml` están en `.gitignore`; la contraseña de la cámara llega a Frigate por variable de entorno. |
| **API solo local** | La API sin clave de Frigate escucha en `127.0.0.1`; la interfaz web (8971) pide usuario y contraseña. |
| **El video no sale** | Solo salen la foto y el clip de cada aviso, hacia tu propio bot. |
| **Ley de datos** | En Colombia (Ley 1581), si la cámara graba a otras personas (empleados, visitas), pon un aviso visible de videovigilancia. |

## Hoja de ruta

| | Qué | |
|---|---|---|
| ✅ | Grabación local y detección de personas | Frigate |
| ✅ | Avisos por Telegram con foto y clip, solo si no hay nadie | vigia |
| ⬜ | Comandos en el bot | `/estado`, `/foto` (foto en vivo), `/pausar` |
| ⬜ | Zonas | Avisar solo si la persona entra a una zona (la puerta, no la calle) |
| ⬜ | Ver la cámara en la TV | Integración con [tvlibre](https://github.com/Jdrg4/tvlibre) |

## Antecedentes

[frigate-notify](https://github.com/0x2142/frigate-notify) manda avisos de Frigate a muchos servicios. vigia hace una
sola cosa: avisar con el clip solo cuando no hay nadie en casa, en español y fácil de montar.

## Contribuir

Issues y pull requests son bienvenidos. Empieza por [CLAUDE.md](CLAUDE.md): es la guía del proyecto (arquitectura,
comandos, trampas medidas y la lista de comprobaciones antes de abrir un PR), y sirve uses o no un agente de código.

```bash
python -m unittest discover -s tests -v
```

Si vigia te sirve, **una ⭐ ayuda mucho**: es como otros lo encuentran.

## Licencia

vigia es **source-available** bajo la [Functional Source License 1.1](LICENSE.md) (FSL-1.1-ALv2):

- ✅ Úsalo, modifícalo y alójalo tú mismo, en tu casa o en tu empresa.
- ❌ No lo ofrezcas, ni una versión modificada, como producto o servicio que compita con él.
- ⏳ Cada versión pasa a **Apache 2.0** dos años después de publicarse.
