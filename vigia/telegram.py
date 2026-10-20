"""Bot de Telegram con la API HTTP y la biblioteca estándar."""
import json
import urllib.request
import uuid

API = 'https://api.telegram.org/bot%s/%s'
TYPES = {'photo': 'image/jpeg', 'video': 'video/mp4'}


def multipart(fields, file_field, filename, data):
    boundary = uuid.uuid4().hex
    b = boundary.encode()
    out = b''
    for k, v in fields.items():
        out += b'--' + b + b'\r\nContent-Disposition: form-data; name="' + k.encode() + b'"\r\n\r\n' + \
            str(v).encode() + b'\r\n'
    out += (b'--' + b + b'\r\nContent-Disposition: form-data; name="' + file_field.encode() + b'"; filename="' +
            filename.encode() + b'"\r\nContent-Type: ' + TYPES[file_field].encode() + b'\r\n\r\n' + data + b'\r\n')
    out += b'--' + b + b'--\r\n'
    return out, 'multipart/form-data; boundary=' + boundary


def start_chat(updates, code):
    """(chat del primer "/start <code>", último update_id). El usuario del bot es público: sin el código que solo
    se ve en los registros del servidor, cualquiera que le escribiera primero recibiría la cámara."""
    chat, last = None, None
    for u in updates.get('result') or []:
        last = u['update_id']
        msg = u.get('message') or {}
        if chat is None and (msg.get('text') or '').strip() == '/start ' + code:
            chat = msg['chat']['id']
    return chat, last


class Bot:
    def __init__(self, token, timeout=60):
        self.token, self.timeout = token, timeout

    def _call(self, method, body=None, ctype='application/json'):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        req = urllib.request.Request(API % (self.token, method), data=body,
                                     headers={'Content-Type': ctype} if body is not None else {})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def updates(self, offset=None):
        return self._call('getUpdates', {'offset': offset} if offset else {})

    def text(self, chat, msg):
        return self._call('sendMessage', {'chat_id': chat, 'text': msg})

    def photo(self, chat, data, caption):
        body, ctype = multipart({'chat_id': chat, 'caption': caption}, 'photo', 'foto.jpg', data)
        return self._call('sendPhoto', body, ctype)

    def video(self, chat, data, caption):
        body, ctype = multipart({'chat_id': chat, 'caption': caption, 'supports_streaming': 'true'},
                                'video', 'clip.mp4', data)
        return self._call('sendVideo', body, ctype)
