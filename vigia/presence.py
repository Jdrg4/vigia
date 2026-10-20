"""¿Hay alguien en casa? Se mira si el celular aparece en la tabla ARP de la red local.

Los celulares apagan el wifi a ratos para ahorrar batería, así que "en casa" dura `away_after` segundos
desde la última vez que se vio. Android e iPhone usan una MAC distinta por red, pero fija para tu wifi:
la que sale en los detalles de la red del teléfono es la que va en HOME_DEVICES."""
import ipaddress
import socket
import subprocess
import time


def macs_in_arp(text):
    out = set()
    for line in text.splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 4 and cols[2] == '0x2':  # 0x2 = entrada completa (el equipo respondió)
            out.add(cols[3].lower())
    return out


def read_arp():
    with open('/proc/net/arp') as f:
        return f.read()


def poke_subnet():
    """Un paquete UDP a cada IP de las redes locales /24 obliga al kernel a preguntar por ARP quién es quién."""
    try:
        ips = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for ip in ips:
            try:
                net = ipaddress.ip_network(ip + '/24', strict=False)
            except ValueError:
                continue
            if not net.is_private or net.version != 4:
                continue
            for host in net.hosts():
                try:
                    s.sendto(b'', (str(host), 9))
                except OSError:
                    pass
    finally:
        s.close()


class Presence:
    def __init__(self, macs, away_after=900, read_arp=read_arp, poke=poke_subnet):
        self.macs = {m.lower() for m in macs if m}
        self.away_after, self.read_arp, self.poke = away_after, read_arp, poke
        self.last_seen = None

    def home(self, now=None):
        if not self.macs:
            return False  # sin celulares configurados no hay forma de saberlo: se avisa siempre
        now = time.time() if now is None else now
        self.poke()
        if self.macs & macs_in_arp(self.read_arp()):
            self.last_seen = now
        return self.last_seen is not None and now - self.last_seen <= self.away_after
