<p align="center">
  <img src="docs/assets/banner.svg" alt="vigia — your camera, your disk, your phone" width="100%">
</p>

<p align="center">
  <a href="LICENSE.md"><img alt="License: FSL-1.1-ALv2" src="https://img.shields.io/badge/license-FSL--1.1--ALv2-2dd4bf"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12%20stdlib-3776ab">
  <img alt="Frigate" src="https://img.shields.io/badge/NVR-Frigate-0b1220">
  <img alt="Telegram" src="https://img.shields.io/badge/alerts-Telegram-229ed9">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-docker%20compose-2496ed">
</p>

<p align="center">
  <b>English</b> · <a href="README.es.md">Español</a>
</p>

---

**vigia records your camera to your own disk and, when someone shows up while you're away, sends the snapshot and the
clip to your Telegram.** No paid cloud, and your video never leaves home, except the alert you send yourself.

It builds on [Frigate](https://frigate.video), a free NVR with person detection, and adds what everyday use needs:
knowing whether you're home (your phone on the Wi-Fi) and alerting you only when you're not, with the video of the moment.

> [!WARNING]
> **Never forward ports on your router.** The Frigate API vigia uses has no password and only listens on the machine
> itself. To watch the camera away from home, use a VPN such as Tailscale.

## Why vigia

- 📼 **Records to your disk.** All video for a week, and anything with people for a month; both are configurable.
- 🧍 **People, not "something moved".** A shadow, the rain or a fan don't trigger alerts.
- 🏠 **Knows whether you're home.** If your phone is on the Wi-Fi it stays quiet; if it's gone for 15 minutes, it alerts.
- 📲 **Telegram with snapshot and clip.** With the camera, the time, and how confident the detector is.
- 🪶 **Lightweight.** The notifier is dependency-free Python; Frigate does the video and the detection.

## How it works

```mermaid
flowchart LR
    C["📷 Camera (RTSP)"] --> F["Frigate<br/>records + detects people"]
    F --> D[("💽 Your disk")]
    F -- "event finished" --> V["vigia"]
    V -- "phone on the Wi-Fi?" --> R["🏠 Home network"]
    V -- "nobody home" --> T["📲 Telegram<br/>snapshot + clip"]
```

1. **Frigate** records the camera and flags when a person appears.
2. **vigia** checks those events every few seconds and looks for your phone on the home network.
3. **If you're away**, it sends the snapshot and the clip to your Telegram bot.

## Quick start

**Requirements:** an always-on Linux box with **Docker** and a disk with room; a camera with **local RTSP video**; and a
Telegram bot (message [@BotFather](https://t.me/BotFather), `/newbot`, and keep the token).

```bash
git clone https://github.com/Jdrg4/vigia && cd vigia
cp .env.example .env                               # camera password, bot token, your phone's MAC
cp frigate/config.example.yml frigate/config.yml   # your camera's IP
docker compose up -d --build
```

Then check `docker logs vigia`: it prints a code, and you send your bot `/start <code>`. It replies and alerts you there
from then on. The code stops anyone else who finds your bot from taking over the alerts. The Frigate UI is at
`https://<machine-ip>:8971` (the initial password is printed in `docker logs frigate`).

### EZVIZ cameras

EZVIZ ships with local video off. To turn it on: app → profile → **Settings → LAN Live View** → the camera → gear →
**Local Service → RTSP**, and disable **image encryption**. The user is `admin` and the password is the verification code
on the label.

### Your phone's MAC

Android: Wi-Fi → your network → details. iPhone: Wi-Fi → (i) → Wi-Fi Address. It's the "private" MAC for that network,
which stays fixed for your home. Separate several with commas in `HOME_DEVICES`. With none set, vigia always alerts.

## Configuration

| Variable (`.env`) | What it's for |
|---|---|
| `FRIGATE_CAM_PASSWORD` | Password of the camera's local video |
| `VIGIA_STORAGE` | Recordings folder. If it is another disk, Docker must wait for it to mount (`RequiresMountsFor=` in `docker.service`); otherwise Frigate records underneath it, on the system disk |
| `LIBVA_DRIVER_NAME` | `iHD` on Intel 6th gen or newer; `i965` on 4th-5th gen |
| `TELEGRAM_TOKEN` / `TELEGRAM_CHAT_ID` | The bot; the chat is learned from `/start <code>` |
| `HOME_DEVICES` | MACs of the household phones |
| `AWAY_AFTER_MIN` | Minutes without seeing a phone before the house counts as empty (15) |
| `LABELS` | What alerts: `person`, `car`, `dog`… (Frigate labels) |
| `IGNORE_SUB_LABELS` | What the `mascotas` classifier marks and vigia skips (`gato,perro,none`) |
| `MIN_SCORE` | Minimum detector score to alert (0 = Frigate's) |
| `APRENDER_HORA` / `APRENDER_MODELOS` | Hour (0-23, or `no`) of the nightly learning pass, and the models it covers |
| `TZ` | Time zone for the alert time, e.g. `America/Bogota` |

Retention and what gets detected are set in `frigate/config.yml` (`record` and `objects`).

### If dogs, cats or objects arrive as "person"

Frigate's CPU detector is generic: a cat right against the lens, a big dog or clothes hanging at night look like people
to it, with the same scores as a real person (it never goes above 0.84). Raising the threshold doesn't help: real people
get dropped. What does help is a **classifier trained on your own camera's pictures**:

1. The template ships `classification.custom.mascotas`: it checks every "person" and sets `persona`, `gato` (cat),
   `perro` (dog) or `none` (object or background).
2. Train it in Frigate → **Classification** → `mascotas`: in "Recent" assign each picture to its class (mistakes above
   all) and hit **Train**. 20-30 pictures per class already help; retrain when a new mistake shows up.
3. vigia doesn't alert when the classifier said `gato`, `perro` or `none` (`IGNORE_SUB_LABELS`), unless the detector
   was sure (0.8 or more): it could be someone walking the dog.
4. Also tracking `dog` and `cat` (`objects.track`) helps the detector name them right from the start.

### Who is who: pets and people by name

- **Pets:** the `quien` model names each cat or dog (one class per pet under Classification → `quien`). Outside
  animals get their own class (e.g. `gato_vecino`), so you know they're not yours. A class can be renamed without
  losing its pictures.
- **People:** Frigate's face recognition collects faces under **Faces → Train**; give each one its name. The alert
  says "Jose en entrada" and, when it doesn't know the face, "Persona desconocida en entrada" (unknown person).
- **Learns on its own:** every night (`APRENDER_HORA`) vigia moves into training what Frigate recognized with high
  confidence and the whole event confirms: one crop per event and a few per class, so a mistake isn't reinforced. For
  faces it takes the confident but not perfect ones (0.80-0.95), which teach new angles and lighting. If something
  went in wrong, delete it from the class in the UI.

To swap the detector itself for a better one there's [Frigate+](https://frigate.video/plus/) (paid).

## Security

| Control | What happens |
|---|---|
| **Secrets out of the repo** | `.env` and `frigate/config.yml` are git-ignored; the camera password reaches Frigate through an environment variable. |
| **Local-only API** | Frigate's password-less API listens on `127.0.0.1`; the web UI (8971) requires a login. |
| **Video stays home** | Only each alert's snapshot and clip leave the house, to your own bot. |
| **Privacy law** | If the camera records other people (staff, visitors), most jurisdictions require a visible CCTV notice. |

## Roadmap

| | What | |
|---|---|---|
| ✅ | Local recording and person detection | Frigate |
| ✅ | Telegram alerts with snapshot and clip, only when nobody's home | vigia |
| ⬜ | Bot commands | `/status`, `/snapshot` (live), `/pause` |
| ⬜ | Zones | Alert only when someone enters a zone (the door, not the street) |
| ⬜ | Watch the camera on the TV | Integration with [tvlibre](https://github.com/Jdrg4/tvlibre) |

## Prior art

[frigate-notify](https://github.com/0x2142/frigate-notify) sends Frigate alerts to many services. vigia does one thing:
alert with the clip only when nobody is home, simple to set up.

## Contributing

Issues and pull requests are welcome. Start with [CLAUDE.md](CLAUDE.md): it's the project guide (architecture,
commands, measured gotchas and the pre-PR checklist), useful whether or not you use a coding agent.

```bash
python -m unittest discover -s tests -v
```

If vigia is useful to you, **a ⭐ helps a lot**: it's how others find it.

## License

vigia is **source-available** under the [Functional Source License 1.1](LICENSE.md) (FSL-1.1-ALv2):

- ✅ Use it, modify it and self-host it, at home or at your company.
- ❌ Don't offer it, or a modified version, as a competing product or service.
- ⏳ Each version becomes **Apache 2.0** two years after it's published.
