"""Bucle de vigia: lee eventos de Frigate y, si no hay nadie en casa, avisa por Telegram con foto y clip."""
import json
import secrets
import os
import sys
import time

from vigia import frigate, presence, telegram

LABELS_ES = {'person': 'Persona', 'persona': 'Persona', 'car': 'Carro', 'dog': 'Perro', 'perro': 'Perro',
             'cat': 'Gato', 'gato': 'Gato', 'motorcycle': 'Moto', 'bicycle': 'Bicicleta'}
WINDOW = 1800  # se miran los eventos de la última media hora: uno largo aparece al terminar


def caption(e):
    hora = time.strftime('%H:%M', time.localtime(e['start_time']))
    data = e.get('data') or {}
    # el clasificador "mascotas" deja persona/gato/perro en sub_label; gato o perro solo si el detector dudó
    sub = frigate.sub_label(e)
    use_sub = sub == 'persona' or frigate.is_other(e, ('gato', 'perro'))
    label = sub if use_sub else e['label']
    score = (data.get('sub_label_score') if use_sub else None) or frigate.score(e)
    pct = ' · %d%%' % round(score * 100) if score else ''
    return '%s en %s%s · %s' % (LABELS_ES.get(label, label), e['camera'], pct, hora)


class Vigia:
    def __init__(self, state_path, labels, bot, chat_id, list_events, fetch, frigate_url, is_home,
                 clock=time.time, log=print, min_score=0, ignore_sub=()):
        self.state_path, self.labels, self.bot, self.min_score = state_path, labels, bot, min_score
        self.ignore_sub = {s.lower() for s in ignore_sub}
        self.list_events, self.fetch, self.base, self.is_home = list_events, fetch, frigate_url.rstrip('/'), is_home
        self.clock, self.log = clock, log
        try:
            with open(state_path, encoding='utf-8') as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        self.seen = list(st.get('seen') or [])
        self.chat_id = chat_id or st.get('chat_id')

    def save(self):
        tmp = self.state_path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'seen': self.seen[-500:], 'chat_id': self.chat_id}, f)
        os.replace(tmp, self.state_path)

    def notify(self, e):
        cap = caption(e)
        url = '%s/api/events/%s/' % (self.base, e['id'])
        try:
            self.bot.photo(self.chat_id, self.fetch(url + 'snapshot.jpg'), cap)
        except Exception as ex:  # sin foto igual se intenta el clip
            self.log('foto falló: %s' % ex)
        try:
            self.bot.video(self.chat_id, self.fetch(url + 'clip.mp4'), cap)
        except Exception as ex:
            self.log('clip falló: %s' % ex)
            self.bot.text(self.chat_id, '(No pude bajar el clip de este aviso: %s)' % str(ex)[:120])

    def tick(self):
        new = [e for e in frigate.ready(self.list_events(self.clock() - WINDOW), self.labels, self.min_score,
                                     self.ignore_sub) if e['id'] not in self.seen]
        if not new:
            return
        home = self.is_home()
        for e in sorted(new, key=lambda x: x['start_time']):
            self.seen.append(e['id'])  # visto en casa también cuenta: no llega tarde al salir
            if not home and self.chat_id:
                self.notify(e)
        self.save()


def env_list(name):
    return [x.strip() for x in (os.environ.get(name) or '').split(',') if x.strip()]


def wait_for_chat(bot, log):
    """Sin TELEGRAM_CHAT_ID: espera "/start <código>" (el código solo sale en estos registros) y recuerda ese chat."""
    code = secrets.token_hex(3)
    log('Para activar el bot, escríbele en Telegram:  /start %s' % code)
    offset = None
    while True:
        try:
            chat, last = telegram.start_chat(bot.updates(offset), code)
        except Exception as ex:
            log('Telegram no respondió: %s' % ex)
            time.sleep(10)
            continue
        if last is not None:
            offset = last + 1
        if chat:
            bot.text(chat, 'Listo: te aviso aquí cuando la cámara vea a alguien y no estés en casa.')
            return chat
        time.sleep(3)


def main():
    log = lambda m: print(time.strftime('%Y-%m-%d %H:%M:%S'), m, flush=True)
    token = os.environ.get('TELEGRAM_TOKEN')
    if not token:
        sys.exit('Falta TELEGRAM_TOKEN en el .env')
    base = os.environ.get('FRIGATE_URL', 'http://127.0.0.1:5000')
    bot = telegram.Bot(token)
    who = presence.Presence(env_list('HOME_DEVICES'), away_after=int(os.environ.get('AWAY_AFTER_MIN', '15')) * 60)
    v = Vigia(state_path=os.environ.get('STATE_PATH', '/data/state.json'),
              labels=set(env_list('LABELS') or ['person']), bot=bot,
              chat_id=os.environ.get('TELEGRAM_CHAT_ID'),
              list_events=lambda after: frigate.list_events(base, after), fetch=frigate.fetch,
              frigate_url=base, is_home=who.home, log=log,
              min_score=float(os.environ.get('MIN_SCORE') or '0'),
              ignore_sub=env_list('IGNORE_SUB_LABELS') if 'IGNORE_SUB_LABELS' in os.environ else ['gato', 'perro', 'none'])
    if not v.chat_id:
        v.chat_id = wait_for_chat(bot, log)
        v.save()
    log('vigia vigilando %s (en casa si se ve: %s)' % (base, ', '.join(env_list('HOME_DEVICES')) or 'nadie configurado'))
    while True:
        try:
            v.tick()
        except Exception as ex:  # Frigate reiniciando o la red caída: se reintenta
            log('error: %s' % ex)
        time.sleep(int(os.environ.get('POLL_SECONDS', '5')))


if __name__ == '__main__':
    main()
