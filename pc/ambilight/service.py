"""Le chef d'orchestre : il détient la configuration et le moteur.

L'interface web et l'icône près de l'horloge parlent toutes les deux à cet
objet, jamais directement au moteur. Chacune peut s'abonner pour recevoir les
couleurs en direct et les changements d'état.
"""
from __future__ import annotations

import threading

from .capture import ScreenCapture
from .config import Config
from .engine import AmbilightEngine
from .sender import list_serial_ports
from .zones import build_rects


class AmbilightService:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.engine = AmbilightEngine(cfg, on_frame=self._on_frame,
                                      on_status=self._on_status)
        self.status = {"running": False, "fps": 0.0, "backend": "-",
                       "target": "", "error": ""}
        self.test: str | None = None
        self.on_quit = lambda: None

        self._lock = threading.Lock()
        self._frame_listeners: list = []
        self._status_listeners: list = []
        # Ces deux listes ne changent pas en cours de route : on les lit une
        # fois au démarrage, énumérer les écrans coûte cher.
        self.monitors = ScreenCapture.list_monitors()
        self.serial_ports = list_serial_ports()

    # -- Abonnements ------------------------------------------------------
    def subscribe(self, on_frame=None, on_status=None) -> None:
        with self._lock:
            if on_frame:
                self._frame_listeners.append(on_frame)
            if on_status:
                self._status_listeners.append(on_status)

    def unsubscribe(self, on_frame=None, on_status=None) -> None:
        with self._lock:
            if on_frame in self._frame_listeners:
                self._frame_listeners.remove(on_frame)
            if on_status in self._status_listeners:
                self._status_listeners.remove(on_status)

    def _on_frame(self, colors) -> None:
        with self._lock:
            listeners = list(self._frame_listeners)
        for listener in listeners:
            listener(colors)

    def _on_status(self, **changes) -> None:
        self.status.update(changes)
        with self._lock:
            listeners = list(self._status_listeners)
        for listener in listeners:
            listener(self.status)

    # -- Actions ----------------------------------------------------------
    def start(self) -> None:
        self.status["error"] = ""
        self.engine.start()

    def stop(self) -> None:
        self.engine.stop()

    def toggle(self) -> None:
        self.stop() if self.engine.running else self.start()

    def set_test(self, pattern: str | None) -> None:
        self.test = pattern
        self.engine.set_test(pattern)

    def update_config(self, data: dict) -> None:
        """Applique les réglages venus de l'interface, à chaud."""
        before = (self.cfg.monitor, self.cfg.fps, self.cfg.capture_width)
        transport_before = (self.cfg.transport, self.cfg.host, self.cfg.port,
                            self.cfg.serial_port, self.cfg.serial_baud)
        self.cfg.update(data)
        after = (self.cfg.monitor, self.cfg.fps, self.cfg.capture_width)
        transport_after = (self.cfg.transport, self.cfg.host, self.cfg.port,
                           self.cfg.serial_port, self.cfg.serial_baud)

        self.engine.apply_config(self.cfg, reopen_capture=before != after)
        # Changer de liaison veut dire rouvrir la socket : le moteur ne sait
        # faire ça qu'au démarrage, donc on le relance.
        if transport_before != transport_after and self.engine.running:
            self.stop()
            self.start()

    def save(self) -> None:
        self.cfg.save()

    def quit(self) -> None:
        self.stop()
        self.save()
        self.on_quit()

    # -- Photographie complète de l'état, pour l'interface ----------------
    def snapshot(self) -> dict:
        return {
            "config": self.cfg.to_dict(),
            "status": dict(self.status, running=self.engine.running),
            "test": self.test,
            "ledCount": self.cfg.led_count,
            "rects": build_rects(self.cfg),
            "monitors": self.monitors,
            "serialPorts": self.serial_ports,
        }
