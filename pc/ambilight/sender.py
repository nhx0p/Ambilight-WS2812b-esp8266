"""Envoi des couleurs au Wemos, par Wi-Fi (UDP) ou par USB (Adalight)."""
from __future__ import annotations

import socket
import struct

import numpy as np

from .config import Config

try:
    import serial  # pyserial
    _HAS_SERIAL = True
except Exception:                       # pragma: no cover - dépend de la machine
    _HAS_SERIAL = False


class Sender:
    """Ce que le moteur attend d'une liaison, quelle qu'elle soit."""

    target = "?"

    def send(self, colors: np.ndarray) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


class UdpSender(Sender):
    """Protocole maison : 'A', 'M', 'B', version, offset (2 octets), puis RGB."""

    # 480 LEDs par paquet : 480*3 + 6 = 1446 octets, on reste sous le MTU
    # Ethernet et le paquet n'est jamais fragmenté.
    MAX_LEDS_PER_PACKET = 480

    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.target = f"udp://{host}:{port}"
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 18)
        self._addr = (_resolve(host), port)

    def send(self, colors: np.ndarray) -> None:
        data = colors.astype(np.uint8).tobytes()
        for start in range(0, len(colors), self.MAX_LEDS_PER_PACKET):
            end = min(start + self.MAX_LEDS_PER_PACKET, len(colors))
            header = b"AMB" + struct.pack(">BH", 1, start)
            self._sock.sendto(header + data[start * 3:end * 3], self._addr)

    def close(self) -> None:
        self._sock.close()


class SerialSender(Sender):
    """Protocole Adalight : 'Ada', nb de LEDs - 1 sur 2 octets, checksum, RGB."""

    def __init__(self, port: str, baud: int, led_count: int):
        if not _HAS_SERIAL:
            raise RuntimeError("pyserial n'est pas installe (pip install pyserial)")
        self.target = f"serial://{port}"
        self._ser = serial.Serial(port, baud, timeout=0, write_timeout=0.5)
        count = max(0, led_count - 1)
        hi, lo = (count >> 8) & 0xFF, count & 0xFF
        self._header = b"Ada" + bytes([hi, lo, hi ^ lo ^ 0x55])

    def send(self, colors: np.ndarray) -> None:
        self._ser.write(self._header + colors.astype(np.uint8).tobytes())

    def close(self) -> None:
        self._ser.close()


def make_sender(cfg: Config) -> Sender:
    if cfg.transport == "serial":
        return SerialSender(cfg.serial_port, cfg.serial_baud, cfg.led_count)
    return UdpSender(cfg.host, cfg.port)


def list_serial_ports() -> list[str]:
    if not _HAS_SERIAL:
        return []
    from serial.tools import list_ports
    return [p.device for p in list_ports.comports()]


def _resolve(host: str) -> str:
    """Résout le nom une seule fois : un mDNS résolu à chaque image coûterait
    plus cher que l'envoi lui-même."""
    try:
        return socket.gethostbyname(host)
    except OSError:
        return host
