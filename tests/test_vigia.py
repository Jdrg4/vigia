"""vigia: eventos de Frigate → aviso por Telegram con foto y clip, solo si no hay nadie en casa."""
import json
import os
import tempfile
import unittest

from vigia import frigate, presence, telegram
from vigia.main import Vigia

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
