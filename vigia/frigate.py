"""Lectura de eventos de Frigate por su API local (puerto 5000, sin autenticación: solo para esta máquina)."""
import json
import urllib.request


def events_url(base, after):
    return '%s/api/events?after=%s&limit=50&include_thumbnails=0' % (base.rstrip('/'), after)


def score(e):
    """Mejor puntaje que el modelo le dio al objeto en todo el evento (0 a 1)."""
    d = e.get('data') or {}
    return d.get('top_score') or e.get('top_score') or d.get('score') or 0


def sub_label(e):
    """Lo que dijo un clasificador propio de Frigate sobre el objeto ("gato", "persona"…), en minúsculas."""
    s = e.get('sub_label')
    if isinstance(s, (list, tuple)):
        s = s[0] if s else None
    return (s or '').strip().lower()


SURE = 0.8  # con este puntaje o más el detector manda: un clasificador no le quita la persona (¿alguien con su perro?)


def is_other(e, subs=('gato', 'perro', 'none')):
    """El clasificador dijo que no es persona y el detector tampoco estaba seguro."""
    return sub_label(e) in subs and score(e) < SURE


def ready(events, labels, min_score=0, ignore_sub=()):
    """Eventos que ya terminaron (su clip está completo), con clip, de una etiqueta que interesa y con puntaje
    suficiente, y que un clasificador propio no haya marcado como otra cosa (p. ej. sub_label "gato")."""
    return [e for e in events if e.get('end_time') and e.get('has_clip') and e.get('label') in labels
            and not e.get('false_positive') and score(e) >= min_score and not is_other(e, ignore_sub)]


def fetch(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def list_events(base, after):
    return json.loads(fetch(events_url(base, after)))
