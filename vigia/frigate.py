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
    """El sub_label del objeto en minúsculas: un nombre (cara o mascota) o, en versiones viejas, el tipo."""
    s = e.get('sub_label')
    if isinstance(s, (list, tuple)):
        s = s[0] if s else None
    return (s or '').strip().lower()


TYPE_MODEL = 'mascotas'  # clasificador que dice qué es de verdad una "persona": persona, gato, perro o none
TYPES = ('persona', 'gato', 'perro', 'none')


def kind(e, model=TYPE_MODEL):
    """Qué dijo el clasificador de tipo. Se guarda como atributo (data.<modelo>) para dejar el sub_label libre para
    el nombre que pone el reconocimiento de caras; los eventos viejos lo traen en el sub_label."""
    v = (e.get('data') or {}).get(model)
    if v:
        return str(v).strip().lower()
    s = sub_label(e)
    return s if s in TYPES else ''


def kind_score(e, model=TYPE_MODEL):
    d = e.get('data') or {}
    if d.get(model):
        return d.get(model + '_score')
    return d.get('sub_label_score') if sub_label(e) in TYPES else None


def name(e):
    """Quién es, si Frigate lo reconoció: una cara registrada o una mascota ("Kakashi"). Vacío si no se sabe."""
    s = e.get('sub_label')
    if isinstance(s, (list, tuple)):
        s = s[0] if s else None
    s = (s or '').strip()
    return '' if s.lower() in TYPES + ('unknown',) else s


SURE = 0.8  # con este puntaje o más el detector manda: un clasificador no le quita la persona (¿alguien con su perro?)


def is_other(e, subs=('gato', 'perro', 'none')):
    """El clasificador dijo que no es persona y el detector tampoco estaba seguro."""
    return kind(e) in subs and score(e) < SURE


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
