"""Lectura de eventos de Frigate por su API local (puerto 5000, sin autenticación: solo para esta máquina)."""
import json
import urllib.request


def events_url(base, after):
    return '%s/api/events?after=%s&limit=50&include_thumbnails=0' % (base.rstrip('/'), after)


def ready(events, labels):
    """Eventos que ya terminaron (su clip está completo), con clip y de una etiqueta que interesa."""
    return [e for e in events if e.get('end_time') and e.get('has_clip') and e.get('label') in labels]


def fetch(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def list_events(base, after):
    return json.loads(fetch(events_url(base, after)))
