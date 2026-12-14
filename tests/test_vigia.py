"""vigia: eventos de Frigate → aviso por Telegram con foto y clip, solo si no hay nadie en casa."""
import json
import os
import tempfile
import unittest

from vigia import frigate, presence, telegram
from vigia.main import Vigia, caption

ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.20     0x1         0x2         aa:bb:cc:dd:ee:01     *        eth0
192.168.1.21     0x1         0x0         aa:bb:cc:dd:ee:02     *        eth0
192.168.1.22     0x1         0x2         AA:BB:CC:DD:EE:03     *        eth0
"""


def ev(i, end=1000.0, label='person', clip=True, cam='entrada', start=990.0):
    return {'id': 'e%d' % i, 'label': label, 'camera': cam, 'start_time': start, 'end_time': end,
            'has_clip': clip, 'has_snapshot': True, 'zones': [], 'data': {'score': 0.81}}


class FrigateTest(unittest.TestCase):
    def test_solo_terminados_con_clip_y_etiqueta(self):
        evs = [ev(1), ev(2, end=None), ev(3, label='car'), ev(4, clip=False)]
        self.assertEqual([e['id'] for e in frigate.ready(evs, {'person'})], ['e1'])

    def test_url_de_eventos(self):
        self.assertEqual(frigate.events_url('http://f:5000', 123.5),
                         'http://f:5000/api/events?after=123.5&limit=50&include_thumbnails=0')

    def test_puntaje_minimo(self):
        # un perro o una silla que el modelo confunde con persona suele quedar con puntaje bajo
        bajo, alto, viejo = ev(1), ev(2), ev(3)
        bajo['data'] = {'top_score': 0.71, 'score': 0.9}
        alto['data'] = {'top_score': 0.86}
        viejo['data'], viejo['top_score'] = {}, 0.8   # Frigate viejo: top_score fuera de data
        self.assertEqual(frigate.score(bajo), 0.71)
        self.assertEqual([e['id'] for e in frigate.ready([bajo, alto, viejo], {'person'}, 0.75)], ['e2', 'e3'])
        self.assertEqual(len(frigate.ready([bajo, alto, viejo], {'person'})), 3)   # sin mínimo, todos

    def test_descarta_lo_que_el_clasificador_dice_que_no_es_persona(self):
        # el modelo de Frigate cree ver una persona; el clasificador propio ("mascotas") dice que es el gato
        gato, persona, sin = ev(1), ev(2), ev(3)
        gato['sub_label'], persona['sub_label'] = 'gato', 'persona'
        gato['data']['top_score'] = 0.77
        listos = frigate.ready([gato, persona, sin], {'person'}, ignore_sub={'gato', 'perro', 'none'})
        self.assertEqual([e['id'] for e in listos], ['e2', 'e3'])
        # Frigate viejo manda el sub_label como [nombre, puntaje]
        gato['sub_label'] = ['Gato', 0.97]
        self.assertEqual(frigate.ready([gato], {'person'}, ignore_sub={'gato'}), [])
        # si el detector está seguro (>= 0.8) se avisa igual: puede ser una persona que lleva al perro
        gato['data']['top_score'] = 0.83
        self.assertEqual(len(frigate.ready([gato], {'person'}, ignore_sub={'gato'})), 1)

    def test_texto_usa_el_clasificador(self):
        e = ev(1)
        e['start_time'] = 0
        e['sub_label'], e['data'] = 'gato', {'top_score': 0.77, 'score': 0.7, 'sub_label_score': 0.98}
        self.assertTrue(caption(e).startswith('Gato en entrada · 98%'))
        e['data']['top_score'] = 0.83   # detector seguro: se dice persona aunque el clasificador vea un gato
        self.assertTrue(caption(e).startswith('Persona en entrada'))

    def test_descarta_falsos_positivos(self):
        e = ev(1)
        e['false_positive'] = True
        self.assertEqual(frigate.ready([e], {'person'}), [])


class PresenceTest(unittest.TestCase):
    def test_arp_solo_entradas_completas(self):
        self.assertEqual(presence.macs_in_arp(ARP), {'aa:bb:cc:dd:ee:01', 'aa:bb:cc:dd:ee:03'})

    def test_en_casa_con_margen(self):
        p = presence.Presence(['AA:BB:CC:DD:EE:01'], away_after=900, read_arp=lambda: ARP, poke=lambda: None)
        self.assertTrue(p.home(now=1000))
        p.read_arp = lambda: ''
        self.assertTrue(p.home(now=1000 + 899))   # el celular duerme el wifi un rato: sigue "en casa"
        self.assertFalse(p.home(now=1000 + 901))

    def test_sin_dispositivos_siempre_fuera(self):
        # sin celulares configurados no hay forma de saber: se avisa siempre
        self.assertFalse(presence.Presence([], away_after=900, read_arp=lambda: ARP, poke=lambda: None).home(now=1))


class TelegramTest(unittest.TestCase):
    def test_multipart(self):
        body, ctype = telegram.multipart({'chat_id': '5', 'caption': 'Persona ñ'}, 'video', 'clip.mp4', b'\x00\x01')
        self.assertTrue(ctype.startswith('multipart/form-data; boundary='))
        b = ctype.split('boundary=')[1].encode()
        self.assertIn(b'--' + b + b'\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n5\r\n', body)
        self.assertIn('Persona ñ'.encode(), body)
        self.assertIn(b'name="video"; filename="clip.mp4"\r\nContent-Type: video/mp4\r\n\r\n\x00\x01\r\n', body)
        self.assertTrue(body.endswith(b'--' + b + b'--\r\n'))

    def test_chat_solo_con_codigo(self):
        # el usuario del bot es público: sin código, el primero que escribiera /start recibiría la cámara
        upd = {'ok': True, 'result': [
            {'update_id': 6, 'message': {'chat': {'id': 13}, 'text': '/start'}},
            {'update_id': 7, 'message': {'chat': {'id': 66}, 'text': '/start otro'}},
            {'update_id': 8, 'message': {'chat': {'id': 42}, 'text': '/start a1b2c3'}},
            {'update_id': 9, 'message': {'chat': {'id': 99}, 'text': '/start a1b2c3'}}]}
        self.assertEqual(telegram.start_chat(upd, 'a1b2c3'), (42, 9))  # el primero con el código, no el último
        self.assertEqual(telegram.start_chat({'result': []}, 'a1b2c3'), (None, None))


class FakeBot:
    def __init__(self):
        self.sent = []

    def photo(self, chat, data, caption):
        self.sent.append(('photo', chat, caption))

    def video(self, chat, data, caption):
        self.sent.append(('video', chat, caption))

    def text(self, chat, msg):
        self.sent.append(('text', chat, msg))


class VigiaTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        os.remove(self.path)
        self.home = False
        self.events = [ev(1)]
        self.bot = FakeBot()
        self.v = Vigia(state_path=self.path, labels={'person'}, bot=self.bot, chat_id=42,
                       list_events=lambda after: self.events, fetch=lambda url: b'bytes',
                       frigate_url='http://f:5000', is_home=lambda: self.home, clock=lambda: 2000.0)

    def test_fuera_de_casa_avisa_con_foto_y_clip(self):
        self.v.tick()
        self.assertEqual([s[0] for s in self.bot.sent], ['photo', 'video'])
        self.assertIn('Persona', self.bot.sent[0][2])
        self.assertIn('entrada', self.bot.sent[0][2])

    def test_en_casa_no_avisa_pero_no_lo_repite_luego(self):
        self.home = True
        self.v.tick()
        self.home = False
        self.v.tick()  # el evento ya se vio estando en casa: no llega tarde al salir
        self.assertEqual(self.bot.sent, [])

    def test_no_repite_y_sobrevive_reinicio(self):
        self.v.tick()
        n = len(self.bot.sent)
        v2 = Vigia(state_path=self.path, labels={'person'}, bot=self.bot, chat_id=42,
                   list_events=lambda after: self.events, fetch=lambda url: b'bytes',
                   frigate_url='http://f:5000', is_home=lambda: False, clock=lambda: 2000.0)
        v2.tick()
        self.assertEqual(len(self.bot.sent), n)

    def test_clip_que_falla_no_frena_la_foto(self):
        def fetch(url):
            if url.endswith('clip.mp4'):
                raise OSError('frigate ocupado')
            return b'jpg'
        self.v.fetch = fetch
        self.v.tick()
        self.assertEqual([s[0] for s in self.bot.sent], ['photo', 'text'])


if __name__ == '__main__':
    unittest.main()
