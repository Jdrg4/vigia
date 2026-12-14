"""Aprendizaje continuo: cada noche pasa al entrenamiento lo que Frigate reconoció con mucha seguridad y reentrena.

Frigate guarda cada intento de clasificación (mascota, tipo de objeto o cara) en una carpeta "train" con el nombre
`<evento>-<hora>-<etiqueta>-<puntaje>.webp`. Aquí se eligen solo los intentos que coinciden con lo que el evento
completo terminó diciendo (el consenso de varios cuadros), uno por evento y pocos por clase, para no reforzar un error.
Lo que el usuario etiqueta a mano en la interfaz entra igual en el próximo entrenamiento.
"""
import json
import re
import urllib.request

ATTEMPT = re.compile(r'^(?P<event>\d+\.\d+-[0-9a-z]+)-(?P<ts>\d+\.\d+)-(?P<label>.+)-(?P<score>[\d.]+)\.webp$')


def parse(filename):
    m = ATTEMPT.match(filename)
    if not m:
        return None
    try:
        return m['event'], m['label'], float(m['score'])
    except ValueError:
        return None


def pick(files, verdict, min_score, max_score=1.0, per_class=5, skip=('unknown',)):
    """Elige qué intentos pasar al entrenamiento: {archivo: clase}.

    verdict(evento) devuelve lo que el evento entero concluyó (o None si no se sabe); un intento solo cuenta si dice lo
    mismo, con puntaje en [min_score, max_score]. Uno por evento (el de mejor puntaje) y como mucho per_class por clase.
    """
    best = {}
    for f in files:
        p = parse(f)
        if not p:
            continue
        event, label, sc = p
        if label in skip or not (min_score <= sc <= max_score):
            continue
        if event not in best or sc > best[event][2]:
            best[event] = (f, label, sc)
    chosen, count = {}, {}
    for event, (f, label, sc) in sorted(best.items(), key=lambda kv: -kv[1][2]):
        if count.get(label, 0) >= per_class:
            continue
        if verdict(event) != label:
            continue
        chosen[f] = label
        count[label] = count.get(label, 0) + 1
    return chosen


def http(method, url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b'null')


class Aprendiz:
    """Un pase de aprendizaje sobre los modelos de clasificación y las caras. `call(método, ruta, cuerpo)` es la API."""

    def __init__(self, call, models, faces=True, min_score=0.97, per_class=5, face_min=0.8, face_max=0.95,
                 per_face=3, log=print):
        self.call, self.models, self.faces, self.log = call, models, faces, log
        self.min_score, self.per_class = min_score, per_class
        self.face_min, self.face_max, self.per_face = face_min, face_max, per_face
        self._events = {}

    def event(self, event_id):
        if event_id not in self._events:
            try:
                self._events[event_id] = self.call('GET', '/api/events/%s' % event_id) or {}
            except Exception:
                self._events[event_id] = {}
        return self._events[event_id]

    def verdict(self, model):
        """Lo que el evento concluyó para este modelo: su atributo (data.<modelo>) o, si no, su sub_label."""
        def f(event_id):
            e = self.event(event_id)
            if not e or e.get('false_positive'):
                return None
            d = e.get('data') or {}
            v = d.get(model)
            if v is None:
                s = e.get('sub_label')
                v = s[0] if isinstance(s, (list, tuple)) and s else s
            return v or None
        return f

    def run(self):
        added = 0
        for model in self.models:
            try:
                files = self.call('GET', '/api/classification/%s/train' % model) or []
                chosen = pick(files, self.verdict(model), self.min_score, per_class=self.per_class,
                              skip=('unknown',))
                for f, label in chosen.items():
                    self.call('POST', '/api/classification/%s/dataset/categorize' % model,
                              {'category': label, 'training_file': f})
                if chosen:
                    self.call('POST', '/api/classification/%s/train' % model)
                    self.log('aprendió %s: %s' % (model, ', '.join('%s +%d' % (c, n) for c, n in
                                                                  _count(chosen).items())))
                added += len(chosen)
            except Exception as ex:  # un modelo que falla no frena a los demás
                self.log('aprender %s falló: %s' % (model, ex))
        if self.faces:
            try:
                files = (self.call('GET', '/api/faces') or {}).get('train') or []
                # para caras se toman las seguras pero no perfectas: enseñan ángulos y luces nuevas sin sobreajustar
                chosen = pick(files, self.verdict('__face__'), self.face_min, self.face_max,
                              per_class=self.per_face, skip=('unknown',))
                for f, name in chosen.items():
                    self.call('POST', '/api/faces/train/%s/classify' % name, {'training_file': f})
                if chosen:
                    self.log('aprendió caras: %s' % ', '.join('%s +%d' % kv for kv in _count(chosen).items()))
                added += len(chosen)
            except Exception as ex:
                self.log('aprender caras falló: %s' % ex)
        return added


def _count(chosen):
    out = {}
    for label in chosen.values():
        out[label] = out.get(label, 0) + 1
    return out
