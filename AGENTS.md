# AGENTS.md

La guía completa del proyecto está en [CLAUDE.md](CLAUDE.md): léela antes de cambiar nada.

Reglas no negociables:

- El avisador (`vigia/`) usa solo la biblioteca estándar de Python.
- Ningún secreto ni dato real (contraseñas, tokens, IPs, MACs) en el repo: van en `.env` y `frigate/config.yml`.
- `python -m unittest discover -s tests -v` en verde antes de cada commit.
